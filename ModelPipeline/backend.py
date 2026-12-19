import json
import sys
import time
from datetime import datetime
import requests
from ollama import chat

# --- Config ---
RAW_IP = sys.argv[1] if len(sys.argv) > 1 else "192.168.4.1"  # pass IP as CLI arg or edit here
ESP32_IP = RAW_IP.replace("http://", "").replace("https://", "").strip("/")
CAPTURE_URL = f"http://{ESP32_IP}/capture"

MODEL = "qwen3-vl:4b"
POLL_INTERVAL = 0.2                 # seconds between captures
SKIP_DUPLICATE_UNTIL_EMPTY = False  # set True once parts have gaps between them on the belt

# Active product list (edit freely; schema updates automatically)
CATALOG = {
    "capacitor":     {"category": "electrical", "cmd": "A", "hint": "small cylindrical electronic component with two metal leads"},
    "bo_motor":      {"category": "electrical", "cmd": "A", "hint": "bright yellow rectangular DC gear motor with white shaft"},
    "breadboard":    {"category": "electrical", "cmd": "A", "hint": "white rectangular plastic solderless board with grid of tiny holes"},
    "wrench":        {"category": "mechanical", "cmd": "B", "hint": "flat silver metal spanner or wrench"},
    "screwdriver":   {"category": "mechanical", "cmd": "B", "hint": "metal shaft with translucent green plastic handle"},
    "wire_stripper": {"category": "mechanical", "cmd": "B", "hint": "pliers or stripper tool with blue rubber handles"},
}

SKU_OPTIONS = list(CATALOG.keys()) + ["unknown", "empty_belt"]

RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "sku": {"type": "string", "enum": SKU_OPTIONS},
        "condition": {"type": "string", "enum": ["good", "damaged", "na"]},
    },
    "required": ["sku", "condition"],
}

catalog_lines = "\n".join(f"- {k}: {v['hint']}" for k, v in CATALOG.items())
PROMPT = f"""Look at the center of this conveyor camera image.
If NO electrical or mechanical component is present (empty belt/table, shadows, or stray clutter only), set `sku` to 'empty_belt' and `condition` to 'na'.
If a component IS present, pick ONLY one `sku` from:
{catalog_lines}
- unknown: a component or object is present, but does not match any catalog item above

Set `condition` to 'good', 'damaged' (visibly broken, bent, cracked, or missing parts), or 'na' (for unknown/empty_belt).
Return JSON matching the schema."""


def fetch_jpeg(url: str) -> bytes | None:
    try:
        # Connection: close avoids stale keep-alive sockets on ESP32 CameraWebServer
        resp = requests.get(url, headers={"Connection": "close"}, timeout=(3, 5))
        resp.raise_for_status()
        data = resp.content
        if not data or not data.startswith(b"\xff\xd8"):
            print(f"\n[WARN] Non-JPEG response from {url} ({len(data)} bytes)")
            return None
        return data
    except requests.RequestException as e:
        print(f"\n[WARN] Capture failed: {e}")
        return None


def identify_component(jpg_bytes: bytes) -> dict:
    resp = chat(
        model=MODEL,
        messages=[{
            "role": "user",
            "content": PROMPT,
            "images": [jpg_bytes],
        }],
        format=RESPONSE_SCHEMA,
        think=False,
        keep_alive="10m",
        options={"temperature": 0},
    )
    return json.loads(resp.message.content)


def main() -> None:
    print(f"Polling {CAPTURE_URL} using {MODEL} (Ctrl+C to stop)")
    empty_count = 0
    item_present = False

    while True:
        t0 = time.perf_counter()
        jpg_bytes = fetch_jpeg(CAPTURE_URL)
        if jpg_bytes is None:
            time.sleep(1.0)
            continue

        try:
            result = identify_component(jpg_bytes)
        except Exception as e:
            print(f"\n[WARN] Inference failed: {e}")
            time.sleep(0.5)
            continue

        dt = time.perf_counter() - t0
        sku = result.get("sku", "unknown")
        condition = result.get("condition", "na")
        ts = datetime.now().strftime("%H:%M:%S")

        if sku == "empty_belt":
            empty_count += 1
            item_present = False
            print(f"\r[{ts}] Empty - skipped ({empty_count})   ", end="", flush=True)
            time.sleep(POLL_INTERVAL)
            continue

        if SKIP_DUPLICATE_UNTIL_EMPTY and item_present:
            time.sleep(POLL_INTERVAL)
            continue

        if empty_count > 0:
            print()  # move off the in-place empty status line
            empty_count = 0

        item_present = True

        if sku == "unknown":
            category, cmd = "unknown", "R"
        else:
            info = CATALOG[sku]
            category = info["category"]
            cmd = "R" if condition == "damaged" else info["cmd"]

        print(f"[{ts}] DETECTED: {sku} | category={category} | condition={condition} | cmd={cmd} ({dt:.2f}s)")
        time.sleep(POLL_INTERVAL)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
