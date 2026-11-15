from __future__ import annotations

import os
import shutil
import ssl
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable

from . import __version__
from .config import data_dir

ProgressCallback = Callable[[int, int], None]
StatusCallback = Callable[[str], None]

YTDLP_RELEASE_URL = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe"
FFMPEG_WINDOWS_URL = (
    "https://github.com/BtbN/FFmpeg-Builds/releases/latest/download/"
    "ffmpeg-master-latest-win64-gpl.zip"
)
UPDATE_CHECK_INTERVAL = 3 * 24 * 60 * 60

_command_cache: list[str] | None = None


class DependencyError(RuntimeError):
    pass


def is_windows() -> bool:
    return sys.platform.startswith("win")


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def bin_dir() -> Path:
    return data_dir() / "bin"


def ytdlp_exe_path() -> Path:
    return bin_dir() / ("yt-dlp.exe" if is_windows() else "yt-dlp")


def _no_window_flags() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0) if is_windows() else 0


def _user_agent() -> str:
    return f"{__version__} (TubeGrab)"


def _ssl_contexts() -> list[ssl.SSLContext]:
    contexts: list[ssl.SSLContext] = []
    try:
        import truststore

        contexts.append(truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT))
    except Exception:
        pass
    try:
        import certifi

        contexts.append(ssl.create_default_context(cafile=certifi.where()))
    except Exception:
        pass
    contexts.append(ssl.create_default_context())
    return contexts


def _open_url(url, timeout: int, method: str | None = None):
    last_error: Exception | None = None
    for context in _ssl_contexts():
        request = urllib.request.Request(
            url,
            method=method,
            headers={"User-Agent": _user_agent()},
        )
        try:
            return urllib.request.urlopen(request, timeout=timeout, context=context)
        except (ssl.SSLError, urllib.error.URLError) as exc:
            last_error = exc
            detail = str(exc).lower()
            if "certificate" not in detail and "ssl" not in detail:
                raise
    if last_error is not None:
        raise last_error
    raise RuntimeError("Couldn't open a connection.")


def _run_version(path: Path) -> str | None:
    try:
        result = subprocess.run(
            [str(path), "--version"],
            capture_output=True,
            text=True,
            timeout=30,
            creationflags=_no_window_flags(),
        )
    except (OSError, subprocess.SubprocessError):
        return None
    version = result.stdout.strip()
    return version if result.returncode == 0 and version else None


def _module_available(name: str) -> bool:
    import importlib.util

    return importlib.util.find_spec(name) is not None


def download_file(
    url: str,
    destination: Path,
    on_progress: ProgressCallback | None = None,
    timeout: int = 60,
) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_suffix(destination.suffix + ".part")
    reported = 0
    try:
        with _open_url(url, timeout) as response:
            total = int(response.headers.get("Content-Length") or 0)
            done = 0
            with partial.open("wb") as handle:
                while True:
                    chunk = response.read(262144)
                    if not chunk:
                        break
                    handle.write(chunk)
                    done += len(chunk)
                    if on_progress and (done - reported >= 1048576 or done == total):
                        reported = done
                        on_progress(done, total)
        os.replace(partial, destination)
    except Exception:
        partial.unlink(missing_ok=True)
        raise
    if on_progress:
        on_progress(destination.stat().st_size, destination.stat().st_size)
    return destination


def latest_ytdlp_version(timeout: int = 10) -> str | None:
    with _open_url(
        "https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest",
        timeout,
    ) as response:
        data = json.load(response)
    tag = str(data.get("tag_name") or "").strip()
    return tag or None


def _update_check_file() -> Path:
    return bin_dir() / ".ytdlp-update-check"


def _update_due() -> bool:
    marker = _update_check_file()
    try:
        return time.time() - marker.stat().st_mtime > UPDATE_CHECK_INTERVAL
    except OSError:
        return True


def _mark_update_checked() -> None:
    try:
        marker = _update_check_file()
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.touch()
    except OSError:
        pass


def ensure_ytdlp(
    force: bool = False,
    on_progress: ProgressCallback | None = None,
    on_status: StatusCallback | None = None,
) -> Path:
    if not is_windows():
        raise DependencyError(
            "Automatic yt-dlp downloads only happen on Windows. "
            "On Linux, install it with pipx or use the bundled Python package."
        )
    exe = ytdlp_exe_path()
    current = _run_version(exe) if exe.exists() else None
    if current and not force:
        return exe
    if on_status:
        on_status("Updating yt-dlp..." if current else "Downloading yt-dlp...")
    download_file(YTDLP_RELEASE_URL, exe, on_progress=on_progress)
    version = _run_version(exe)
    if not version:
        exe.unlink(missing_ok=True)
        raise DependencyError(
            "yt-dlp downloaded, but it wouldn't run. Check your internet connection "
            "and press Retry."
        )
    _mark_update_checked()
    if on_status:
        on_status(f"yt-dlp {version} is ready.")
    return exe


def _bundled_ffmpeg() -> str | None:
    try:
        import imageio_ffmpeg

        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and Path(exe).exists():
            return exe
    except Exception:
        pass
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        root = Path(meipass)
        for name in ("ffmpeg.exe", "ffmpeg"):
            for candidate in root.rglob(name):
                if candidate.is_file():
                    return str(candidate)
    return None


