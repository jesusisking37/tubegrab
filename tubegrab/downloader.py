from __future__ import annotations

import os
import re
import subprocess
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import deps

PROGRESS_MARKER = "###PROGRESS###"
TITLE_MARKER = "###TITLE###"
FILE_MARKER = "###FILE###"
AUDIO_FORMATS = ("mp3", "m4a", "flac", "wav", "opus")
AUDIO_BITRATES = ("best", "320", "256", "192", "128", "96")
VIDEO_QUALITIES = ("best", "2160", "1440", "1080", "720", "480", "360")
VIDEO_FORMATS = ("auto", "mp4", "mkv", "webm")
VIDEO_BITRATES = ("best", "8000", "4000", "2000", "1000", "500")
URL_PATTERN = re.compile(r"^https?://\S+$", re.IGNORECASE)
PROCESSING_MARKERS = (
    "[extractaudio]",
    "[merger]",
    "[metadata]",
    "[thumbnailsconvertor]",
    "[videoconvertor]",
    "[videoremuxer]",
    "[fixupm3u8]",
    "[fixupm4a]",
    "[embedthumbnail]",
)


@dataclass
class DownloadOptions:
    url: str
    mode: str = "video"
    video_quality: str = "best"
    video_format: str = "auto"
    video_bitrate: str = "best"
    audio_format: str = "mp3"
    audio_bitrate: str = "best"
    output_dir: str = "."
    playlist: bool = False
    embed_thumbnail: bool = False
    embed_metadata: bool = True


@dataclass
class Progress:
    status: str = "starting"
    percent: float | None = None
    speed: str = ""
    eta: str = ""
    downloaded: str = ""
    total: str = ""
    title: str = ""
    filepath: str = ""
    message: str = ""
    line: str = ""


@dataclass
class DownloadResult:
    ok: bool
    filepaths: list[str] = field(default_factory=list)
    title: str = ""
    error: str = ""
    log: list[str] = field(default_factory=list)


def looks_like_url(text: str) -> bool:
    return bool(URL_PATTERN.match(text.strip()))


def human_bytes(value: float | int | None) -> str:
    if value is None:
        return ""
    size = float(value)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if size < 1024 or unit == "TiB":
            if unit == "B":
                return f"{int(size)} B"
            return f"{size:.1f} {unit}"
        size /= 1024
    return ""


def _height_limit(quality: str) -> str:
    value = str(quality or "best").strip().lower()
    return value if value.isdigit() else ""


def _video_format(quality: str, container: str = "auto") -> str:
    height = _height_limit(quality)
    cap = f"[height<={height}]" if height else ""
    chosen = str(container or "auto").strip().lower()
    if chosen not in VIDEO_FORMATS:
        chosen = "auto"
    if chosen == "mp4":
        return (
            f"bv*[ext=mp4]{cap}+ba[ext=m4a]/b[ext=mp4]{cap}"
            f"/bv*{cap}+ba/b{cap}"
        )
    if chosen == "webm":
        return (
            f"bv*[ext=webm]{cap}+ba[ext=webm]/b[ext=webm]{cap}"
            f"/bv*{cap}+ba/b{cap}"
        )
    return f"bv*{cap}+ba/b{cap}"


def _merge_container(container: str) -> str:
    chosen = str(container or "auto").strip().lower()
    if chosen == "mkv":
        return "mkv"
    if chosen == "webm":
        return "webm"
    return "mp4"


def _format_sort(quality: str, bitrate: str) -> str:
    value = str(bitrate or "best").strip().lower()
    if not value.isdigit():
        return ""
    height = _height_limit(quality)
    resolution_field = f"res:{height}" if height else "res"
    return f"{resolution_field},br:{int(value)}"


def _audio_format(value: str) -> str:
    chosen = str(value or "mp3").strip().lower()
    return chosen if chosen in AUDIO_FORMATS else "mp3"


def _audio_quality(value: str) -> str:
    chosen = str(value or "best").strip().lower()
    if chosen.isdigit():
        return f"{chosen}K"
    return "0"


