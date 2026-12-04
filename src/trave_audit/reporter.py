from __future__ import annotations

import html
import json
from typing import Any


def render_markdown(report: dict[str, Any]) -> str:
    ov = report["overview"]
    lines = [
        "# Отчёт аудита LLM-трасс (`trace-audit`)",
        "",
        "## Сводные показатели",
        "",
        f"- **Всего запросов:** {ov['total_requests']}",
        f"- **Успешных выполнений:** {ov['overall_success_rate']}%",
        f"- **Суммарный объём токенов:** {ov['total_tokens']:,}",
        f"- **Оценочная стоимость:** `${ov['total_cost_usd']:.5f}`",
        f"- **Обнаружено аномалий:** {ov['anomaly_count']}",
        "",
        "## Разбивка по моделям",
        "",
        "| Модель | Запросов | Успех (%) | Токены (in/out) | Стоимость ($) | Ср. задержка (мс) | P95 (мс) | Ср. Score |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for m in report["by_model"]:
        score_str = f"{m['avg_score']:.3f}" if m["avg_score"] is not None else "—"
        lines.append(
            f"| `{m['model']}` | {m['requests']} | {m['success_rate']}% | "
            f"{m['total_prompt_tokens']}/{m['total_completion_tokens']} | "
            f"${m['estimated_cost_usd']:.5f} | {m['avg_latency_ms']} | {m['p95_latency_ms']} | {score_str} |"
        )

    lines.extend(["", "## Обнаруженные аномалии", ""])
    if not report["anomalies"]:
        lines.append("Аномалий не выявлено.")
    else:
        lines.append("| Уровень | Trace ID | Модель | Тип | Описание |")
        lines.append("|---|---|---|---|---|")
        for a in report["anomalies"]:
            lines.append(
                f"| **{a['severity']}** | `{a['trace_id']}` | `{a['model']}` | `{a['kind']}` | {a['detail']} |"
            )

    return "\n".join(lines) + "\n"


def render_html(report: dict[str, Any]) -> str:
    ov = report["overview"]
    payload = json.dumps(report, ensure_ascii=False)

    anomaly_rows = ""
    for a in report["anomalies"]:
        badge_cls = "badge-high" if a["severity"] == "HIGH" else "badge-med"
        anomaly_rows += (
            f"<tr><td><span class='{badge_cls}'>{html.escape(a['severity'])}</span></td>"
            f"<td><code>{html.escape(a['trace_id'])}</code></td>"
            f"<td><code>{html.escape(a['model'])}</code></td>"
            f"<td>{html.escape(a['kind'])}</td>"
            f"<td>{html.escape(a['detail'])}</td></tr>"
        )
    if not anomaly_rows:
        anomaly_rows = "<tr><td colspan='5'>Аномалий не обнаружено</td></tr>"

    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>LLM Trace &amp; Cost Auditor Report</title>
  <script src="https://jsdelivr.net"></script>
  <style>
    :root {{ --bg:#0b1120; --card:#1e293b; --border:#334155; --text:#f8fafc; --muted:#94a3b8; --accent:#38bdf8; --red:#ef4444; --amber:#f59e0b; }}
    * {{ box-sizing: border-box; }}
    body {{ margin:0; font-family:system-ui,-apple-system,sans-serif; background:var(--bg); color:var(--text); line-height:1.5; }}
    .wrap {{ max-width:1100px; margin:0 auto; padding:32px 20px; }}
    h1 {{ margin:0 0 8px; font-size:26px; }}
    h2 {{ margin:28px 0 12px; font-size:19px; border-left:4px solid var(--accent); padding-left:10px; }}
    .lead {{ color:var(--muted); margin:0 0 24px; }}
    .kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(200px,1fr)); gap:14px; }}
    .card {{ background:var(--card); border:1px solid var(--border); border-radius:12px; padding:18px; }}
    .val {{ font-size:28px; font-weight:700; color:var(--accent); margin:4px 0; }}
    .sub {{ font-size:13px; color:var(--muted); }}
    .charts {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(420px,1fr)); gap:18px; margin-top:16px; }}
    table {{ width:100%; border-collapse:collapse; font-size:14px; }}
    th, td {{ padding:10px 12px; border-bottom:1px solid var(--border); text-align:left; }}
    th {{ color:var(--muted); }}
    .badge-high {{ background:rgba(239,68,68,0.2); color:#fca5a5; padding:2px 8px; border-radius:6px; font-weight:600; font-size:12px; }}
    .badge-med {{ background:rgba(245,158,11,0.2); color:#fcd34d; padding:2px 8px; border-radius:6px; font-weight:600; font-size:12px; }}
  </style>
</head>
<body>
<div class="wrap">
  <h1>LLM Trace &amp; Cost Auditor</h1>
  <p class="lead">Автоматический аудит задержек, стоимости токенов, качества и аномалий выполнения LLM-агентов.</p>

  <div class="kpis">
    <div class="card"><div class="sub">Всего запросов</div><div class="val">{ov['total_requests']}</div><div class="sub">Успешность: {ov['overall_success_rate']}%</div></div>
    <div class="card"><div class="sub">Суммарно токенов</div><div class="val">{ov['total_tokens']:,}</div><div class="sub">Prompt + Completion</div></div>
    <div class="card"><div class="sub">Оценка стоимости</div><div class="val">${ov['total_cost_usd']:.4f}</div><div class="sub">По прайс-таблице моделей</div></div>
    <div class="card"><div class="sub">Аномалии</div><div class="val" style="color:#f59e0b">{ov['anomaly_count']}</div><div class="sub">Сбои, задержки, спайки токенов</div></div>
  </div>

  <h2>Сравнение моделей</h2>
  <div class="charts">
    <div class="card"><canvas id="latChart" height="210"></canvas></div>
    <div class="card"><canvas id="costChart" height="210"></canvas></div>
  </div>

  <h2>Журнал обнаруженных аномалий</h2>
  <div class="card" style="overflow-x:auto;">
    <table>
      <thead><tr><th>Уровень</th><th>Trace ID</th><th>Модель</th><th>Тип</th><th>Детали</th></tr></thead>
      <tbody>{anomaly_rows}</tbody>
    </table>
  </div>
</div>

<script>
const REPORT = {payload};
new Chart(document.getElementById("latChart"), {{
  type: "bar",
  data: {{
    labels: REPORT.by_model.map(m => m.model),
    datasets: [
      {{ label: "Средняя задержка (мс)", data: REPORT.by_model.map(m => m.avg_latency_ms), backgroundColor: "#38bdf8" }},
      {{ label: "P95 задержка (мс)", data: REPORT.by_model.map(m => m.p95_latency_ms), backgroundColor: "#f59e0b" }}
    ]
  }},
  options: {{ plugins: {{ title: {{ display: true, text: "Задержки ответов по моделям (мс)", color: "#f8fafc" }}, legend: {{ labels: {{ color: "#cbd5e1" }} }} }}, scales: {{ x: {{ ticks: {{ color: "#cbd5e1" }} }}, y: {{ ticks: {{ color: "#cbd5e1" }} }} }} }}
}});
new Chart(document.getElementById("costChart"), {{
  type: "bar",
  data: {{
    labels: REPORT.by_model.map(m => m.model),
    datasets: [
      {{ label: "Стоимость ($ USD)", data: REPORT.by_model.map(m => m.estimated_cost_usd), backgroundColor: "#22c55e" }}
    ]
  }},
  options: {{ plugins: {{ title: {{ display: true, text: "Расход бюджета по моделям (USD)", color: "#f8fafc" }}, legend: {{ labels: {{ color: "#cbd5e1" }} }} }}, scales: {{ x: {{ ticks: {{ color: "#cbd5e1" }} }}, y: {{ ticks: {{ color: "#cbd5e1" }} }} }} }}
}});
</script>
</body>
</html>
"""
