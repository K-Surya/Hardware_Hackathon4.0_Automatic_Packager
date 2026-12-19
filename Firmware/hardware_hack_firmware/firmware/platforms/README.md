[🏠 Home](../../../../README.md)
[Parent](../README.md)
Related: [Backend](../../../../Backend/README.md) · [Firmware](../../../README.md) · [Model pipeline](../../../../ModelPipeline/README.md) · [CAD](../../../../CADD/README.md) · [FirmGen](../../../../FirmGen/README.md)

# platforms

Hardware-specific implementation boundary. ESP32-C5 platform code is under `esp32/`; reusable interfaces and service policies are siblings.

## Contents

| Entry | Description |
|---|---|
| [esp32/](esp32/README.md) | ESP-IDF implementation for boot/runtime, motor/servo PWM, sensors, Wi-Fi, and HTTP APIs. Hardware assignments are from `app_config.h`; inspect the PRD for voltage/wiring caveats. |
