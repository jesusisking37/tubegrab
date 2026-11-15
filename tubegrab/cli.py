from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import APP_NAME, APP_TAGLINE, __version__, deps, downloader
from .config import Config

RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
RED = "\033[31m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
CYAN = "\033[36m"
ACCENT = "\033[38;5;209m"


def _supports_color() -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    if not sys.stdout.isatty():
        return False
    if sys.platform.startswith("win"):
        return bool(
            os.environ.get("WT_SESSION")
            or os.environ.get("TERM_PROGRAM")
            or os.environ.get("ANSICON")
        )
    return os.environ.get("TERM", "") != "dumb"


class Console:
    def __init__(self, color: bool | None = None) -> None:
        self.color = _supports_color() if color is None else color

    def paint(self, text: str, *codes: str) -> str:
        if not self.color or not codes:
            return text
        return "".join(codes) + text + RESET

    def say(self, text: str = "", *codes: str) -> None:
        print(self.paint(text, *codes))

    def error(self, text: str) -> None:
        print(self.paint(f"  {text}", RED), file=sys.stderr)

    def clear_line(self) -> None:
        if sys.stdout.isatty():
            print("\r\033[K", end="", flush=True)


class ProgressPrinter:
    def __init__(self, console: Console) -> None:
        self.console = console
        self.last_percent = -1.0
        self.last_plain = -10.0
        self.line_open = False

    def __call__(self, progress: downloader.Progress) -> None:
        if progress.status == "starting" and progress.title:
            self.finish()
            self.console.say(f"  Downloading: {progress.title}", BOLD)
            return
        if progress.status == "processing":
            self.finish()
            self.console.say(f"  {progress.message.strip()}", DIM)
            return
        if progress.status != "downloading" or progress.percent is None:
            return
        percent = max(0.0, min(100.0, progress.percent))
        if not sys.stdout.isatty():
            if percent - self.last_plain >= 10 and percent < 100:
                print(f"  {percent:3.0f}% complete")
                self.last_plain = percent
            return
        if int(percent) == int(self.last_percent) and self.line_open:
            return
        parts = [f"{percent:5.1f}%"]
        if progress.speed:
            parts.append(progress.speed)
        if progress.eta:
            parts.append(f"ETA {progress.eta}")
        if progress.downloaded and progress.total:
            parts.append(f"{progress.downloaded}/{progress.total}")
        width = 24
        filled = int(percent / 100 * width)
        bar = "█" * filled + "░" * (width - filled)
        text = f"  {bar}  " + "  ".join(parts)
        print("\r\033[K" + self.console.paint(text, ACCENT), end="", flush=True)
        self.line_open = True
        self.last_percent = percent

    def finish(self) -> None:
        if self.line_open:
            print("\r\033[K", end="", flush=True)
            self.line_open = False
        self.last_percent = -1.0


