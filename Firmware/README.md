[🏠 Home](../README.md)
Related: [Backend](../Backend/README.md) · [Model pipeline](../ModelPipeline/README.md) · [CAD](../CADD/README.md) · [FirmGen](../FirmGen/README.md)

# Firmware

ESP-IDF controller source, design/requirements docs, and requirement tables. It implements ESP32-C5 motor/sensor/servo/network control and calls the backend `/classify`. It does not contain ESP32-CAM firmware. See root pin map and backend README.

## Contents

| Entry | Description |
|---|---|
| [docs/](docs/README.md) | Firmware behavior overview and FirmGen-origin controller requirements. The PRD describes intended wiring, safety behavior, and endpoint contract; source code remains the implementation authority where details differ. |
| [hardware_hack_firmware/](hardware_hack_firmware/README.md) | Buildable ESP-IDF project targeting `esp32c5`; entry/component build files are in `main/`, while application modules and ESP32 platform drivers are under `firmware/`. Configure with `idf.py menuconfig`, build with `idf.py build`, flash/monitor with `idf.py -p PORT flash monitor`. Wi-Fi credentials are placeholders and motor PWM is inhibited pending GPIO15 commissioning. |
| [sources/](sources/README.md) | Requirement source exports (JSON, CSV, XLSX) associated with firmware design. They are traceability inputs, not runtime firmware dependencies. |
