import json
from typing import Any
from types import SimpleNamespace

try:
    import requests
except ImportError:  # Lets mock-mode API/tests import even before extras are installed.
    class _RequestException(Exception):
        def __init__(self, *args, response=None):
            super().__init__(*args)
            self.response = response

    class _Timeout(_RequestException):
        pass

    class _HTTPError(_RequestException):
        pass

    class _RequestsUnavailable:
        RequestException = _RequestException
        Timeout = _Timeout
        HTTPError = _HTTPError

        @staticmethod
        def get(*args, **kwargs):
            raise _RequestException("requests_dependency_missing")

    requests = _RequestsUnavailable()

try:
    import ollama
except ImportError:
    ollama = SimpleNamespace(chat=lambda **_: (_ for _ in ()).throw(RuntimeError("ollama_dependency_missing")))

from app.vision_config import CATALOG, PROMPT, RESPONSE_SCHEMA, SKU_OPTIONS


class CaptureError(Exception):
    """Camera transport or JPEG validation failure with a client-safe message."""


class InferenceError(Exception):
    """Ollama transport or constrained response failure."""


def capture_jpeg(url: str) -> bytes:
    try:
        response = requests.get(url, headers={"Connection": "close"}, timeout=(3, 5))
        response.raise_for_status()
    except requests.Timeout as exc:
        raise CaptureError("camera_timeout") from exc
    except requests.RequestException as exc:
        status = getattr(getattr(exc, "response", None), "status_code", None)
        if status:
            raise CaptureError(f"camera_http_{status}") from exc
        raise CaptureError("camera_unreachable") from exc
    if not 200 <= response.status_code < 300:
        raise CaptureError(f"camera_http_{response.status_code}")
    image = response.content
    if not image:
        raise CaptureError("camera_empty_image")
    if not image.startswith(b"\xff\xd8"):
        raise CaptureError("camera_invalid_jpeg")
    return image


def identify_component(jpg_bytes: bytes, model: str = "qwen3-vl:4b") -> dict[str, str]:
    if not jpg_bytes or not jpg_bytes.startswith(b"\xff\xd8"):
        raise InferenceError("invalid_jpeg")
    try:
        response = ollama.chat(
            model=model,
            messages=[{"role": "user", "content": PROMPT, "images": [jpg_bytes]}],
            format=RESPONSE_SCHEMA,
            think=False,
            keep_alive="10m",
            options={"temperature": 0},
        )
        message = getattr(response, "message", None)
        content: Any = getattr(message, "content", None) if message is not None else None
        if content is None and isinstance(response, dict):
            content = response.get("message", {}).get("content")
    except Exception as exc:
        raise InferenceError("ollama_inference_failed") from exc
    try:
        if not isinstance(content, str):
            raise ValueError("missing_message_content")
        result = json.loads(content)
        sku, condition = result.get("sku"), result.get("condition")
        if sku not in SKU_OPTIONS or condition not in {"good", "damaged", "na"}:
            raise ValueError("response_outside_schema")
        if sku in {"unknown", "empty_belt"} and condition != "na":
            raise ValueError("invalid_condition_for_unknown_sku")
        if sku in CATALOG and condition == "na":
            raise ValueError("catalog_sku_requires_condition")
        return {"sku": sku, "condition": condition}
    except Exception as exc:
        raise InferenceError("ollama_invalid_response") from exc
