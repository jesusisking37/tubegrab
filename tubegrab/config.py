from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from . import APP_NAME


def config_dir() -> Path:
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA")
        return (Path(base) if base else Path.home() / "AppData" / "Roaming") / APP_NAME
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_NAME
    base = os.environ.get("XDG_CONFIG_HOME")
    return (Path(base) if base else Path.home() / ".config") / APP_NAME


def data_dir() -> Path:
    if sys.platform.startswith("win"):
        base = os.environ.get("LOCALAPPDATA")
        return (Path(base) if base else Path.home() / "AppData" / "Local") / APP_NAME
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_NAME
    base = os.environ.get("XDG_DATA_HOME")
    return (Path(base) if base else Path.home() / ".local" / "share") / APP_NAME


def default_download_dir() -> str:
    downloads = Path.home() / "Downloads"
    return str(downloads if downloads.is_dir() else Path.home())


def config_path() -> Path:
    return config_dir() / "config.json"


@dataclass
class Config:
    mode: str = "video"
    video_quality: str = "best"
    video_format: str = "auto"
    video_bitrate: str = "best"
    audio_format: str = "mp3"
    audio_bitrate: str = "best"
    download_dir: str = field(default_factory=default_download_dir)
    playlist: bool = False
    embed_thumbnail: bool = False
    embed_metadata: bool = True

    @classmethod
    def load(cls, path: Path | None = None) -> "Config":
        target = path or config_path()
        config = cls()
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return config
        if not isinstance(raw, dict):
            return config
        for item in fields(cls):
            if item.name not in raw:
                continue
            value = raw[item.name]
            default = getattr(config, item.name)
            if isinstance(default, bool) and isinstance(value, bool):
                setattr(config, item.name, value)
            elif isinstance(default, str) and isinstance(value, str) and value.strip():
                setattr(config, item.name, value)
        if config.mode not in ("video", "audio"):
            config.mode = "video"
        if config.video_quality not in (
            "best",
            "2160",
            "1440",
            "1080",
            "720",
            "480",
            "360",
        ):
            config.video_quality = "best"
        if config.video_format not in ("auto", "mp4", "mkv", "webm"):
            config.video_format = "auto"
        if config.video_bitrate not in (
            "best",
            "8000",
            "4000",
            "2000",
            "1000",
            "500",
        ):
            config.video_bitrate = "best"
        if config.audio_format not in ("mp3", "m4a", "flac", "wav", "opus"):
            config.audio_format = "mp3"
        if config.audio_bitrate not in ("best", "320", "256", "192", "128", "96"):
            config.audio_bitrate = "best"
        if not Path(config.download_dir).is_dir():
            config.download_dir = default_download_dir()
        return config

    def save(self, path: Path | None = None) -> None:
        target = path or config_path()
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            temp = target.with_suffix(".tmp")
            temp.write_text(json.dumps(asdict(self), indent=2) + "\n", encoding="utf-8")
            os.replace(temp, target)
        except OSError:
            pass