def build_command(
    options: DownloadOptions,
    ytdlp: list[str] | None = None,
    ffmpeg_path: str | None = None,
) -> list[str]:
    command = list(ytdlp or deps.ytdlp_command())
    command += [
        "--ignore-config",
        "--newline",
        "--no-colors",
        "--no-simulate",
        "--retries",
        "10",
        "--fragment-retries",
        "10",
        "--print",
        f"before_dl:{TITLE_MARKER}%(title)s",
        "--print",
        f"after_move:{FILE_MARKER}%(filepath)s",
        "--progress-template",
        (
            f"download:{PROGRESS_MARKER}%(progress._percent_str)s"
            "|%(progress._speed_str)s|%(progress._eta_str)s"
            "|%(progress.downloaded_bytes)s|%(progress.total_bytes_estimate)s"
        ),
        "-o",
        str(Path(options.output_dir).expanduser() / "%(title)s.%(ext)s"),
    ]
    if options.mode == "audio":
        audio_format = _audio_format(options.audio_format)
        command += ["-x", "--audio-format", audio_format]
        if audio_format not in ("flac", "wav"):
            command += ["--audio-quality", _audio_quality(options.audio_bitrate)]
    else:
        command += [
            "-f",
            _video_format(options.video_quality, options.video_format),
            "--merge-output-format",
            _merge_container(options.video_format),
        ]
        sort = _format_sort(options.video_quality, options.video_bitrate)
        if sort:
            command += ["-S", sort]
    command.append("--yes-playlist" if options.playlist else "--no-playlist")
    if options.embed_thumbnail:
        command.append("--embed-thumbnail")
    if options.embed_metadata:
        command.append("--embed-metadata")
    if ffmpeg_path:
        command += ["--ffmpeg-location", ffmpeg_path]
    if os.name == "nt":
        command.append("--windows-filenames")
    command.append(options.url)
    return command


def _parse_percent(value: str) -> float | None:
    cleaned = value.strip().replace("%", "").replace(",", "")
    if cleaned in ("", "NA", "N/A", "Unknown", "None"):
        return None
    try:
        return max(0.0, min(100.0, float(cleaned)))
    except ValueError:
        return None


def _parse_number(value: str) -> float | None:
    cleaned = value.strip()
    if cleaned in ("", "NA", "N/A", "Unknown", "None"):
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _clean(value: str) -> str:
    cleaned = value.strip()
    if cleaned in ("", "NA", "N/A", "Unknown", "None"):
        return ""
    return cleaned


def parse_line(line: str) -> Progress | None:
    text = line.rstrip("\r\n")
    if PROGRESS_MARKER in text:
        payload = text.split(PROGRESS_MARKER, 1)[1]
        parts = payload.split("|")
        while len(parts) < 5:
            parts.append("")
        downloaded = _parse_number(parts[3])
        total = _parse_number(parts[4])
        return Progress(
            status="downloading",
            percent=_parse_percent(parts[0]),
            speed=_clean(parts[1]),
            eta=_clean(parts[2]),
            downloaded=human_bytes(downloaded) if downloaded is not None else "",
            total=human_bytes(total) if total is not None else "",
            line=text,
        )
    if TITLE_MARKER in text:
        title = text.split(TITLE_MARKER, 1)[1].strip()
        return Progress(status="starting", title=title, line=text) if title else None
    if FILE_MARKER in text:
        path = text.split(FILE_MARKER, 1)[1].strip()
        return Progress(status="file", filepath=path, line=text) if path else None
    lowered = text.lower()
    if any(marker in lowered for marker in PROCESSING_MARKERS):
        return Progress(status="processing", message=text.strip(), line=text)
    return None