def find_ffmpeg() -> str | None:
    system = shutil.which("ffmpeg")
    if system:
        return system
    for candidate in (
        bin_dir() / "ffmpeg.exe",
        bin_dir() / "ffmpeg",
        bin_dir() / "ffmpeg" / "ffmpeg.exe",
        bin_dir() / "ffmpeg" / "ffmpeg",
    ):
        if candidate.is_file():
            return str(candidate)
    return _bundled_ffmpeg()


def ensure_ffmpeg_windows(
    on_progress: ProgressCallback | None = None,
    on_status: StatusCallback | None = None,
) -> str:
    existing = find_ffmpeg()
    if existing:
        return existing
    if not is_windows():
        raise DependencyError(
            "ffmpeg wasn't found. Install it with your package manager, "
            "for example: sudo pacman -S ffmpeg"
        )
    target = bin_dir() / "ffmpeg"
    target.mkdir(parents=True, exist_ok=True)
    if on_status:
        on_status("Downloading ffmpeg (one-time, about 100 MB)...")
    archive = bin_dir() / "ffmpeg-download.zip"
    download_file(FFMPEG_WINDOWS_URL, archive, on_progress=on_progress, timeout=120)
    if on_status:
        on_status("Unpacking ffmpeg...")
    found = False
    try:
        with zipfile.ZipFile(archive) as bundle:
            for member in bundle.namelist():
                name = Path(member).name.lower()
                if name not in ("ffmpeg.exe", "ffprobe.exe"):
                    continue
                destination = target / name
                with bundle.open(member) as source, destination.open("wb") as handle:
                    shutil.copyfileobj(source, handle)
                found = True
    finally:
        archive.unlink(missing_ok=True)
    exe = target / "ffmpeg.exe"
    if not found or not exe.is_file():
        raise DependencyError("ffmpeg downloaded, but the archive didn't contain it.")
    if on_status:
        on_status("ffmpeg is ready.")
    return str(exe)


def _resolve_command() -> list[str]:
    system = shutil.which("yt-dlp")
    if is_windows():
        exe = ytdlp_exe_path()
        if exe.exists() and _run_version(exe):
            return [str(exe)]
        if system:
            return [system]
    else:
        if system:
            return [system]
    if _module_available("yt_dlp"):
        if is_frozen():
            return [sys.executable, "--run-yt-dlp"]
        return [sys.executable, "-m", "tubegrab.ytdlp_entry"]
    if is_windows():
        exe = ytdlp_exe_path()
        if exe.exists():
            return [str(exe)]
    raise DependencyError(
        "yt-dlp isn't ready yet. On Windows, TubeGrab downloads it automatically. "
        "On Linux, install it with: pipx install yt-dlp"
    )


def ytdlp_command(refresh: bool = False) -> list[str]:
    global _command_cache
    if _command_cache is not None and not refresh:
        return list(_command_cache)
    _command_cache = _resolve_command()
    return list(_command_cache)


def prepare(
    on_progress: ProgressCallback | None = None,
    on_status: StatusCallback | None = None,
    check_updates: bool = False,
) -> tuple[list[str], str | None]:
    if is_windows():
        exe = ytdlp_exe_path()
        current = _run_version(exe) if exe.exists() else None
        if not current:
            try:
                ensure_ytdlp(on_progress=on_progress, on_status=on_status)
            except DependencyError:
                pass
        elif check_updates and _update_due():
            if on_status:
                on_status("Checking for a newer yt-dlp...")
            try:
                latest = latest_ytdlp_version()
                if latest and latest != current:
                    ensure_ytdlp(
                        force=True,
                        on_progress=on_progress,
                        on_status=on_status,
                    )
                else:
                    _mark_update_checked()
            except Exception:
                pass
    return ytdlp_command(refresh=True), find_ffmpeg()


def update_ytdlp(
    on_progress: ProgressCallback | None = None,
    on_status: StatusCallback | None = None,
) -> list[str]:
    if is_windows():
        ensure_ytdlp(force=True, on_progress=on_progress, on_status=on_status)
        return ytdlp_command(refresh=True)
    command = ytdlp_command()
    if command and Path(command[0]).name.lower().startswith("yt-dlp"):
        if on_status:
            on_status("Asking yt-dlp to update itself...")
        result = subprocess.run(
            [*command, "-U"],
            capture_output=True,
            text=True,
            creationflags=_no_window_flags(),
        )
        output = (result.stdout + result.stderr).strip()
        if on_status and output:
            on_status(output.splitlines()[-1])
        if result.returncode != 0:
            raise DependencyError(
                "yt-dlp couldn't update itself. Try: pipx upgrade tubegrab"
            )
        return ytdlp_command(refresh=True)
    if len(command) > 2 and command[1] == "-m" and not is_frozen():
        if on_status:
            on_status("Upgrading the bundled yt-dlp package...")
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "install",
                "--upgrade",
                "yt-dlp[default]",
            ],
            capture_output=True,
            text=True,
            creationflags=_no_window_flags(),
        )
        if result.returncode != 0:
            raise DependencyError(
                "Automatic update failed. Try: pipx install --upgrade tubegrab"
            )
        return ytdlp_command(refresh=True)
    raise DependencyError(
        "Update yt-dlp with your package manager, or run: pipx install --upgrade tubegrab"
    )
