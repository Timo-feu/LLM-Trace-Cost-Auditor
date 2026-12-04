from pathlib import Path

import pytest

from trace_audit.analyzer import (
    TraceRecord,
    analyze_traces,
    estimate_cost,
    load_traces,
    percentile,
)
from trace_audit.cli import main as cli_main


def test_percentile_calculation() -> None:
    values = [100.0, 200.0, 300.0, 400.0, 1000.0]
    assert percentile(values, 95.0) == 1000.0
    assert percentile(values, 50.0) == 300.0
    assert percentile([], 95.0) == 0.0


def test_estimate_cost_known_and_fallback_models() -> None:
    # gpt-4o-mini: $0.15 / 1M input, $0.60 / 1M output
    cost = estimate_cost("gpt-4o-mini", prompt_tokens=1_000_000, completion_tokens=500_000)
    assert cost == pytest.approx(0.45, rel=1e-5)

    unknown_cost = estimate_cost("custom-local-llm", prompt_tokens=1000, completion_tokens=1000)
    assert unknown_cost > 0.0


def test_analyze_detects_anomalies_and_aggregates() -> None:
    records = [
        TraceRecord("t1", "gpt-4o-mini", "qa", 400, 100, 320.0, "ok", 0.95),
        TraceRecord("t2", "gpt-4o-mini", "qa", 3200, 600, 2900.0, "timeout", 0.10),
    ]
    report = analyze_traces(records, latency_threshold_ms=2500.0, max_tokens_threshold=3500)

    assert report["overview"]["total_requests"] == 2
    assert report["overview"]["overall_success_rate"] == 50.0
    # Для t2 должны сработать 4 детектора: status!=ok, latency>2500, tokens>3500, score<0.4
    kinds = {a["kind"] for a in report["anomalies"]}
    assert kinds == {"REQUEST_FAILURE", "HIGH_LATENCY", "TOKEN_SPIKE", "LOW_QUALITY_SCORE"}


def test_empty_records_raise_error() -> None:
    with pytest.raises(ValueError):
        analyze_traces([])


def test_cli_end_to_end(tmp_path: Path) -> None:
    sample = tmp_path / "runs.jsonl"
    sample.write_text(
        '{"trace_id":"x1","model":"gemma-4-e2b","task_type":"rag","prompt_tokens":500,"completion_tokens":50,"latency_ms":410,"status":"ok","score":0.88}\n'
        '{"trace_id":"x2","model":"gpt-4o","task_type":"code","prompt_tokens":1200,"completion_tokens":300,"latency_ms":1450,"status":"ok","score":0.92}\n',
        encoding="utf-8",
    )
    out_dir = tmp_path / "artifacts"
    exit_code = cli_main(["--input", str(sample), "--out-dir", str(out_dir)])

    assert exit_code == 0
    assert (out_dir / "summary.json").exists()
    assert (out_dir / "report.md").exists()
    assert (out_dir / "index.html").exists()

    loaded = load_traces(sample)
    assert len(loaded) == 2
