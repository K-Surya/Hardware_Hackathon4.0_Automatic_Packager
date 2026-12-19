# PRD: Automated Sorting Conveyor Controller (GD005-Glyph-C5)

## 1. Overview & Scope
Firmware for the conveyor belt, sensor, and diverter gate controller in an automated packaging prototype. Runs on a USB-powered PCBCupid GD005-Glyph-C5 (ESP32-C5) using **ESP-IDF v5.5 or later compatible release with ESP32-C5 support (C / FreeRTOS)**.

Connects to Wi-Fi (STA mode), auto-arms the TB6612FNG motor driver (`STBY` HIGH with belt stationary), executes timed conveyor moves commanded via HTTP REST, stops immediately on IR object detection, queries a laptop backend (`/classify`) over HTTP REST, diverts the item using an MG90S servo (`ACCEPT` -> Bin A, `REJECT` -> Bin B), clears the belt, returns the servo to Neutral, and waits for the next `CON_FOR` command.

**Out of scope:**
- No `/start` or `/stop` HTTP endpoints (auto-arm on boot overrides any `START` gate note in the schematic).
- No ESP32-CAM (`J5`) firmware, camera capture, or image processing (handled separately by the laptop backend).
- No USB CDC command input (Native USB CDC is strictly read-only debug logging).
- No `UART0` usage, no BLE/Zigbee/Thread, no OTA updates, no MQTT/WebSockets, no deep sleep, no web UI, no `SKIP` sorting branch, no persistent NVS counters.

## 2. Target Hardware, Power & Pin Map
- **MCU / Board:** PCBCupid `GD005-Glyph-C5` (`U1`, ESP32-C5), USB powered; `+3V3` rail feeds `U2.VCC` and `J2.VCC`.
- **Console / Logging:** Native **USB Serial/JTAG (CDC)** for **read-only debug logs**. **Disable application `UART0` console completely** (`CONFIG_ESP_CONSOLE_USB_SERIAL_JTAG=y`, `UART_NUM_0` unused) because `uTx` (`GPIO11`) drives `MOTOR_B_IN1`.
- **External Power:** `12 V` (`J1`/`J8`) -> `SY81103` buck (`U3`, `J9`) -> `+5V_EXT` feeding `J3` (ultrasonic), `J4` (MG90S), `J5` (camera power only), and `J10` (`U2.VM`). Shared `GND` across all rails.
- **Prototype alternative:** If using the verified 3.3 V ultrasonic module on jumper wires, power it from 3V3 and connect ECHO directly to GPIO1 only after verifying peak voltage. For the original PCB use the 5 V supply and divider; if converting to 3.3 V, isolate J3 VCC from 5 V, bypass R1 and omit R2/R3. Firmware GPIOs are identical.
- **Hardware Safety Notes:**
  - `R4` (`10 kΩ`) pulls `MOTOR_EN` (`STBY`) LOW to `GND` during reset and boot.
  - Leave onboard `BATT_MSR` open (`GPIO1` receives divided `US_ECHO`).
  - `J3` `US_ECHO_RAW` passes through `R1=10 kΩ` / `R2=10 kΩ` / `R3=4.7 kΩ` divider (ratio `14.7/24.7 ≈ 0.595`, `5.0 V -> 2.98 V` at `GPIO1`). Do not enable internal pull-up/pull-down on `GPIO1`.
  - GPIO15 Compatibility: MOTOR_B_PWM is assigned to GPIO15 (D15). Verify that GPIO15 is available on the installed Glyph C5 module and is not reserved for flash or PSRAM before initializing LEDC PWM. Retain the existing pin assignment unless a hardware conflict is confirmed.
  - `J5` camera shares `+5V_EXT` with motors and servo; avoid simultaneous hard stall starts (see soft-start and actuation sequencing).