def _banner(console: Console) -> None:
    console.say()
    console.say(f"  {APP_NAME}", BOLD, ACCENT)
    console.say(f"  {APP_TAGLINE}", DIM)
    console.say(f"  v{__version__}", DIM)
    console.say()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tubegrab",
        description=f"{APP_NAME} - a friendly YouTube downloader for your terminal.",
        epilog=(
            "Examples:\n"
            "  tubegrab https://youtu.be/VIDEO\n"
            "  tubegrab -q 1080 --video-format mkv --video-bitrate 4000 https://youtu.be/VIDEO\n"
            "  tubegrab -a -f m4a --audio-bitrate 256 https://youtu.be/VIDEO\n"
            "  tubegrab -o ~/Music --playlist https://youtube.com/playlist?list=LIST"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("urls", nargs="*", help="One or more video or playlist links")
    parser.add_argument("-o", "--output", help="Folder to save downloads in")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("-a", "--audio", action="store_true", help="Download audio only")
    mode.add_argument("-v", "--video", action="store_true", help="Download video")
    parser.add_argument(
        "-q",
        "-r",
        "--quality",
        "--resolution",
        dest="quality",
        choices=list(downloader.VIDEO_QUALITIES),
        help="Video resolution (also known as quality)",
    )
    parser.add_argument(
        "--video-format",
        "--container",
        dest="video_format",
        choices=list(downloader.VIDEO_FORMATS),
        help="Video container format",
    )
    parser.add_argument(
        "--video-bitrate",
        choices=list(downloader.VIDEO_BITRATES),
        help="Preferred video bitrate in kbps",
    )
    parser.add_argument(
        "-f",
        "--format",
        dest="audio_format",
        choices=list(downloader.AUDIO_FORMATS),
        help="Audio format when using --audio",
    )
    parser.add_argument(
        "--audio-bitrate",
        choices=list(downloader.AUDIO_BITRATES),
        help="Audio bitrate in kbps when using --audio",
    )
    parser.add_argument(
        "--playlist",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Download complete playlists",
    )
    parser.add_argument(
        "--thumbnail",
        dest="embed_thumbnail",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Embed the video thumbnail",
    )
    parser.add_argument(
        "--metadata",
        dest="embed_metadata",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Embed title and artist metadata",
    )
    parser.add_argument("--update", action="store_true", help="Update yt-dlp and exit")
    parser.add_argument(
        "--version",
        action="version",
        version=f"{APP_NAME} {__version__}",
    )
    return parser


def _read_urls() -> list[str]:
    if not sys.stdin.isatty():
        return [line.strip() for line in sys.stdin if line.strip()]
    try:
        entered = input("  Paste a link (or several, separated by spaces): ").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return []
    return entered.split()


def _make_options(url: str, args: argparse.Namespace, config: Config) -> downloader.DownloadOptions:
    if args.audio:
        mode = "audio"
    elif args.video:
        mode = "video"
    else:
        mode = config.mode
    return downloader.DownloadOptions(
        url=url,
        mode=mode,
        video_quality=args.quality or config.video_quality,
        video_format=args.video_format or config.video_format,
        video_bitrate=args.video_bitrate or config.video_bitrate,
        audio_format=args.audio_format or config.audio_format,
        audio_bitrate=args.audio_bitrate or config.audio_bitrate,
        output_dir=str(Path(args.output or config.download_dir).expanduser()),
        playlist=config.playlist if args.playlist is None else args.playlist,
        embed_thumbnail=(
            config.embed_thumbnail if args.embed_thumbnail is None else args.embed_thumbnail
        ),
        embed_metadata=(
            config.embed_metadata if args.embed_metadata is None else args.embed_metadata
        ),
    )


def _summary(console: Console, files: list[str], failures: int, folder: Path) -> None:
    if files:
        plural = "s" if len(files) != 1 else ""
        console.say(
            f"  All done! {len(files)} file{plural} saved to {folder}",
            GREEN,
            BOLD,
        )
        for path in files:
            console.say(f"    - {Path(path).name}", DIM)
    if failures:
        console.error(
            f"{failures} download(s) didn't work. Try again - it happens to everyone."
        )
    if not files and not failures:
        console.say("  Nothing downloaded this time.", DIM)


def _run_update(console: Console) -> int:
    console.say("  Checking for the latest yt-dlp...", DIM)
    last = [-1]

    def on_progress(done: int, total: int) -> None:
        if not total:
            return
        percent = int(done * 100 / total)
        if percent != last[0]:
            last[0] = percent
            print(f"\r  Downloading yt-dlp... {percent:3d}%", end="", flush=True)

    try:
        deps.update_ytdlp(
            on_progress=on_progress,
            on_status=lambda message: console.say(f"  {message}", DIM),
        )
    except deps.DependencyError as exc:
        print()
        console.error(str(exc))
        return 1
    print()
    console.say("  yt-dlp is up to date. You're good to go!", GREEN)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    console = Console()
    _banner(console)

    if args.update:
        return _run_update(console)

    urls = list(args.urls)
    if not urls:
        urls = _read_urls()
    if not urls:
        console.say("  Nothing to download. Come back any time!", DIM)
        return 0

    valid: list[str] = []
    for url in urls:
        if downloader.looks_like_url(url):
            valid.append(url)
        else:
            console.error(f"Skipping '{url}' - that doesn't look like a link.")
    if not valid:
        console.error("No usable links. Try something like https://youtube.com/watch?v=...")
        return 2

    config = Config.load()
    try:
        deps.ytdlp_command()
    except deps.DependencyError as exc:
        console.error(str(exc))
        return 1

    ffmpeg = deps.find_ffmpeg()
    if not ffmpeg:
        console.say(
            "  Heads up: ffmpeg wasn't found, so merging and audio conversion may not work.",
            YELLOW,
        )
        console.say(
            "  On Linux, install it with your package manager "
            "(for example: sudo pacman -S ffmpeg).",
            YELLOW,
        )
        console.say()

    output_dir = Path(args.output or config.download_dir).expanduser()
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        console.error(f"I couldn't use the folder {output_dir}: {exc}")
        return 1

    successes: list[str] = []
    failures = 0
    for index, url in enumerate(valid, 1):
        if len(valid) > 1:
            console.say(f"  [{index}/{len(valid)}] {url}", CYAN)
        printer = ProgressPrinter(console)
        try:
            result = downloader.download(
                _make_options(url, args, config),
                on_progress=printer,
                ffmpeg_path=ffmpeg,
            )
        except KeyboardInterrupt:
            printer.finish()
            console.say()
            console.say("  Cancelled. Nothing else will be downloaded.", YELLOW)
            return 130
        printer.finish()
        if result.ok:
            successes.extend(result.filepaths)
            names = ", ".join(Path(path).name for path in result.filepaths[:3])
            if len(result.filepaths) > 3:
                names += f", and {len(result.filepaths) - 3} more"
            console.say(f"  Saved: {names}", GREEN)
        else:
            failures += 1
            console.error(result.error or "Something went wrong.")
        console.say()

    _summary(console, successes, failures, output_dir)
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
