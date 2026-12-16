"""Validated process configuration; secrets must be supplied explicitly."""
import os
from dataclasses import dataclass, field
from pathlib import Path
from dotenv import load_dotenv
from cryptography.fernet import Fernet

load_dotenv()


def number(name: str, default: str, kind=int):
    """Read a numeric setting and name the variable when it is not a number."""
    raw = os.getenv(name, default)
    try:
        return kind(raw)
    except ValueError:
        raise RuntimeError(f"{name} must be a {kind.__name__}, got {raw!r}") from None


def csv_list(name: str, default: str) -> list[str]:
    """Comma-separated setting; spaces around items and empty items are ignored."""
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


def flag(name: str, default: bool = False) -> bool:
    """true/1/yes/on (any case) mean True; everything else means False."""
    return os.getenv(name, str(default)).strip().lower() in {"true", "1", "yes", "on"}


@dataclass(frozen=True)
class Config:
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./attendeye.db")
    jwt_secret: str = os.getenv("JWT_SECRET", "")
    fernet_key: str = os.getenv("FERNET_KEY", "")
    jwt_minutes: int = number("JWT_MINUTES", "60")
    cors_origins: list[str] = field(default_factory=lambda: csv_list(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"))
    allowed_hosts: list[str] = field(default_factory=lambda: csv_list(
        "ALLOWED_HOSTS", "localhost,127.0.0.1,testserver"))
    face_model: str = os.getenv("FACE_MODEL", "buffalo_l")
    model_root: str = os.getenv("MODEL_ROOT", "./models/insightface")
    det_size: int = number("DET_SIZE", "640")
    min_face_size: int = number("MIN_FACE_SIZE", "60")
    min_blur: float = number("MIN_BLUR", "45", float)
    min_brightness: float = number("MIN_BRIGHTNESS", "35", float)
    max_pose: float = number("MAX_POSE", "48", float)
    tiled: bool = flag("TILED_DETECTION", True)
    tile_size: int = number("TILE_SIZE", "1000")
    tile_overlap: float = number("TILE_OVERLAP", "0.25", float)
    upscale: bool = flag("UPSCALE_SMALL_FACES", True)
    max_pixels: int = number("MAX_IMAGE_PIXELS", "16000000")
    max_upload: int = number("MAX_UPLOAD_MB", "8") * 1024 * 1024
    max_request: int = number("MAX_REQUEST_MB", "66") * 1024 * 1024
    minifas_path: str = os.getenv("MINIFAS_PATH", "./models/minifasnet.onnx")
    minifas_threshold: float = number("MINIFAS_THRESHOLD", ".8", float)
    minifas_scale: float = number("MINIFAS_SCALE", "2.7", float)
    passive_min_size: int = number("PASSIVE_MIN_SIZE", "80")
    baseline_auto: bool = flag("BASELINE_AUTO_ACCEPT", False)
    private_dir: Path = Path(os.getenv("PRIVATE_DIR", "./private"))
    debug: bool = flag("DEBUG_RECOGNITION", False)

    def validate(self) -> None:
        if len(self.jwt_secret) < 32 or self.jwt_secret == self.fernet_key:
            raise RuntimeError("Set distinct JWT_SECRET (32+ characters) and FERNET_KEY in .env")
        try:
            Fernet(self.fernet_key.encode())
        except (ValueError, TypeError) as exc:
            raise RuntimeError("FERNET_KEY must be a valid Fernet key; run scripts/init_env.py") from exc
        if "*" in self.allowed_hosts:
            raise RuntimeError("ALLOWED_HOSTS must not use a wildcard")
        if "*" in self.cors_origins:
            raise RuntimeError("CORS must use explicit trusted origins")
        if not 0 <= self.tile_overlap < .75 or self.tile_size < 128 or self.det_size < 128:
            raise RuntimeError("Invalid detector tile settings")
        if not 1 <= self.jwt_minutes <= 1440:
            raise RuntimeError("JWT_MINUTES must be 1..1440")
        for name, value in (("MINIFAS_THRESHOLD", self.minifas_threshold),):
            if not 0 < value < 1:
                raise RuntimeError(f"{name} must be between 0 and 1")
        if self.min_face_size < 1 or self.passive_min_size < 1:
            raise RuntimeError("MIN_FACE_SIZE and PASSIVE_MIN_SIZE must be positive")
        if self.max_upload > self.max_request:
            raise RuntimeError("MAX_UPLOAD_MB must not be larger than MAX_REQUEST_MB")


settings = Config()
