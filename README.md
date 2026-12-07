# Cofind

Coffee shop discovery and pill-based recommendation (Pontianak).

## Backend tests

From repo root with venv active:

```powershell
pip install -r requirements-dev.txt
python scripts/eval/run_all_tests.py
```

Runs, in order:

1. `tests/integration/*_checks.py` (unittest)
2. `tests/unit/test_*.py` (unittest)
3. `tests/` (pytest, includes unit + integration + smoke modules pytest collects)

Optional smoke (manual): `python tests/smoke/smoke_pills.py`

Eval / ablation: see [`evals/README.md`](evals/README.md).

Static analysis (optional): `python scripts/eval/run_static_checks.py` (ruff + vulture on core backend).

Maintainability batches: [`docs/maintainability-plan.md`](docs/maintainability-plan.md).

## Run app

```powershell
pip install -r requirements.txt
python app.py
```

Copy `.env.example` to `.env` and fill secrets locally (never commit `.env`).
