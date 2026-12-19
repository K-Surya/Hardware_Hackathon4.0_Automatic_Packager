[🏠 Home](../../../README.md)
[Parent](../README.md)
Related: [Backend](../../../Backend/README.md) · [Firmware](../../README.md) · [Model pipeline](../../../ModelPipeline/README.md) · [CAD](../../../CADD/README.md) · [FirmGen](../../../FirmGen/README.md)

# firmware

Firmware implementation divided into config, public interfaces, reusable logic, platform-specific ESP32 code, and state-machine service. Control flow is started from the sibling `main/` project. Review GPIO15 inhibition and placeholder network settings before hardware use.

## Contents

| Entry | Description |
|---|---|
| [configs/](configs/README.md) | Central firmware pin map and timing/actuator constants plus Kconfig-backed network settings. Native GPIO assignments are in `app_config.h`; GPIO15 motor PWM commissioning gate is set disabled. |
| [interfaces/](interfaces/README.md) | C headers defining the platform and service boundaries for boot, runtime, HTTP, motor, sensors, servo, and Wi-Fi. Implementations are in `platforms/esp32/`; the state machine is in `services/`. |
| [modules/](modules/README.md) | Reusable sensor logic. It is called by the platform sensor implementation and has a paired header. |
| [platforms/](platforms/README.md) | Hardware-specific implementation boundary. ESP32-C5 platform code is under `esp32/`; reusable interfaces and service policies are siblings. |
| [services/](services/README.md) | Conveyor finite-state machine and its interface. Owns motion/sort sequencing and decision state; hardware access is routed through platform interfaces. |
| [architecture.json](architecture.json) | JSON configuration, architecture, or requirement data. |
