[🏠 Home](../../README.md)
[Parent](../README.md)
Related: [Backend](../README.md) · [Model pipeline](../../ModelPipeline/README.md)

# app

FastAPI application package. `main.py` wires lifespan services and routers; routers expose dashboard, classification, control, packing, and telemetry APIs; services implement those dependencies. Uses settings from `config.py` and catalog/schema from `vision_config.py`.

## Contents

| Entry | Description |
|---|---|
| [routers/](routers/README.md) | HTTP route modules for classification, controller operations, packing/camera, and telemetry/history. Routes use application services initialized in `app/main.py`. See [Backend README](../../README.md) for API and smoke commands. |
| [services/](services/README.md) | Backend service layer for camera capture, VLM classification, ESP client calls, automated packing, and legacy auto-run. Services are created by FastAPI lifespan and are used by routers. |
| [static/](static/README.md) | Static dashboard frontend served at `/static`; the HTML shell is returned at `/`. JavaScript calls backend APIs and CSS styles the dashboard. See the project root README for system-level build and API guidance. |
| [config.py](config.py) | Python source or test module. |
| [db.py](db.py) | Python source or test module. |
| [events.py](events.py) | Python source or test module. |
| [main.py](main.py) | Python source or test module. |
| [schemas.py](schemas.py) | Python source or test module. |
| [vision_config.py](vision_config.py) | Python source or test module. |
