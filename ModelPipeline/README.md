# Model Pipeline Experiments

[🏠 Home](../README.md) · Related: [Backend](../Backend/README.md) | [Firmware](../Firmware/README.md)

Independent AI experiments: `backend.py` performs ESP32-CAM still-image Ollama catalog classification; `test.py` runs YOLOE detection/tracking and DINOv2 golden-sample similarity. Both print decisions and are not connected to the integrated FastAPI/controller actuation flow. Install `requirements.txt`; pull `qwen3-vl:4b` for `backend.py`.

## Contents

| File | Description |
|---|---|
| [backend.py](backend.py) | ESP32-CAM still capture and Ollama constrained catalog classifier. |
| [test.py](test.py) | YOLOE tracking and DINOv2 golden-sample visual similarity experiment. |
| [requirements.txt](requirements.txt) | Dependencies for both scripts. |
| [yoloe-11s-seg.pt](yoloe-11s-seg.pt) | YOLOE segmentation checkpoint used by `test.py`. |
| [README.md](README.md) | Usage, model notes, and limitations. |

## Setup and run

```bash
cd ModelPipeline
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
ollama pull qwen3-vl:4b
python backend.py 192.168.4.1
```

For the independent visual-quality experiment, run `python test.py`; set `VIDEO_SOURCE` to a camera index or stream. It requires a display, YOLOE weights, and DINOv2 weights. These scripts print outcomes and do not send motor commands.
