from __future__ import annotations

import json
import math
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

# Тарифы в USD за 1 000 000 токенов (input, output)
DEFAULT_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "gpt-4o": (2.50, 10.00),
    "gpt-4o-mini": (0.15, 0.60),
    "claude-3-5-sonnet": (3.00, 15.00),
    "gemma-4-e2b": (0.05, 0.10),
    "qwen2.5-7b": (0.08, 0.24),
}


@dataclass
class TraceRecord:
    trace_id: str
    model: str
    task_type: str
    prompt_tokens: int
    completion_tokens: int
    latency_ms: float
    status: str
    score: float | None = None


@dataclass
class ModelStats:
    model: str
    requests: int
    success_rate: float
    total_prompt_tokens: int
    total_completion_tokens: int
    estimated_cost_usd: float
    avg_latency_ms: float
    p95_latency_ms: float
    avg_score: float | None


@dataclass
class Anomaly:
    severity: str  # "HIGH" | "MEDIUM"
    trace_id: str
    model: str
    kind: str
    detail: str


def percentile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = math.ceil((q / 100.0) * len(ordered)) - 1
    idx = max(0, min(idx, len(ordered) - 1))
    return round(ordered[idx], 2)


def estimate_cost(
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    pricing: dict[str, tuple[float, float]] | None = None,
) -> float:
    table = pricing or DEFAULT_PRICING_PER_1M
    in_price, out_price = table.get(model, (0.50, 1.50))
    cost = (prompt_tokens * in_price + completion_tokens * out_price) / 1_000_000.0
    return round(cost, 6)


def load_traces(jsonl_path: Path) -> list[TraceRecord]:
    records: list[TraceRecord] = []
    with jsonl_path.open("r", encoding="utf-8") as fh:
        for line_no, raw in enumerate(fh, start=1):
            line = raw.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Некорректный JSON в строке {line_no}: {exc}") from exc

            records.append(
                TraceRecord(
                    trace_id=str(obj["trace_id"]),
                    model=str(obj["model"]),
                    task_type=str(obj.get("task_type", "general")),
                    prompt_tokens=int(obj["prompt_tokens"]),
                    completion_tokens=int(obj["completion_tokens"]),
                    latency_ms=float(obj["latency_ms"]),
                    status=str(obj.get("status", "ok")),
                    score=float(obj["score"]) if obj.get("score") is not None else None,
                )
            )
    return records


def analyze_traces(
    records: list[TraceRecord],
    latency_threshold_ms: float = 2500.0,
    max_tokens_threshold: int = 3500,
) -> dict[str, Any]:
    if not records:
        raise ValueError("Список трейсов пуст: нечего анализировать.")

    by_model: dict[str, list[TraceRecord]] = defaultdict(list)
    by_task: dict[str, list[TraceRecord]] = defaultdict(list)
    anomalies: list[Anomaly] = []

    total_cost = 0.0
    total_tokens = 0

    for rec in records:
        by_model[rec.model].append(rec)
        by_task[rec.task_type].append(rec)
        rec_cost = estimate_cost(rec.model, rec.prompt_tokens, rec.completion_tokens)
        total_cost += rec_cost
        total_tokens += rec.prompt_tokens + rec.completion_tokens

        if rec.status != "ok":
            anomalies.append(
                Anomaly(
                    severity="HIGH",
                    trace_id=rec.trace_id,
                    model=rec.model,
                    kind="REQUEST_FAILURE",
                    detail=f"Статус выполнения '{rec.status}' в задаче '{rec.task_type}'",
                )
            )
        if rec.latency_ms > latency_threshold_ms:
            anomalies.append(
                Anomaly(
                    severity="MEDIUM",
                    trace_id=rec.trace_id,
                    model=rec.model,
                    kind="HIGH_LATENCY",
                    detail=f"Задержка {rec.latency_ms:.0f} мс превысила порог {latency_threshold_ms:.0f} мс",
                )
            )
        if (rec.prompt_tokens + rec.completion_tokens) > max_tokens_threshold:
            anomalies.append(
                Anomaly(
                    severity="MEDIUM",
                    trace_id=rec.trace_id,
                    model=rec.model,
                    kind="TOKEN_SPIKE",
                    detail=f"Суммарно {rec.prompt_tokens + rec.completion_tokens} токенов (порог {max_tokens_threshold})",
                )
            )
        if rec.score is not None and rec.score < 0.4:
            anomalies.append(
                Anomaly(
                    severity="HIGH",
                    trace_id=rec.trace_id,
                    model=rec.model,
                    kind="LOW_QUALITY_SCORE",
                    detail=f"Низкая оценка качества score={rec.score:.2f} для задачи '{rec.task_type}'",
                )
            )

    model_stats: list[dict[str, Any]] = []
    for model, items in sorted(by_model.items()):
        ok_count = sum(1 for x in items if x.status == "ok")
        p_tok = sum(x.prompt_tokens for x in items)
        c_tok = sum(x.completion_tokens for x in items)
        latencies = [x.latency_ms for x in items]
        scored = [x.score for x in items if x.score is not None]
        stat = ModelStats(
            model=model,
            requests=len(items),
            success_rate=round(ok_count / len(items) * 100.0, 1),
            total_prompt_tokens=p_tok,
            total_completion_tokens=c_tok,
            estimated_cost_usd=estimate_cost(model, p_tok, c_tok),
            avg_latency_ms=round(sum(latencies) / len(latencies), 1),
            p95_latency_ms=percentile(latencies, 95.0),
            avg_score=round(sum(scored) / len(scored), 3) if scored else None,
        )
        model_stats.append(asdict(stat))

    task_breakdown: list[dict[str, Any]] = []
    for task, items in sorted(by_task.items()):
        scored = [x.score for x in items if x.score is not None]
        task_breakdown.append(
            {
                "task_type": task,
                "requests": len(items),
                "avg_latency_ms": round(sum(x.latency_ms for x in items) / len(items), 1),
                "avg_score": round(sum(scored) / len(scored), 3) if scored else None,
            }
        )

    ok_total = sum(1 for r in records if r.status == "ok")
    return {
        "overview": {
            "total_requests": len(records),
            "overall_success_rate": round(ok_total / len(records) * 100.0, 1),
            "total_tokens": total_tokens,
            "total_cost_usd": round(total_cost, 5),
            "anomaly_count": len(anomalies),
        },
        "by_model": model_stats,
        "by_task": task_breakdown,
        "anomalies": [asdict(a) for a in anomalies],
    }