### Pin Map (`U1` -> Peripherals)
**Firmware generation rule:** Use only the native GPIO column for GPIO and LEDC configuration. U1 pin numbers are KiCad symbol pin numbers, not native GPIO numbers or manufacturer physical header numbering. Do not remap any GPIO automatically. Checked against hardware_hack(3).kicad_sch and the supplied Glyph C5 pinout. Actual fabricated footprint pad mapping is not independently verified.
| U1 schematic pin | Board label | Net | Connected To | GPIO | Direction | Notes |
|---|---|---|---|---|---|---|
| 7 | `D10` | `MOTOR_A_PWM` | `U2.1` (`PWMA`) | `GPIO10` | Out (LEDC PWM) | Main belt Motor A (`J6`) |
| 8 | `D15` | `MOTOR_B_PWM` | `U2.6` (`PWMB`) | `GPIO15` | Out (LEDC PWM) | Main belt Motor B (`J7`); **PSRAM `SPICS1` warning** |
| 11 | `SCK` | `MOTOR_EN` | `U2.9` (`STBY`) + `R4` | `GPIO23` | Out | External `10 kΩ` pull-down to `GND`; boot LOW |
| 12 | `MOSI` | `IR_OUT` | `J2.3` (IR Sensor) | `GPIO24` | In | Active-LOW, `3.3 V` only |
| 15 | `TX` | `MOTOR_B_IN1` | `U2.4` (`BIN1`) | `GPIO11` | Out | **Disables UART0**; Motor B dir 1 |
| 20 | `D9` | `MOTOR_B_IN2` | `U2.5` (`BIN2`) | `GPIO9` | Out | Motor B dir 2 |
| 21 | `D8` | `SERVO_PWM` | `J4.3` (`MG90S`) | `GPIO8` | Out (LEDC PWM) | `50 Hz` diverter gate |
| 23 | `A6` | `US_TRIG` | `J3.2` (`HC-SR04`) | `GPIO6` | Out | `10 µs` trigger pulse |
| 26 | `A1` | `US_ECHO` | Divider tap (`R1`/`R2`) | `GPIO1` | In | `5 V -> 2.98 V` divided echo; keep MSR open |
| 27 | `SDA` | `MOTOR_A_IN1` | `U2.3` (`AIN1`) | `GPIO4` | Out | Motor A dir 1 |
| 28 | `SCL` | `MOTOR_A_IN2` | `U2.2` (`AIN2`) | `GPIO5` | Out | Motor A dir 2 |

*Unused pins (leave unconfigured):* `RESET`, `IO28`, `IO0`, `D26`, `D27`, `MISO`, `uRx`, `+BATT`, `EN`, `VBUS`, `D7`, `D3`, `D2`.

## 3. Peripheral Specs & Tunable Defaults (`app_config.h`)
All tunable values must be defined as `#define` macros (or `Kconfig` symbols mapped to macros) in one header.

- **Dual Motors on Single Belt (`U2` GM010 / TB6612FNG, `J6` + `J7`):**
  - Motor A and Motor B **drive the same belt in lockstep** for torque and balance; never drive one while leaving the other stopped/braked.
  - `#define MOTOR_PWM_FREQ_HZ 1000` (tunable, LEDC 10-bit resolution).
  - `#define MOTOR_RUN_DUTY_PCT 70` (tunable, applied equally to `PWMA` and `PWMB`).
  - `#define MOTOR_SOFT_START_MS 150` (ramp duty `0% -> MOTOR_RUN_DUTY_PCT` to reduce `+5V_EXT` surge).
  - `#define MOTOR_B_INVERT_DIR 0` (`0` = same logic as Motor A, `1` = flip `BIN1`/`BIN2` for mirrored mounting).
  - Forward: `AIN1=1, AIN2=0` (Motor B follows `MOTOR_B_INVERT_DIR`). Reverse: inverted.
  - Active stop (on IR detect): TB6612FNG short-brake (`IN1=1, IN2=1, PWM=0%`) for `MOTOR_BRAKE_MS 80`, then coast/idle stop (`IN1=0, IN2=0, PWM=100%`, STBY HIGH); PWM LOW is short-brake, not coast. Boot may retain PWM=0% with STBY LOW.
- **IR Obstacle Sensor (`J2`, `GPIO24`):**
  - Active-LOW (`0` = object present, `1` = clear).
  - `#define IR_DEBOUNCE_MS 50` (continuous LOW required to trigger).
  - Edge-latched triggering: trigger on debounced falling edge (`HIGH -> LOW`) only, to prevent repeated `/classify` calls if an object remains stopped under the sensor.
- **MG90S Diverter Servo (`J4`, `GPIO8`):**
  - `50 Hz` LEDC PWM (`20000 µs` period, 12-bit resolution recommended; verify LEDC configuration succeeds for smooth pulse steps).
  - `#define SERVO_ANGLE_NEUTRAL 90` (`1500 µs` / `7.5%` duty).
  - `#define SERVO_ANGLE_ACCEPT 45` (`1000 µs` / `5.0%` duty — Bin A).
  - `#define SERVO_ANGLE_REJECT 135` (`2000 µs` / `10.0%` duty — Bin B).
  - `#define SERVO_SETTLE_MS 300` (wait after commanding angle before advancing belt).