def friendly_error(lines: list[str]) -> str:
    text = "\n".join(lines).lower()
    rules = (
        (
            ("sign in to confirm", "not a bot", "confirm you're not a bot"),
            "YouTube asked us to confirm you're not a bot. Wait a minute and try again. "
            "Updating yt-dlp can help too.",
        ),
        (
            ("unsupported url",),
            "That link doesn't look like something TubeGrab can download. "
            "Double-check it and try again.",
        ),
        (
            (
                "video unavailable",
                "video is unavailable",
                "has been removed",
                "no longer available",
            ),
            "That video isn't available anymore. It may have been removed or made private.",
        ),
        (
            ("requested format is not available", "format is not available"),
            "That quality isn't available for this video. "
            "Try Best available or a lower quality.",
        ),
        (("private video",), "That video is private, so it can't be downloaded."),
        (
            ("age-restricted", "confirm your age", "age restricted"),
            "That video is age-restricted. Try a different link.",
        ),
        (
            ("members-only", "join this channel"),
            "That video is for channel members only.",
        ),
        (
            ("not available in your country", "geo restricted", "geo-restricted"),
            "That video isn't available in your region.",
        ),
        (
            ("ffmpeg",),
            "TubeGrab needs ffmpeg for this format but couldn't find it. "
            "On Windows, restart TubeGrab so it can fetch ffmpeg for you.",
        ),
        (("no space left",), "Your disk is full. Free up some space and try again."),
        (
            ("permission denied",),
            "TubeGrab can't write to that folder. Try choosing a different one.",
        ),
        (
            (
                "unable to download webpage",
                "timed out",
                "getaddrinfo",
                "connection",
                "network",
                "ssl",
            ),
            "I couldn't reach YouTube. Check your internet connection and try again.",
        ),
    )
    for needles, message in rules:
        if any(needle in text for needle in needles):
            return message
    for line in reversed(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith("[debug]"):
            continue
        if stripped.startswith("ERROR:"):
            stripped = stripped[6:].strip()
        return f"Something went wrong: {stripped}"
    return "Something went wrong while downloading. Please try again."


def _watch_cancel(process: subprocess.Popen[str], cancel_event: threading.Event) -> None:
    while process.poll() is None:
        if cancel_event.wait(0.25):
            try:
                process.terminate()
            except OSError:
                pass
            return


def download(
    options: DownloadOptions,
    on_progress: Callable[[Progress], None] | None = None,
    on_log: Callable[[str], None] | None = None,
    on_process: Callable[[subprocess.Popen[str]], None] | None = None,
    ffmpeg_path: str | None = None,
    cancel_event: threading.Event | None = None,
) -> DownloadResult:
    command = build_command(options, ffmpeg_path=ffmpeg_path)
    log: list[str] = []
    filepaths: list[str] = []
    title = ""
    if on_progress:
        on_progress(Progress(status="starting", message="Reading the link..."))
    try:
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            creationflags=deps._no_window_flags(),
        )
    except OSError as exc:
        return DownloadResult(
            ok=False,
            error=f"I couldn't start yt-dlp: {exc}",
            log=log,
        )
    if on_process:
        on_process(process)
    if cancel_event is not None:
        threading.Thread(
            target=_watch_cancel,
            args=(process, cancel_event),
            daemon=True,
        ).start()
    assert process.stdout is not None
    try:
        for raw_line in process.stdout:
            line = raw_line.rstrip("\r\n")
            if not line.strip():
                continue
            log.append(line)
            if len(log) > 400:
                del log[:200]
            update = parse_line(line)
            if update is None:
                if on_log:
                    on_log(line)
                continue
            if update.title:
                title = update.title
            if update.filepath:
                filepaths.append(update.filepath)
                continue
            if on_progress:
                if title and not update.title:
                    update.title = title
                on_progress(update)
        returncode = process.wait()
    except Exception:
        try:
            process.terminate()
        except OSError:
            pass
        return DownloadResult(
            ok=False,
            filepaths=filepaths,
            title=title,
            error="Something went wrong while downloading. Please try again.",
            log=log,
        )
    if cancel_event is not None and cancel_event.is_set():
        return DownloadResult(
            ok=False,
            filepaths=filepaths,
            title=title,
            error="Cancelled.",
            log=log,
        )
    unique: list[str] = []
    for path in filepaths:
        if path not in unique:
            unique.append(path)
    if returncode != 0 or not unique:
        if returncode == 0 and not unique:
            error = (
                "The download finished but no file was saved. "
                "If this was a playlist, it may have been empty."
            )
        else:
            error = friendly_error(log)
        return DownloadResult(
            ok=False,
            filepaths=unique,
            title=title,
            error=error,
            log=log,
        )
    return DownloadResult(ok=True, filepaths=unique, title=title, log=log)
