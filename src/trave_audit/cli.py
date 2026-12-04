from __future__ import annotations

import argparse
import json
from pathlib import Path

from trace_audit.analyzer import analyze_traces, load_traces
from trace_audit.reporter import render_html, render_markdown


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="trace-audit",
        description="Анализ JSONL-логов LLM: расчёт стоимости, p95 задержек и поиск аномалий.",
    )
    parser.add_argument("--input", required=True, type=Path, help="Путь к входному .jsonl файлу")
    parser.add_argument("--out-dir", default=Path("dist"), type=Path, help="Папка для отчётов")
    parser.add_argument("--latency-threshold", default=2500.0, type=float, help="Порог задержки (мс)")
    parser.add_argument("--token-threshold", default=3500, type=int, help="Порог токенов на запрос")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    records = load_traces(args.input)
    report = analyze_traces(
        records,
        latency_threshold_ms=args.latency_threshold,
        max_tokens_threshold=args.token_threshold,
    )

    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "summary.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (args.out_dir / "report.md").write_text(render_markdown(report), encoding="utf-8")
    (args.out_dir / "index.html").write_text(render_html(report), encoding="utf-8")

    ov = report["overview"]
    print(
        f"[trace-audit] Обработано {ov['total_requests']} записей | "
        f"Успех: {ov['overall_success_rate']}% | "
        f"Стоимость: ${ov['total_cost_usd']:.5f} | "
        f"Аномалий: {ov['anomaly_count']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