- **HC-SR04 Ultrasonic Sensor (`J3`, `GPIO6` TRIG, `GPIO1` ECHO) — Warning Only:**
  - `10 µs` HIGH trigger pulse; measure ECHO HIGH width with `esp_timer_get_time()`.
  - `#define US_ECHO_TIMEOUT_US 30000` (~5 m max; on timeout report `-1.0` cm, do not trip bin-full).
  - Distance conversion: `distance_cm = echo_us / 58.0f`.
  - `#define US_POLL_INTERVAL_MS 250` (background periodic sampling, non-blocking).
  - `#define BIN_FULL_THRESHOLD_CM 10.0f`
  - `#define BIN_FULL_CONSEC_READINGS 3` (debounce consecutive `< 10.0f` valid reads).
  - Action: warning-only. Set `bin_full = true` in `GET /status` and log `[WARN] BIN_FULL distance=<x>cm`; **do not halt belt or block commands**.
- **Conveyor & Network Timings:**
  - `#define CON_MAX_DURATION_MS 15000` (reject HTTP requests above this cap).
  - `#define RUN_TO_CLEAR_MS 1500` (forward advance time after servo settles).
  - `#define HTTP_CLIENT_TIMEOUT_MS 3000` (for laptop `/classify` call).

## 4. Wi-Fi & Configuration (`Kconfig.projbuild` / `#define`)
Use `menuconfig` (`Kconfig.projbuild`) with `#define` fallbacks for:
- `CONFIG_WIFI_STA_SSID` (`"<WIFI_SSID>"`)
- `CONFIG_WIFI_STA_PASSWORD` (`"<WIFI_PASSWORD>"`)
- `CONFIG_LAPTOP_API_HOST` (`"<LAPTOP_IP>"`)
- `CONFIG_LAPTOP_API_PORT` (`8000`)
- `CONFIG_HTTP_SERVER_PORT` (`80`)
- Auto-reconnect on Wi-Fi disconnect with bounded backoff. Initialize `nvs_flash` strictly for ESP-IDF Wi-Fi driver calibration/state.

## 5. Bidirectional HTTP REST Specification

### A. Controller as HTTP Server (incoming commands)
Start `esp_http_server` once Wi-Fi acquires an IP. Validate inputs and return `Content-Type: application/json`. Reserve the IDLE state atomically when accepting a move; reject concurrent requests with 409. Endpoints must **not** block waiting for motor motion to finish (post command event to the FSM queue and return immediately).

1. **`POST /con_for`**
   - Duration input: query parameter `?t=<ms>` **or** JSON body `{"t": <ms>}` (if both present, query param takes precedence or validate consistently).
   - Valid range: integer `1 <= t <= CON_MAX_DURATION_MS`.
   - Success (`200 OK`, only when `state == IDLE` and `stby == true`, subject to unresolved-object interlock):
     `{"status":"ok","action":"CON_FOR","duration_ms":<ms>}`
   - Invalid duration (`400 Bad Request`): `{"status":"error","reason":"invalid_duration"}`
   - Busy/not armed (`409 Conflict`): `{"status":"error","reason":"busy","state":"<STATE>"}`

2. **`POST /con_rev`**
   - Same duration input and validation as `POST /con_for`. Return 409 if an unresolved object is present.
   - Success (`200 OK`, only when `state == IDLE` and `stby == true`, subject to unresolved-object interlock):
     `{"status":"ok","action":"CON_REV","duration_ms":<ms>}`
   - Ignore IR sorting triggers while running `CON_REV`.

3. **`GET /status`**
   - Always available once HTTP server is up (`200 OK`):
     ```json
     {
       "state": "IDLE",
       "stby": true,
       "ir_triggered": false,
       "ultrasonic_cm": 24.5,
       "bin_full": false,
       "accept_count": 0,
       "reject_count": 0
     }
     ```
   - `state` values: `BOOT_WAIT_WIFI`, `IDLE`, `CON_FOR`, `CON_REV`, `CLASSIFYING`, `SORTING`.
   - `ultrasonic_cm`: last valid reading (`-1.0` if timed out/no reading yet).

### B. Controller as HTTP Client (outgoing classification request)
- Triggered during `CON_FOR` or `IDLE` on a debounced falling edge (`LOW` for `50 ms`), or by a stationary retry of a pending object.
- **Request:** `POST http://<LAPTOP_API_HOST>:<LAPTOP_API_PORT>/classify`
  - Header: `Content-Type: application/json`
  - Timeout: `HTTP_CLIENT_TIMEOUT_MS` (`3000 ms`)
  - Body: `{"event":"object_detected","sensor":"ir_j2"}`
