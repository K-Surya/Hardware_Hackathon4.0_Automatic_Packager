[🏠 Home](../../README.md)
[Parent](../README.md)
Related: [Backend](../../Backend/README.md) · [Firmware](../README.md) · [Model pipeline](../../ModelPipeline/README.md) · [CAD](../../CADD/README.md) · [FirmGen](../../FirmGen/README.md)

# hardware_hack_firmware

Buildable ESP-IDF project targeting `esp32c5`; entry/component build files are in `main/`, while application modules and ESP32 platform drivers are under `firmware/`. Configure with `idf.py menuconfig`, build with `idf.py build`, flash/monitor with `idf.py -p PORT flash monitor`. Wi-Fi credentials are placeholders and motor PWM is inhibited pending GPIO15 commissioning.

## Contents

| Entry | Description |
|---|---|
| [firmware/](firmware/README.md) | Firmware implementation divided into config, public interfaces, reusable logic, platform-specific ESP32 code, and state-machine service. Control flow is started from the sibling `main/` project. Review GPIO15 inhibition and placeholder network settings before hardware use. |
| [main/](main/README.md) | ESP-IDF component metadata, Kconfig network prompts, and application entry point. Build from the project root `Firmware/hardware_hack_firmware`, not this directory. |
| [CMakeLists.txt](CMakeLists.txt) | Python dependency list. |
| [sdkconfig](sdkconfig) | ESP-IDF project configuration. |
| [sdkconfig.defaults](sdkconfig.defaults) | ESP-IDF project configuration. |

## Build and flash

```bash
cd Firmware/hardware_hack_firmware
idf.py menuconfig
idf.py build
idf.py -p PORT flash monitor
```

Configure credentials and laptop host in menuconfig. The source sets `APP_MOTOR_B_PWM_COMMISSIONED` to `0`, so both motor PWM channels remain disabled until GPIO15 compatibility is confirmed.

