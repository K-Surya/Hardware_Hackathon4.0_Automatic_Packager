[🏠 Home](../../../../../README.md)
[Parent](../README.md)
Related: [Backend](../../../../../Backend/README.md) · [Firmware](../../../../README.md) · [Model pipeline](../../../../../ModelPipeline/README.md) · [CAD](../../../../../CADD/README.md) · [FirmGen](../../../../../FirmGen/README.md)

# esp32

ESP-IDF implementation for boot/runtime, motor/servo PWM, sensors, Wi-Fi, and HTTP APIs. Hardware assignments are from `app_config.h`; inspect the PRD for voltage/wiring caveats.

## Contents

| Entry | Description |
|---|---|
| [boot_platform.c](boot_platform.c) | C firmware source/header. |
| [conveyor_runtime.c](conveyor_runtime.c) | C firmware source/header. |
| [http_api.c](http_api.c) | C firmware source/header. |
| [motor_ctrl.c](motor_ctrl.c) | C firmware source/header. |
| [sensors.c](sensors.c) | C firmware source/header. |
| [servo_ctrl.c](servo_ctrl.c) | C firmware source/header. |
| [wifi_net.c](wifi_net.c) | C firmware source/header. |