- **Expected Response (`200 OK` JSON):**
  - `{"decision":"ACCEPT"}` -> select ACCEPT, move servo to `SERVO_ANGLE_ACCEPT` (`45°`, Bin A).
  - `{"decision":"REJECT"}` -> select REJECT, move servo to `SERVO_ANGLE_REJECT` (`135°`, Bin B).
- **Failure / Timeout / Invalid JSON Policy:**
  - Any non-`200` status, connection error, timeout, malformed JSON, or decision other than `"ACCEPT"`/`"REJECT"`: keep belt stopped, leave servo at Neutral, do **not** blindly sort, log `[ERR] CLASSIFY_FAILED reason=<...>`, return to `IDLE` with an unresolved-object latch. A subsequent `/con_for` retries classification while stationary if the object is still present; reject reverse while unresolved. Clear the latch only after successful sorting or confirmed manual removal (debounced IR HIGH).

## 6. Deterministic State Machine (`conveyor_fsm`)
1. **`BOOT_WAIT_WIFI`:** Hold `STBY` (`GPIO23`) LOW, `IN1/IN2` LOW, `PWMA/PWMB` = `0%`, set servo to Neutral (`90°`). Initialize USB CDC logging (`UART0` disabled), GPIO, LEDC, ultrasonic timer, and Wi-Fi STA. Log `[BOOT] INIT_DONE`.
2. **Arm on Wi-Fi IP:** When `IP_EVENT_STA_GOT_IP` fires, start HTTP server, confirm motor direction/PWM outputs are `0`, drive `STBY` HIGH (`stby = true`), arm IR edge detector, log `[STATE] ARMED ip=<ip>`, transition to `IDLE` (belt remains stationary).
3. **`IDLE`:** Motors OFF, `STBY` HIGH, servo at Neutral. Accept `POST /con_for` or `POST /con_rev` subject to unresolved-object interlock. If IR is already LOW on a forward command, classify while stationary instead of advancing. If an object is newly inserted (debounced falling edge `HIGH->LOW` on `IR_OUT`), also allow transitioning directly to `CLASSIFYING` (keeps belt stopped and calls `/classify`).
4. **`CON_FOR`:** Soft-start Motor A & B forward for requested `duration_ms`.
   - If timer expires cleanly -> stop motors, transition to `IDLE`.
   - If IR triggers (debounced LOW `50 ms`) -> **immediately** brake/stop both motors, cancel move timer, log `[EVENT] OBJECT_DETECTED`, transition to `CLASSIFYING`.
5. **`CON_REV`:** Soft-start Motor A & B in reverse for requested `duration_ms`. Ignore IR sorting triggers. On timer expiry -> stop motors, transition to `IDLE`.
6. **`CLASSIFYING`:** Motors OFF, servo Neutral. Execute blocking `POST /classify` in FSM task (keeping `esp_http_server` responsive for `GET /status`).
   - Valid `ACCEPT` or `REJECT` -> store decision, log `[CLASSIFY] decision=<DECISION>`, transition to `SORTING`.
   - Error/timeout -> log `[ERR] CLASSIFY_FAILED`, do not sort, latch unresolved object, transition to `IDLE`.
7. **`SORTING`:** Stagger actuator loads to protect `+5V_EXT`:
   1. Set servo to `45°` (`ACCEPT`) or `135°` (`REJECT`).
   2. Wait `SERVO_SETTLE_MS` (`300 ms`).
   3. Soft-start Motor A & B forward for `RUN_TO_CLEAR_MS` (`1500 ms`).
   4. Stop both motors.
   5. Return servo to Neutral (`90°`) and wait `SERVO_SETTLE_MS` (`300 ms`).
   6. Increment the matching counter once after successful timed clear and servo return (not independent bin delivery verification). Transition to `IDLE`, log `[STATE] IDLE`, await next `CON_FOR` command.

## 7. Error Handling & Safe Defaults
- On reset, watchdog, or brownout recovery: `STBY` stays LOW via `R4` + boot init until Wi-Fi connects.
- On Wi-Fi disconnect (`WIFI_EVENT_STA_DISCONNECTED`): immediately stop active motors, set `STBY` LOW (`stby = false`), log `[WARN] WIFI_LOST`, return to `BOOT_WAIT_WIFI` until reconnected and re-armed. Disable STBY immediately via a safety path independent of the blocking FSM. Cancel pending motion and stale classification responses; never resume an interrupted move automatically. Serialize motor enable with disconnect handling so stale tasks cannot re-enable STBY. Require manual clearance if sorting was interrupted and object location is uncertain.
- Use non-blocking FreeRTOS task + queue architecture (`conveyor_fsm`, `us_sensor_task`, `esp_http_server` task). Never busy-wait inside an HTTP handler.
- Log all state transitions, IR events, `/classify` results, timeouts, and bin-full warnings concisely over USB CDC (`ESP_LOGI`/`ESP_LOGW`/`ESP_LOGE`).

