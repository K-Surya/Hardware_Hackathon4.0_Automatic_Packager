[🏠 Home](../../../../README.md)
[Parent](../README.md)
Related: [Backend](../../../../Backend/README.md) · [Firmware](../../../README.md) · [Model pipeline](../../../../ModelPipeline/README.md) · [CAD](../../../../CADD/README.md) · [FirmGen](../../../../FirmGen/README.md)

# interfaces

C headers defining the platform and service boundaries for boot, runtime, HTTP, motor, sensors, servo, and Wi-Fi. Implementations are in `platforms/esp32/`; the state machine is in `services/`.

## Contents

| Entry | Description |
|---|---|
| [boot_platform.h](boot_platform.h) | C firmware source/header. |
| [conveyor_runtime.h](conveyor_runtime.h) | C firmware source/header. |
| [http_api.h](http_api.h) | C firmware source/header. |
| [motor_ctrl.h](motor_ctrl.h) | C firmware source/header. |
| [sensors.h](sensors.h) | C firmware source/header. |
| [servo_ctrl.h](servo_ctrl.h) | C firmware source/header. |
| [wifi_net.h](wifi_net.h) | C firmware source/header. |
