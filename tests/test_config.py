from __future__ import annotations

import json

from tubegrab.config import Config


def test_config_round_trip(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    folder = tmp_path / "saves"
    folder.mkdir()
    config = Config(
        mode="audio",
        video_quality="720",
        video_format="mkv",
        video_bitrate="2000",
        audio_format="flac",
        audio_bitrate="256",
        download_dir=str(folder),
        playlist=True,
        embed_thumbnail=True,
        embed_metadata=False,
    )
    config.save()
    loaded = Config.load()
    assert loaded.mode == "audio"
    assert loaded.video_quality == "720"
    assert loaded.video_format == "mkv"
    assert loaded.video_bitrate == "2000"
    assert loaded.audio_format == "flac"
    assert loaded.audio_bitrate == "256"
    assert loaded.download_dir == str(folder)
    assert loaded.playlist is True
    assert loaded.embed_thumbnail is True
    assert loaded.embed_metadata is False


def test_config_sanitizes_quality_options(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    path = tmp_path / "TubeGrab" / "config.json"
    path.parent.mkdir(parents=True)
    path.write_text(
        json.dumps(
            {
                "video_quality": "9000",
                "video_format": "avi",
                "video_bitrate": "999999",
                "audio_bitrate": "111",
            }
        ),
        encoding="utf-8",
    )
    loaded = Config.load()
    assert loaded.video_quality == "best"
    assert loaded.video_format == "auto"
    assert loaded.video_bitrate == "best"
    assert loaded.audio_bitrate == "best"


def test_config_ignores_bad_json(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    path = tmp_path / "TubeGrab" / "config.json"
    path.parent.mkdir(parents=True)
    path.write_text("{not json", encoding="utf-8")
    loaded = Config.load()
    assert loaded.mode == "video"
    assert loaded.audio_format == "mp3"


def test_config_ignores_unknown_and_mistyped_values(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    path = tmp_path / "TubeGrab" / "config.json"
    path.parent.mkdir(parents=True)
    path.write_text(
        json.dumps(
            {
                "mode": "something-else",
                "playlist": "yes please",
                "audio_format": "opus",
                "unknown_key": 12,
            }
        ),
        encoding="utf-8",
    )
    loaded = Config.load()
    assert loaded.mode == "video"
    assert loaded.playlist is False
    assert loaded.audio_format == "opus"


def test_missing_download_folder_is_replaced(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    path = tmp_path / "TubeGrab" / "config.json"
    path.parent.mkdir(parents=True)
    path.write_text(
        json.dumps({"download_dir": str(tmp_path / "does-not-exist")}),
        encoding="utf-8",
    )
    loaded = Config.load()
    assert loaded.download_dir != str(tmp_path / "does-not-exist")


def test_explicit_config_path(tmp_path):
    target = tmp_path / "custom.json"
    config = Config(audio_format="wav")
    config.save(target)
    assert target.is_file()
    loaded = Config.load(target)
    assert loaded.audio_format == "wav"
