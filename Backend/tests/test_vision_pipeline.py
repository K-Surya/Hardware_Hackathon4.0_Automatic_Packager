import json
from types import SimpleNamespace

import pytest
from app.config import Settings
from app.schemas import VisionResult
from app.services.classifier import route_result
from app.services import vision
from app.services.vision import CaptureError, InferenceError, capture_jpeg, identify_component

requests = vision.requests

JPEG = b"\xff\xd8fake-jpeg-data"


class CameraResponse:
    def __init__(self, status=200, content=JPEG):
        self.status_code = status
        self.content = content

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}", response=self)


def test_capture_jpeg_validates_and_uses_connection_close(monkeypatch):
    seen = {}

    def get(url, **kwargs):
        seen.update(url=url, **kwargs)
        return CameraResponse()

    monkeypatch.setattr("app.services.vision.requests.get", get)
    assert capture_jpeg("http://camera/capture") == JPEG
    assert seen["headers"] == {"Connection": "close"}
    assert seen["timeout"] == (3, 5)


def test_camera_url_defaults_and_explicit_override():
    assert Settings(esp32_cam_ip="http://192.168.4.1/").camera_url == "http://192.168.4.1/capture"
    assert Settings(esp32_cam_url="http://camera.local/capture/").camera_url == "http://camera.local/capture"


@pytest.mark.parametrize("failure", ["timeout", "http_500", "non_jpeg"])
def test_capture_failures_are_structured(monkeypatch, failure):
    if failure == "timeout":
        def get(*args, **kwargs):
            raise requests.Timeout("slow camera")
    elif failure == "http_500":
        def get(*args, **kwargs):
            return CameraResponse(status=500, content=b"error")
    else:
        def get(*args, **kwargs):
            return CameraResponse(content=b"not jpeg")
    monkeypatch.setattr("app.services.vision.requests.get", get)
    with pytest.raises(CaptureError):
        capture_jpeg("http://camera/capture")


def test_ollama_schema_and_result(monkeypatch):
    seen = {}

    def chat(**kwargs):
        seen.update(kwargs)
        return SimpleNamespace(message=SimpleNamespace(content=json.dumps({"sku": "bo_motor", "condition": "good"})))

    monkeypatch.setattr("app.services.vision.ollama.chat", chat)
    assert identify_component(JPEG) == {"sku": "bo_motor", "condition": "good"}
    assert seen["model"] == "qwen3-vl:4b"
    assert seen["think"] is False and seen["keep_alive"] == "10m"
    assert seen["options"] == {"temperature": 0}
    assert seen["messages"][0]["images"] == [JPEG]
    assert "bo_motor" in seen["format"]["properties"]["sku"]["enum"]


@pytest.mark.parametrize("response, expected", [
    (RuntimeError("ollama offline"), "ollama_inference_failed"),
    (SimpleNamespace(message=SimpleNamespace(content="not-json")), "ollama_invalid_response"),
])
def test_ollama_failures_are_structured(monkeypatch, response, expected):
    def chat(**kwargs):
        if isinstance(response, Exception):
            raise response
        return response
    monkeypatch.setattr("app.services.vision.ollama.chat", chat)
    with pytest.raises(InferenceError, match=expected):
        identify_component(JPEG)


def test_good_catalog_items_route_by_configured_accept_categories():
    both = Settings(accept_categories="electrical,mechanical")
    electrical = route_result(VisionResult(sku="bo_motor", condition="good"), both)
    mechanical = route_result(VisionResult(sku="wrench", condition="good"), both)
    assert (electrical["decision"], electrical["category"], electrical["cmd"]) == ("ACCEPT", "electrical", "A")
    assert (mechanical["decision"], mechanical["category"], mechanical["cmd"]) == ("ACCEPT", "mechanical", "B")
    narrowed = route_result(VisionResult(sku="wrench", condition="good"), Settings(accept_categories="electrical"))
    assert narrowed["decision"] == "REJECT"


@pytest.mark.parametrize("result", [
    VisionResult(sku="capacitor", condition="damaged"),
    VisionResult(sku="unknown", condition="na"),
])
def test_damaged_and_unknown_route_to_reject(result):
    routed = route_result(result, Settings())
    assert routed["decision"] == "REJECT" and routed["cmd"] == "R"


def test_empty_belt_is_marked_skipped_and_not_counted_as_catalog_part():
    routed = route_result(VisionResult(sku="empty_belt", condition="na"), Settings())
    assert routed == {
        "sku": "empty_belt", "category": "empty", "condition": "na",
        "cmd": None, "decision": "REJECT", "empty_skipped": True,
    }
