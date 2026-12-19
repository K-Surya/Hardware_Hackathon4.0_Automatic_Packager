[🏠 Home](../README.md)
Related: [Model pipeline](../ModelPipeline/README.md)

# Backend

FastAPI local control plane. It combines camera capture, Ollama classification, SKU routing, packing orchestration, controller calls, dashboard events, and SQLite history. Run from this folder; configuration comes from environment variables or `.env` (no sample env file is present). See the root API table and firmware README for the other side of the protocol.

## Contents

| Entry | Description |
|---|---|
| [app/](app/README.md) | FastAPI application package. `main.py` wires lifespan services and routers; routers expose dashboard, classification, control, packing, and telemetry APIs; services implement those dependencies. Uses settings from `config.py` and catalog/schema from `vision_config.py`. |
| [data/](data/README.md) | Local persistence area. The tracked `conveyor.db` is SQLite history; runtime settings may create other database/snapshot files here. Treat the checked-in database as project data, not a clean test fixture unless inspected. |
| [tests/](tests/README.md) | Backend API and vision pipeline test modules. Run from `Backend` with `PYTHONPATH=. python -m pytest -q`; tests mock inference/camera behavior and do not prove hardware operation. |
| [pyproject.toml](pyproject.toml) | Python project/dependency configuration. |
| [requirements.txt](requirements.txt) | Python dependency list. |

## Run and test

```bash
cd Backend
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
ollama pull qwen3-vl:4b
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Run tests with `PYTHONPATH=. python -m pytest -q`. Use `VISION_MODE=mock` for API checks without live camera/model dependencies. See root README for API routes and env defaults.

