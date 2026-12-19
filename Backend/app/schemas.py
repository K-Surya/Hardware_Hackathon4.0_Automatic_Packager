from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.vision_config import SKU_OPTIONS

class ClassifyRequest(BaseModel):
    model_config = ConfigDict(extra="allow")
    event: str
    sensor: str
    image_base64: str | None = None

class ClassifyResponse(BaseModel):
    decision: Literal["ACCEPT", "REJECT"]

class ConveyorRequest(BaseModel):
    duration_ms: int = Field(ge=1, le=15000)

class AutoStartRequest(BaseModel):
    step_duration_ms: int = Field(default=3000, ge=1, le=15000)
    poll_interval_ms: int = Field(default=400, ge=50, le=60000)
    pause_on_bin_full: bool = True
    max_consecutive_errors: int = Field(default=3, ge=1, le=100)

class VisionResult(BaseModel):
    sku: str
    condition: Literal["good", "damaged", "na"]

    @field_validator("sku")
    @classmethod
    def sku_must_be_in_catalog(cls, value: str) -> str:
        if value not in SKU_OPTIONS:
            raise ValueError("sku_outside_catalog")
        return value

class Classification(VisionResult):
    decision: Literal["ACCEPT", "REJECT"]
    latency_ms: float | None = None
    capture_ms: float | None = None
    inference_ms: float | None = None
    snapshot_file: str | None = None

JsonObject = dict[str, Any]
