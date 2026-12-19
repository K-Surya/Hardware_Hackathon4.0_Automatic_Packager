# Automated Packaging System for Mass Production

**FirmGen** is a camera-guided conveyor prototype that classifies catalog components, asks an ESP32-C5 controller to advance the belt, and diverts a detected item to accept or reject handling.

> Hackathon prototype status: the software and design files are present, but this repository does not include a linked live demo, project team roster, prototype photo set, or hardware commissioning evidence. See the submission checklist below.

## Navigate

[Overview](#project-overview) · [Problem and users](#problem-and-target-users) · [Architecture](#solution-and-workflow) · [Hardware](#hardware-wiring-and-bom) · [Build](#build-flash-and-run) · [API](#backend-api) · [CAD](#cad-and-3d-files) · [PCB](#pcb-files) · [FirmGen](#craftifai-firmgen-deliverables) · [Photos](#project-photos) · [Limitations](#limitations-and-next-steps) · [Checklist](#team-and-submission-checklist)

## Project overview

The repository name is **Hardware_Hackathon4.0_Automatic_Packager**. FirmGen combines a FastAPI operations backend, a local vision model, ESP32-CAM image capture, an ESP32-C5 conveyor controller, CAD parts, and a KiCad PCB design. It also contains a separate YOLOE/DINOv2 experiment; that prototype prints candidate decisions and is not wired into the controller flow.

### Repository map

| Area | README | Role |
|---|---|---|
| Backend | [Backend/README.md](Backend/README.md) | FastAPI dashboard, classification/routing, packing loop, history, and controller proxy. |
| Backend application | [Backend/app/README.md](Backend/app/README.md) | API application and component modules. |
| Routers | [Backend/app/routers/README.md](Backend/app/routers/README.md) | HTTP route definitions. |
| Services | [Backend/app/services/README.md](Backend/app/services/README.md) | Camera, inference, ESP client, and packing orchestration. |
| Dashboard assets | [Backend/app/static/README.md](Backend/app/static/README.md) | Browser UI resources. |
| Backend data | [Backend/data/README.md](Backend/data/README.md) | SQLite database file tracked in the repository. |
| Backend tests | [Backend/tests/README.md](Backend/tests/README.md) | API and vision pipeline tests. |
| CAD | [CADD/README.md](CADD/README.md) | Five STEP models for mechanical parts. |
| Firmware | [Firmware/README.md](Firmware/README.md) | ESP-IDF firmware, design notes, and requirement source tables. |
| Firmware docs | [Firmware/docs/README.md](Firmware/docs/README.md) | Firmware overview and controller requirements. |
| Firmware project | [Firmware/hardware_hack_firmware/README.md](Firmware/hardware_hack_firmware/README.md) | ESP32-C5 ESP-IDF application. |
| Firmware source | [Firmware/hardware_hack_firmware/firmware/README.md](Firmware/hardware_hack_firmware/firmware/README.md) | Portable policies, interfaces, and ESP32 platform implementations. |
| Firmware configuration | [Firmware/hardware_hack_firmware/firmware/configs/README.md](Firmware/hardware_hack_firmware/firmware/configs/README.md) | GPIO map, constants, network configuration bindings. |
| Firmware interfaces | [Firmware/hardware_hack_firmware/firmware/interfaces/README.md](Firmware/hardware_hack_firmware/firmware/interfaces/README.md) | Module boundary headers. |
| Firmware modules | [Firmware/hardware_hack_firmware/firmware/modules/README.md](Firmware/hardware_hack_firmware/firmware/modules/README.md) | Shared sensor logic. |
| ESP32 platform | [Firmware/hardware_hack_firmware/firmware/platforms/README.md](Firmware/hardware_hack_firmware/firmware/platforms/README.md) | Hardware-specific implementation. |
| ESP32 drivers | [Firmware/hardware_hack_firmware/firmware/platforms/esp32/README.md](Firmware/hardware_hack_firmware/firmware/platforms/esp32/README.md) | GPIO, Wi-Fi, HTTP, motor, sensor, and servo code. |
| Firmware services | [Firmware/hardware_hack_firmware/firmware/services/README.md](Firmware/hardware_hack_firmware/firmware/services/README.md) | Conveyor state machine. |
| Firmware main | [Firmware/hardware_hack_firmware/main/README.md](Firmware/hardware_hack_firmware/main/README.md) | ESP-IDF entry point and component configuration. |
| Requirement sources | [Firmware/sources/README.md](Firmware/sources/README.md) | Requirement category/table exports. |
| Model experiments | [ModelPipeline/README.md](ModelPipeline/README.md) | Standalone Ollama and YOLOE/DINOv2 prototypes. |
| PCB | [PCB/README.md](PCB/README.md) | KiCad source and Gerber archive. |
| KiCad project | [PCB/hardware_hack/README.md](PCB/hardware_hack/README.md) | PCB, schematic, project, and local symbol/footprint libraries. |
| PCB footprint library | [PCB/hardware_hack/hardware_hack.pretty/README.md](PCB/hardware_hack/hardware_hack.pretty/README.md) | Custom KiCad footprints. |
| FirmGen exports | [FirmGen/README.md](FirmGen/README.md) | PRD and exported FirmGen run/chat HTML. |
| Chat exports | [FirmGen/ChatsAndRuns/README.md](FirmGen/ChatsAndRuns/README.md) | FirmGen conversation and run exports. |
| Media | [media/README.md](media/README.md) | Existing packing console screenshot. |

## Problem and target users

Manual counting, sorting, visual inspection, weighing, and packing can slow mass-production lines and introduce quantity errors, inconsistent inspection, avoidable material waste, and dependence on repetitive labor. Small production runs and frequent product changes also need quick changeovers, repeatable decisions, and traceable outcomes without the cost and integration burden of fixed industrial smart-camera systems.

The intended users are small-to-medium electronics and hardware manufacturers, component suppliers, and custom kitting lines. The repository does not contain validated cost comparisons with Cognex, Keyence, or other industrial systems; affordability is the target design context, not a measured claim.

## Solution and workflow

The integrated backend/controller workflow is a **pre-classify, buffer, advance, stop-and-sort** loop:

1. The backend captures a still JPEG from the ESP32-CAM endpoint (`/capture`).
2. A local Ollama `qwen3-vl:4b` vision model returns a constrained SKU and condition from the editable catalog.
3. Backend routing applies the accepted category policy and puts the decision in a bounded in-memory queue.
4. The backend requests a timed forward move from the ESP32-C5. The C5 IR input stops the belt when a part reaches the sensor, then requests the next classification decision.
5. The C5 sets the diverter servo for ACCEPT or REJECT, clears the part, returns the servo to neutral, and updates volatile counters. The backend records classifications and commands in SQLite and exposes a dashboard/API.

The catalog supports capacitor, BO motor, breadboard, wrench, screwdriver, wire stripper, `unknown`, and `empty_belt`. Good catalog items in configured accepted categories route to ACCEPT; damaged, unknown, and excluded categories route to REJECT. The response metadata includes a legacy `cmd` (`A`, `B`, or `R`), but firmware sorts on the binary `decision` field.

The separate [`ModelPipeline`](ModelPipeline/README.md) experiment polls images or reads a webcam/stream, runs Ollama catalog classification or YOLOE tracking with DINOv2 golden-sample similarity, and prints events. It does not connect those outputs to the physical controller.

The distinguishing design choice is a locally configurable, catalog-driven vision decision with a product changeover policy and a small controller protocol, rather than a single fixed-rule sorter. This is a prototype distinction; no comparative accuracy, throughput, or cost evaluation is included.

## Demo video

**PENDING: add unlisted YouTube/Google Drive link for 1–2 min demo video.** No hosted video URL or local video file is present.

## Architecture and wiring references

No architecture or wiring image is present. The primary editable design sources are the [KiCad schematic](PCB/hardware_hack/hardware_hack.kicad_sch), [KiCad board](PCB/hardware_hack/hardware_hack.kicad_pcb), [firmware architecture description](Firmware/hardware_hack_firmware/firmware/architecture.json), and [controller requirements](Firmware/docs/FirmGen_Conveyor_PRD.md). Pin assignments below are from firmware/configuration and PRD; verify the physical build before energizing.

## Hardware, wiring, and BOM

### Firmware pin map

| Signal | ESP32-C5 GPIO | Direction / interface | Function / caveat |
|---|---:|---|---|
| Motor A PWM | 10 | LEDC output | TB6612FNG PWMA. |
| Motor B PWM | 15 | LEDC output, currently inhibited | Firmware sets `APP_MOTOR_B_PWM_COMMISSIONED` to `0`; both motor PWM channels remain inhibited pending installed-module GPIO15/PSRAM compatibility confirmation. |
| Motor enable / STBY | 23 | Output | Driver standby gate; pulled low during reset per PRD. |
| Motor A IN1 / IN2 | 4 / 5 | Outputs | TB6612FNG direction. |
| Motor B IN1 / IN2 | 11 / 9 | Outputs | GPIO11 is shared with a board TX label; firmware uses USB Serial/JTAG logging and disables UART0 console. |
| IR sensor output | 24 | Input | Active low; 50 ms debounce per firmware. |
| Servo PWM | 8 | 50 Hz LEDC output | MG90S signal; 1000/1500/2000 µs accept/neutral/reject pulses in config. |
| Ultrasonic trigger | 6 | Output | HC-SR04 trigger pulse. |
| Ultrasonic echo | 1 | Input | Divider required for 5 V echo; schematic/PRD warn not to enable GPIO pull resistors and to leave battery measurement open. |

The PRD describes a 12 V input, a SY81103 buck stage for +5 V external loads, common ground, a TB6612FNG dual motor driver, MG90S servo, HC-SR04, and IR sensor. The listed parts and rails are from design documents; assembled hardware and quantities have not been verified. The PRD specifies an echo divider and cautions about camera, motor, and servo supply transients.

### Bill of materials (design-derived; quantities/costs not confirmed)

| Component / assembly | Evidence | Quantity | Cost |
|---|---|---:|---:|
| PCBCupid GD005-Glyph-C5 / ESP32-C5 controller | Firmware PRD and KiCad project symbols | TBD | TBD |
| TB6612FNG dual motor driver (U2) | Firmware PRD | TBD | TBD |
| DC gear motors and belt/wheels | Firmware PRD and STEP models | TBD | TBD |
| MG90S servo | Firmware PRD | TBD | TBD |
| IR obstacle sensor | Firmware PRD | TBD | TBD |
| HC-SR04 ultrasonic sensor | Firmware PRD | TBD | TBD |
| 12 V input source and SY81103 buck stage | Firmware PRD | TBD | TBD |
| ESP32-CAM | Backend configuration / firmware PRD camera power connector | TBD | TBD |
| PCB, connectors, passive divider/pull-down components | KiCad source and firmware PRD | TBD | TBD |
| Printed mechanical parts | [CADD STEP files](CADD/README.md) | TBD | TBD |

## Build, flash, and run

Commands below are based on checked-in folder names and project files. They have not been run as part of preparing this documentation.

### Backend + local Ollama model

```bash
cd Backend
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
ollama pull qwen3-vl:4b
# Configure settings through environment variables or a local .env file.
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Visit `http://localhost:8000/` for the dashboard and `/docs` for generated API docs. `.env.example` is not present, so use the variable/default table in [Backend README](Backend/README.md). The tracked SQLite file is `Backend/data/conveyor.db`.

For API-only software checks, set `VISION_MODE=mock` and optionally `MOCK_DECISION=ACCEPT`, `REJECT`, or `ALTERNATE`. Run the existing backend tests from `Backend` with `PYTHONPATH=. python -m pytest -q`.

### ESP32-C5 firmware

Requires ESP-IDF with ESP32-C5 support installed and `IDF_PATH` configured. The source `CMakeLists.txt` fixes `IDF_TARGET` to `esp32c5`.

```bash
cd Firmware/hardware_hack_firmware
idf.py set-target esp32c5
idf.py menuconfig   # configure Wi-Fi SSID/password and laptop backend host
idf.py build
idf.py -p PORT flash monitor
```

Replace `PORT` with the actual serial device. Network defaults are intentionally placeholders (`<WIFI_SSID>`, `<WIFI_PASSWORD>`, `<LAPTOP_IP>`), so Wi-Fi is disabled until configured. GPIO15 commissioning is also required; as checked in, motor PWM remains inhibited. The source does not include ESP32-CAM firmware or its build project.

### Independent model experiments

```bash
cd ModelPipeline
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
ollama pull qwen3-vl:4b
python backend.py 192.168.4.1
```

The webcam/stream experiment runs with `python test.py` after the `yoloe-11s-seg.pt` checkpoint and pretrained DINOv2 weights are available. `VIDEO_SOURCE` selects a camera index or stream URL. These scripts are independent from the FastAPI integrated workflow.

### Backend environment variables

Names/defaults are taken from `Backend/app/config.py`; booleans and numeric values are displayed as code literals.

| Variable | Default | Use |
|---|---|---|
| `ESP32_C5_BASE_URL` | `http://192.168.1.50` | Controller base URL. |
| `ESP32_CAM_IP` | `192.168.4.1` | Camera host used to form `/capture`. |
| `ESP32_CAM_URL` | unset | Full camera capture URL override. |
| `OLLAMA_HOST` | `http://127.0.0.1:11434` | Ollama service address. |
| `OLLAMA_MODEL` | `qwen3-vl:4b` | VLM model name. |
| `VISION_MODE` | `ollama` | Live inference or `mock`. |
| `MOCK_DECISION` | `ALTERNATE` | Mock ACCEPT/REJECT selection. |
| `ACCEPT_CATEGORIES` | `electrical,mechanical` | Categories accepted when condition is good. |
| `CLASSIFY_DEADLINE_MS` | `2600` | Classification request deadline. |
| `OLLAMA_LOCK_TIMEOUT_MS` | `750` | Inference lock wait. |
| `CLASSIFY_BUFFER_SIZE` | `3` | Maximum queued decisions. |
| `PACKING_IDLE_POLL_MS` | `300` | Status poll interval. |
| `PACKING_MOVE_DURATION_MS` | `15000` | Forward move duration, capped at 15000 ms. |
| `ESP_TIMEOUT_MS` | `1500` | Controller request timeout. |
| `IMAGE_MAX_DIM` | `512` | Inference image max dimension. |
| `IMAGE_JPEG_QUALITY` | `80` | Resized JPEG quality. |
| `SAVE_SNAPSHOTS` | `true` | Persist processed classification images. |
| `SNAPSHOT_DIR` | `data/snapshots` | Snapshot directory. |
| `DATABASE_PATH` | `data/conveyor.db` | SQLite database location. |
| `WARMUP_OLLAMA_ON_STARTUP` | `false` | Warm model at backend startup. |
| `SAVE_LAST_CAPTURE` | `false` | Persist last original JPEG. |
| `LAST_CAPTURE_PATH` | `data/last_capture.jpg` | Last capture destination. |
| `CORS_ORIGINS` | `*` | Allowed browser origins. |

### Backend API

| Method and route | Inputs | Output / behavior |
|---|---|---|
| `GET /` | — | Dashboard HTML. |
| `GET /health` | — | Backend mode, model reachability, configured endpoints. |
| `GET /api/status` | — | Controller status/reachability, latest decision, counters and auto-mode state. |
| `POST /classify` | JSON `event`, `sensor`, optional `image_base64`; raw `image/jpeg`; or multipart `image` | Decision plus `sku`, `category`, `condition`, `cmd`, and `empty_skipped`. JSON example: `{"event":"object_detected","sensor":"ir_j2"}`. |
| `GET /api/packing` | — | Packing loop status and queue depth. |
| `POST /api/packing/start` | — | Start camera preclassification/forward loop. |
| `POST /api/packing/stop` | — | Stop future loop work. |
| `POST /api/camera/capture` | — | Return JPEG. |
| `GET /api/packing/preview` | — | Return latest packing JPEG. |
| `POST /api/conveyor/forward` | JSON `{"duration_ms":1..15000}` | Proxy a forward move. |
| `POST /api/conveyor/reverse` | JSON `{"duration_ms":1..15000}` | Proxy a reverse move. |
| `POST /api/classify/test` | multipart `image` | Manual classification detail record. |
| `GET /api/classifications` | `limit` 1..500, optional `decision` | Classification rows. |
| `GET /api/commands` | `limit` 1..500 | Command rows. |
| `GET /api/stats` | — | Decision/category/component totals, latency and event counts. |
| `GET /api/snapshots/{filename}` | JPEG filename | Saved JPEG, if enabled and present. |
| `GET /api/events/stream` | — | Server-sent event stream. |
| `POST /api/auto/start` | Optional JSON: `step_duration_ms`, `poll_interval_ms`, `pause_on_bin_full`, `max_consecutive_errors` | Start legacy periodic controller runner. |
| `POST /api/auto/stop` | — | Stop legacy runner. |

Copyable smoke checks (start backend first):

```bash
curl -i http://127.0.0.1:8000/health
curl -i -X POST http://127.0.0.1:8000/classify -H 'Content-Type: application/json' -d '{"event":"smoke_test","sensor":"manual"}'
curl -i http://127.0.0.1:8000/api/packing
curl -i -X POST http://127.0.0.1:8000/api/conveyor/forward -H 'Content-Type: application/json' -d '{"duration_ms":1000}'
```

The manual move requires a reachable, armed controller; it actuates hardware. Firmware's own controller endpoints are `GET /status`, `POST /con_for`, and `POST /con_rev`, with duration via query `t` or JSON `t` (1–15000 ms).

## CAD and 3D files

All five STEP files are linked directly; filenames alone do not establish dimensions or final assembly membership.

| File | Description |
|---|---|
| [BO Motor Wheel.step](CADD/BO%20Motor%20Wheel.step) | BO motor wheel model. |
| [BO Wheel Axle 92 mm.step](CADD/BO%20Wheel%20Axle%2092%20mm.step) | Wheel axle model; `92 mm` is part of filename only. |
| [box.step](CADD/box.step) | Box model. |
| [final.step](CADD/final.step) | Model named final; assembly contents are not documented in repository text. |
| [stand.step](CADD/stand.step) | Stand model. |

See [CADD/README.md](CADD/README.md) for the inventory.

## PCB files

- KiCad project: [hardware_hack.kicad_pro](PCB/hardware_hack/hardware_hack.kicad_pro)
- Board: [hardware_hack.kicad_pcb](PCB/hardware_hack/hardware_hack.kicad_pcb)
- Schematic: [hardware_hack.kicad_sch](PCB/hardware_hack/hardware_hack.kicad_sch)
- Symbol libraries: [hardware_hack.kicad_sym](PCB/hardware_hack/hardware_hack.kicad_sym), [GD005-Glyph-C5.kicad_sym](PCB/hardware_hack/GD005-Glyph-C5.kicad_sym), [sym-lib-table](PCB/hardware_hack/sym-lib-table)
- Footprint table/library: [fp-lib-table](PCB/hardware_hack/fp-lib-table), [GD005-Glyph-C5.kicad_mod](PCB/hardware_hack/hardware_hack.pretty/GD005-Glyph-C5.kicad_mod), [GM010-Headers.kicad_mod](PCB/hardware_hack/hardware_hack.pretty/GM010-Headers.kicad_mod), and [footprint library README](PCB/hardware_hack/hardware_hack.pretty/README.md)
- Fabrication archive: [hardware_hack_REV1_FINAL_Gerbers.zip](PCB/hardware_hack_REV1_FINAL_Gerbers.zip)

**Public Project URL:** **PENDING: add EasyEDA/CircuitSpell Public Project URL (if applicable).** The repository contains KiCad sources; no EasyEDA/CircuitSpell URL is recorded.

## CraftifAI FirmGen deliverables

Exported runs and conversations are under [FirmGen/ChatsAndRuns](FirmGen/ChatsAndRuns/README.md). Key source exports include [FirmGen_Conveyor_PRD.md](FirmGen/ChatsAndRuns/FirmGen_Conveyor_PRD.md), [My_Firmware-run.html](FirmGen/ChatsAndRuns/My_Firmware-run.html), [My_Firmware-run2.html](FirmGen/ChatsAndRuns/My_Firmware-run2.html), [My_Firmware-run3.html](FirmGen/ChatsAndRuns/My_Firmware-run3.html), and the exported chats [chat-213b70aa-aed1-49dc-8c26-498fae55a631.html](FirmGen/ChatsAndRuns/chat-213b70aa-aed1-49dc-8c26-498fae55a631.html), [chat-6953563d-7cc4-4762-b25b-06eff62bec67.html](FirmGen/ChatsAndRuns/chat-6953563d-7cc4-4762-b25b-06eff62bec67.html), and [chat-9f501627-3741-4af9-8442-481177d1b9ab.html](FirmGen/ChatsAndRuns/chat-9f501627-3741-4af9-8442-481177d1b9ab.html). Also see the [FirmGen PRD PDF](FirmGen/PRD.pdf).

The one image in the repository is a packing console UI capture, not a FirmGen task-list or iteration-history screen:

![Packing console screenshot](media/Screenshot_20261219_114436.png)

*Existing console screenshot; controller shown offline in the captured state.*

**PENDING: add FirmGen task-list / generated-plan / iteration-history screenshots.** No image file showing these deliverables is present.

## Project photos

The repository contains no hardware/prototype/progress photos and no team group photo. The single dashboard screenshot is documented above and is not a hardware photo. Add 4–6 project photos and one team group photo before submission.

## Limitations and next steps

- The capture path uses single JPEG frames; no optical calibration, tiny-marking resolution validation, controlled lighting study, or accuracy results are documented.
- Local VLM inference is not a hard real-time guarantee. Backend and firmware timeouts are bounded, but cold-model timing depends on host hardware.
- The backend packing decision queue is in memory and is lost on restart. SQLite stores history, but no persistent order/batch traceability or label-printing workflow is implemented.
- `empty_belt` is represented to the current firmware as REJECT with `empty_skipped: true`; the controller has no no-op/skip branch and may move the reject servo/count.
- Physical routing is a single diverter with accept/reject destinations; multi-SKU bin routing, weighing, QR/barcode scanning, and label printing are not implemented in the checked-in controller workflow.
- Firmware currently leaves motor PWM inhibited until GPIO15 is checked on the installed module. Wi-Fi settings remain placeholders by default. The repository contains no commissioning evidence.
- The separate YOLOE/DINOv2 golden-sample experiment is not integrated with the backend or motor controller, and its similarity score is not a validated defect metric.
- No hardware photos, wiring image, demo video, roster, or measured BOM costs are included.

Next iteration: commission GPIO15 and power/wiring safely; capture representative product images under defined optics/lighting; measure end-to-end latency and classification quality; add explicit no-op behavior for empty belt; persist order/batch identifiers and decisions; validate guarded changeover and traceability; add calibrated weighing/label/QR options if required; document demonstrations and hardware evidence.

## Team and submission checklist

| Name | Role / contribution |
|---|---|
| PENDING: add teammate names | PENDING: add roles and contributions |

| Hackathon guideline | Status | Location / remaining work |
|---|:---:|---|
| Public repository | [ ] | Remote configured as `git@github.com:K-Surya/Hardware_Hackathon4.0_Automatic_Packager.git`; public visibility is not verified. |
| README details | [x] | This submission README and linked folder READMEs. |
| CAD `.STEP` files | [x] | Five files in [CADD](CADD/README.md). |
| PCB + Gerbers / Public URL | [x] | KiCad source and Gerber ZIP in [PCB](PCB/README.md); **PENDING** public URL if applicable. |
| Firmware + FirmGen export | [x] | [Firmware](Firmware/README.md) and exported run/chat files in [FirmGen](FirmGen/README.md). |
| FirmGen screenshots | [ ] | **PENDING:** task-list / generated-plan / iteration screenshots. |
| 4–6 photos + team photo | [ ] | **PENDING:** four to six hardware/progress photos and one group photo. |
| 1–2 min demo video | [ ] | **PENDING:** hosted URL. |
| Team roster | [ ] | **PENDING:** names and roles. |

## Repository and provenance

Git remote: `git@github.com:K-Surya/Hardware_Hackathon4.0_Automatic_Packager.git`. The checked-out branch's visibility and publication state are not asserted here. Technical values in this README are transcribed from repository files; unspecified measurements, quantities, prices, and test outcomes remain TBD.