## 8. Suggested Minimal Module Layout
- `main/app_config.h` — Pin map, tunable `#define` defaults, Kconfig bindings.
- `main/Kconfig.projbuild` — Wi-Fi SSID/password, laptop host/port, HTTP server port.
- `main/motor_ctrl.[ch]` — Dual-channel synchronized TB6612FNG + LEDC soft-start & brake.
- `main/servo_ctrl.[ch]` — 50 Hz LEDC MG90S driver.
- `main/sensors.[ch]` — Debounced active-LOW IR + periodic HC-SR04 reader.
- `main/wifi_net.[ch]` — Wi-Fi STA init, auto-reconnect, IP-ready callback/event.
- `main/http_api.[ch]` — `esp_http_server` (`/con_for`, `/con_rev`, `/status`) + `esp_http_client` (`/classify`).
- `main/conveyor_fsm.[ch]` — Deterministic state machine task + counters.
- `main/main.c` — Boot sequencing and task startup.

## 9. Acceptance Criteria
1. **Boot & Safety:** On boot before Wi-Fi IP, `GPIO23` (`STBY`) stays LOW, motors stay off, servo holds `90°`, USB CDC prints `[BOOT] INIT_DONE`, and application logging never uses UART0; ROM boot output may occur while STBY is LOW.
2. **Auto-Arm:** Once Wi-Fi gets an IP, `STBY` goes HIGH, belt remains stationary, `GET /status` returns `state: "IDLE"`, `stby: true`, and `accept_count: 0`, `reject_count: 0`.
3. **Timed Moves & Validation:** `POST /con_for?t=2000` and `POST /con_rev` with `{"t": 1500}` return HTTP `200` with exact JSON, run both motors in lockstep, and stop after duration expires. `t=0` or `t=99999` returns HTTP `400`. Commands while busy return HTTP `409`.
4. **IR Stop & Sort Cycle:** Triggering `IR_OUT` LOW for `>=50 ms` during `CON_FOR` brakes both motors immediately, calls `POST /classify`, moves servo (`45°` for `ACCEPT`, `135°` for `REJECT`), waits `300 ms`, runs belt `1500 ms`, stops belt, returns servo to `90°`, increments the matching counter, and returns to `IDLE`.
5. **Fail-Safe Classify:** With laptop backend offline or returning invalid JSON, `/classify` times out after `3000 ms`, logs `[ERR] CLASSIFY_FAILED`, keeps belt stopped and servo at `90°`, does not increment counts, and returns to `IDLE`.
6. **Bin-Full Warning:** Holding target `< 10 cm` from HC-SR04 for 3 consecutive valid reads sets `bin_full: true` in `GET /status` and logs `[WARN] BIN_FULL` without halting conveyor operation.

## 10. FirmGen implementation instructions
- Generate a complete buildable ESP-IDF project targeting `esp32c5` with CMakeLists.txt, sdkconfig.defaults, Kconfig.projbuild and the modules above.
- Use native GPIO constants: MOTOR_A_PWM=10, MOTOR_B_PWM=15, MOTOR_EN=23, IR_OUT=24, MOTOR_B_IN1=11, MOTOR_B_IN2=9, SERVO_PWM=8, US_TRIG=6, US_ECHO=1, MOTOR_A_IN1=4, MOTOR_A_IN2=5.
- Use separate LEDC timers for motor PWM and servo PWM; check all initialization return values and keep STBY LOW on failure. Do not enable GPIO15 PWM until module compatibility is confirmed during hardware commissioning.
- Keep Wi-Fi credentials and laptop IP configurable; do not invent actual values.
- Preserve the existing REST interface, stop-and-sort workflow and tunable defaults. Do not add FIFO, camera firmware, new endpoints or change GPIO assignments.
- Include build/flash/monitor commands and a short hardware commissioning checklist. Verify IR polarity, motor direction, servo travel, supply stability and GPIO15 availability before loaded operation.
- Test disconnect during classification, motor ramp and sorting; verify no stale response restarts motion. Test stationary retry after classification failure.
- Use bounded waits for ultrasonic measurement and HTTP operations. Report timeout as -1.0 cm and reset the consecutive bin-full reading count on invalid samples.
- Do not claim hardware tests have passed merely because firmware builds.
