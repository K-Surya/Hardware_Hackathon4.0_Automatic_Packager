from functools import lru_cache
from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")
    esp32_c5_base_url: str = "http://192.168.1.50"
    esp32_cam_ip: str = "192.168.4.1"
    esp32_cam_url: str | None = None
    ollama_host: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3-vl:4b"
    vision_mode: str = "ollama"
    mock_decision: str = "ALTERNATE"
    accept_categories: str = "electrical,mechanical"
    classify_deadline_ms: int = 2600
    ollama_lock_timeout_ms: int = Field(default=750, ge=1, le=3000)
    classify_buffer_size: int = Field(default=3, ge=1, le=100)
    packing_idle_poll_ms: int = Field(default=300, ge=50, le=5000)
    packing_move_duration_ms: int = Field(default=15000, ge=1, le=15000)
    esp_timeout_ms: int = 1500
    image_max_dim: int = 512
    image_jpeg_quality: int = 80
    save_snapshots: bool = True
    snapshot_dir: Path = Path("data/snapshots")
    database_path: Path = Path("data/conveyor.db")
    warmup_ollama_on_startup: bool = False
    save_last_capture: bool = False
    last_capture_path: Path = Path("data/last_capture.jpg")
    cors_origins: str = "*"

    @property
    def accept_category_set(self) -> set[str]:
        return {x.strip().lower() for x in self.accept_categories.split(",") if x.strip()}
    @property
    def cors_origin_list(self) -> list[str]:
        return [x.strip() for x in self.cors_origins.split(",") if x.strip()]

    @property
    def camera_url(self) -> str:
        if self.esp32_cam_url:
            return self.esp32_cam_url.rstrip("/")
        ip = self.esp32_cam_ip.strip().removeprefix("http://").removeprefix("https://").strip("/")
        return f"http://{ip}/capture"

@lru_cache
def get_settings() -> Settings:
    return Settings()
