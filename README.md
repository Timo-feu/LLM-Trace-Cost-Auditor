# LLM Trace & Cost Auditor (`trace-audit`)

CLI-утилита на Python для автоматического аудита JSONL-логов работы языковых моделей и ИИ-агентов: расчёта стоимости токенов, задержек (включая `p95`), качества ответов и поиска аномалий.

## Архитектура проекта

- `src/trace_audit/analyzer.py` — загрузка JSONL-трасс, расчёт стоимости инференса, квантилей задержки (`p95`) и детектор аномалий (`REQUEST_FAILURE`, `HIGH_LATENCY`, `TOKEN_SPIKE`, `LOW_QUALITY_SCORE`).
- `src/trace_audit/reporter.py` — генератор человекочитаемого Markdown-отчёта (`report.md`) и автономного интерактивного HTML-дашборда (`index.html`).
- `src/trace_audit/cli.py` — интерфейс командной строки.
- `tests/test_analyzer.py` — набор модульных и end-to-end тестов.
- `sample_data/agent_runs.jsonl` — демонстрационный набор логов по 5 моделям (`gemma-4-e2b`, `gpt-4o-mini`, `gpt-4o`, `claude-3-5-sonnet`, `qwen2.5-7b`).


## Локальный запуск

```bash
pip install -e ".[dev]"
pytest -v
python -m trace_audit.cli --input sample_data/agent_runs.jsonl --out-dir build/audit_report
```

## Устройство CI/CD (GitHub Actions)

1. **Quality CI (`.github/workflows/01-quality.yml`)** — запускается на каждый `push` и `pull_request`. Выполняет три независимые проверки: линтер `ruff`, строгую проверку типов `mypy --strict` и тесты `pytest`, публикуя сводку статусов в `GITHUB_STEP_SUMMARY`.
2. **Project CI (`.github/workflows/02-project.yml`)** — запускается при обновлении данных/кода, по расписанию или вручную (`workflow_dispatch`). Генерирует сводку в `GITHUB_STEP_SUMMARY` и сохраняет полный отчёт (`index.html`, `report.md`, `summary.json`) в артефакт сборки `llm-trace-audit-report`.
