from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox, ttk

from . import APP_NAME, __version__, deps, downloader
from .config import Config, default_download_dir

BG = "#FFF7EF"
CARD = "#FFFFFF"
BORDER = "#EADFD5"
TEXT = "#2B2622"
MUTED = "#7C6F66"
ACCENT = "#E4572E"
ACCENT_DARK = "#C8461F"
ACCENT_SOFT = "#FBE3D9"
ACCENT_HOVER = "#F3CDBB"
SUCCESS = "#2E9E5B"
ERROR = "#C0392B"

VIDEO_FORMATS = {
    "Auto (MP4)": "auto",
    "MP4": "mp4",
    "MKV": "mkv",
    "WebM": "webm",
}
RESOLUTIONS = {
    "Best available": "best",
    "2160p (4K)": "2160",
    "1440p": "1440",
    "1080p": "1080",
    "720p": "720",
    "480p": "480",
    "360p": "360",
}
VIDEO_BITRATES = {
    "Best available": "best",
    "8000 kbps": "8000",
    "4000 kbps": "4000",
    "2000 kbps": "2000",
    "1000 kbps": "1000",
    "500 kbps": "500",
}
AUDIO_FORMATS = {
    "MP3": "mp3",
    "M4A": "m4a",
    "FLAC": "flac",
    "WAV": "wav",
    "Opus": "opus",
}
AUDIO_BITRATES = {
    "Best (VBR)": "best",
    "320 kbps": "320",
    "256 kbps": "256",
    "192 kbps": "192",
    "128 kbps": "128",
    "96 kbps": "96",
}


def _label_for(mapping: dict[str, str], value: str) -> str:
    for label, stored in mapping.items():
        if stored == value:
            return label
    return next(iter(mapping))


def _icon_path() -> Path | None:
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "packaging" / "icon.ico")
    candidates.append(Path(__file__).resolve().parent.parent / "packaging" / "icon.ico")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _enable_dpi_awareness() -> None:
    if not sys.platform.startswith("win"):
        return
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


class TubeGrabApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.config_data = Config.load()
        self.events: queue.Queue = queue.Queue()
        self._cancel = threading.Event()
        self._proc = None
        self._ytdlp: list[str] | None = None
        self._ffmpeg: str | None = None
        self._busy = False
        self._ready = False
        self._setting_up = False
        self._pending_download = False
        self._saved_any = False
        self._last_folder: str | None = None
        self._current_title = ""

        self.title(f"{APP_NAME} {__version__}")
        icon = _icon_path()
        if icon is not None:
            try:
                self.iconbitmap(str(icon))
            except tk.TclError:
                pass
        self.configure(bg=BG)
        self.geometry("800x700")
        self.minsize(700, 640)
        self._setup_fonts()
        self._setup_styles()
        self._build_ui()
        self._load_config_into_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind("<Control-Return>", lambda _event: self._on_download())
        self.after(100, self._poll_events)
        self._start_setup()

    def _setup_fonts(self) -> None:
        families = set(tkfont.families(self))
        family = (
            "Segoe UI"
            if "Segoe UI" in families
            else ("Helvetica" if "Helvetica" in families else "TkDefaultFont")
        )
        self.font_title = tkfont.Font(family=family, size=30, weight="bold")
        self.font_tagline = tkfont.Font(family=family, size=12)
        self.font_heading = tkfont.Font(family=family, size=11, weight="bold")
        self.font_body = tkfont.Font(family=family, size=10)
        self.font_small = tkfont.Font(family=family, size=9)
        self.font_button = tkfont.Font(family=family, size=13, weight="bold")

    def _setup_styles(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("Card.TFrame", background=CARD)
        style.configure("Card.TLabel", background=CARD, foreground=TEXT, font=self.font_body)
        style.configure(
            "CardHeading.TLabel",
            background=CARD,
            foreground=TEXT,
            font=self.font_heading,
        )
        style.configure(
            "CardMuted.TLabel",
            background=CARD,
            foreground=MUTED,
            font=self.font_small,
        )
        style.configure(
            "Card.TCheckbutton",
            background=CARD,
            foreground=TEXT,
            font=self.font_body,
        )
        style.map("Card.TCheckbutton", background=[("active", CARD)])
        style.configure(
            "Accent.Toolbutton",
            background=ACCENT_SOFT,
            foreground=TEXT,
            font=self.font_heading,
            padding=(20, 9),
            borderwidth=0,
            relief="flat",
        )
        style.map(
            "Accent.Toolbutton",
            background=[("selected", ACCENT), ("active", ACCENT_HOVER)],
            foreground=[("selected", "#FFFFFF")],
        )
        style.configure("TEntry", padding=8)
        style.configure("TCombobox", padding=6)
        style.configure(
            "Accent.Horizontal.TProgressbar",
            troughcolor="#F1E6DC",
            background=ACCENT,
            bordercolor="#F1E6DC",
            lightcolor=ACCENT,
            darkcolor=ACCENT,
            thickness=12,
        )

    def _build_ui(self) -> None:
        outer = tk.Frame(self, bg=BG)
        outer.pack(fill="both", expand=True, padx=30, pady=22)

        header = tk.Frame(outer, bg=BG)
        header.pack(fill="x", pady=(0, 16))
        tk.Label(header, text=APP_NAME, bg=BG, fg=TEXT, font=self.font_title).pack(
            anchor="w"
        )
        tk.Label(
            header,
            text="Paste one or more links, choose a format, and we'll take care of the rest.",
            bg=BG,
            fg=MUTED,
            font=self.font_tagline,
        ).pack(anchor="w", pady=(2, 0))

        card = tk.Frame(outer, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        card.pack(fill="both", expand=True)
        inner = tk.Frame(card, bg=CARD)
        inner.pack(fill="both", expand=True, padx=26, pady=22)

        ttk.Label(inner, text="YouTube links", style="CardHeading.TLabel").pack(anchor="w")
        link_row = tk.Frame(inner, bg=CARD)
        link_row.pack(fill="x", pady=(6, 16))
        self.url_var = tk.StringVar()
        self.url_entry = ttk.Entry(link_row, textvariable=self.url_var, font=self.font_body)
        self.url_entry.pack(side="left", fill="x", expand=True, ipady=6)
        paste_button = tk.Button(
            link_row,
            text="Paste",
            command=self._paste,
            bg=ACCENT_SOFT,
            fg=TEXT,
            activebackground=ACCENT_HOVER,
            activeforeground=TEXT,
            relief="flat",
            bd=0,
            padx=18,
            pady=8,
            cursor="hand2",
            font=self.font_body,
        )
        paste_button.pack(side="left", padx=(10, 0))
        self.url_entry.bind("<Return>", lambda _event: self._on_download())

        mode_row = tk.Frame(inner, bg=CARD)
        mode_row.pack(fill="x", pady=(0, 14))
        ttk.Label(
            mode_row, text="What are we grabbing?", style="CardHeading.TLabel"
        ).pack(anchor="w")
        segments = tk.Frame(mode_row, bg=CARD)
        segments.pack(anchor="w", pady=(6, 0))
        self.mode_var = tk.StringVar(value="video")
        ttk.Radiobutton(
            segments,
            text="Video",
            value="video",
            variable=self.mode_var,
            style="Accent.Toolbutton",
            command=self._on_mode_change,
        ).pack(side="left")
        ttk.Radiobutton(
            segments,
            text="Audio only",
            value="audio",
            variable=self.mode_var,
            style="Accent.Toolbutton",
            command=self._on_mode_change,
        ).pack(side="left", padx=(8, 0))

        settings_area = tk.Frame(inner, bg=CARD)
        settings_area.pack(fill="x", pady=(0, 14))
        self.video_settings = tk.Frame(settings_area, bg=CARD)
        for column in range(3):
            self.video_settings.grid_columnconfigure(column, weight=1, uniform="video")
        self.video_format_var = tk.StringVar()
        self.resolution_var = tk.StringVar()
        self.video_bitrate_var = tk.StringVar()
        self._settings_field(
            self.video_settings, 0, "Format", self.video_format_var, VIDEO_FORMATS
        )
        self._settings_field(
            self.video_settings, 1, "Resolution", self.resolution_var, RESOLUTIONS
        )
        self._settings_field(
            self.video_settings, 2, "Bitrate", self.video_bitrate_var, VIDEO_BITRATES
        )

        self.audio_settings = tk.Frame(settings_area, bg=CARD)
        for column in range(2):
            self.audio_settings.grid_columnconfigure(column, weight=1, uniform="audio")
        self.audio_format_var = tk.StringVar()
        self.audio_bitrate_var = tk.StringVar()
        self.audio_format_box = self._settings_field(
            self.audio_settings, 0, "Format", self.audio_format_var, AUDIO_FORMATS
        )
        self.audio_bitrate_box = self._settings_field(
            self.audio_settings, 1, "Bitrate", self.audio_bitrate_var, AUDIO_BITRATES
        )
        self.audio_format_box.bind(
            "<<ComboboxSelected>>", lambda _event: self._on_audio_format_change()
        )

        folder_row = tk.Frame(inner, bg=CARD)
        folder_row.pack(fill="x", pady=(0, 14))
        ttk.Label(folder_row, text="Save to", style="CardHeading.TLabel").pack(anchor="w")
        folder_line = tk.Frame(folder_row, bg=CARD)
        folder_line.pack(fill="x", pady=(6, 0))
        self.folder_var = tk.StringVar()
        ttk.Entry(folder_line, textvariable=self.folder_var, font=self.font_body).pack(
            side="left", fill="x", expand=True, ipady=6
        )
        tk.Button(
            folder_line,
            text="Change",
            command=self._choose_folder,
            bg=CARD,
            fg=ACCENT,
            activebackground=CARD,
            activeforeground=ACCENT_DARK,
            relief="flat",
            bd=0,
            padx=14,
            pady=8,
            cursor="hand2",
            font=self.font_body,
        ).pack(side="left", padx=(10, 0))

        options_row = tk.Frame(inner, bg=CARD)
        options_row.pack(fill="x", pady=(0, 18))
        self.playlist_var = tk.BooleanVar()
        self.thumb_var = tk.BooleanVar()
        self.meta_var = tk.BooleanVar()
        ttk.Checkbutton(
            options_row,
            text="Whole playlist",
            variable=self.playlist_var,
            style="Card.TCheckbutton",
        ).pack(side="left")
        ttk.Checkbutton(
            options_row,
            text="Embed thumbnail",
            variable=self.thumb_var,
            style="Card.TCheckbutton",
        ).pack(side="left", padx=(18, 0))
        ttk.Checkbutton(
            options_row,
            text="Embed metadata",
            variable=self.meta_var,
            style="Card.TCheckbutton",
        ).pack(side="left", padx=(18, 0))

        action_row = tk.Frame(inner, bg=CARD)
        action_row.pack(fill="x", pady=(0, 14))
        self.download_btn = tk.Button(
            action_row,
            text="Download",
            command=self._on_download,
            bg=ACCENT,
            fg="#FFFFFF",
            activebackground=ACCENT_DARK,
            activeforeground="#FFFFFF",
            disabledforeground="#F6D2C7",
            relief="flat",
            bd=0,
            font=self.font_button,
            cursor="hand2",
            pady=12,
        )
        self.download_btn.pack(side="left", fill="x", expand=True)
        self.cancel_btn = tk.Button(
            action_row,
            text="Cancel",
            command=self._on_cancel,
            bg=BG,
            fg=MUTED,
            activebackground=BG,
            activeforeground=TEXT,
            relief="flat",
            bd=0,
            font=self.font_body,
            cursor="hand2",
            padx=16,
        )

        progress_row = tk.Frame(inner, bg=CARD)
        progress_row.pack(fill="x")
        self.progress = ttk.Progressbar(
            progress_row,
            style="Accent.Horizontal.TProgressbar",
            mode="determinate",
            maximum=100,
        )
        self.progress.pack(fill="x")
        status_line = tk.Frame(progress_row, bg=CARD)
        status_line.pack(fill="x", pady=(8, 0))
        self.status_var = tk.StringVar(value="Getting things ready...")
        self.detail_var = tk.StringVar(value="")
        self.status_label = tk.Label(
            status_line,
            textvariable=self.status_var,
            bg=CARD,
            fg=TEXT,
            font=self.font_body,
            anchor="w",
            justify="left",
        )
        self.status_label.pack(side="left", fill="x", expand=True)
        self.open_btn = tk.Button(
            status_line,
            text="Open folder",
            command=self._open_folder,
            bg=CARD,
            fg=ACCENT,
            activebackground=CARD,
            activeforeground=ACCENT_DARK,
            relief="flat",
            bd=0,
            font=self.font_small,
            cursor="hand2",
        )
        self.detail_label = tk.Label(
            progress_row,
            textvariable=self.detail_var,
            bg=CARD,
            fg=MUTED,
            font=self.font_small,
            anchor="w",
            justify="left",
            wraplength=660,
        )
        self.detail_label.pack(fill="x", pady=(4, 0))

        footer = tk.Frame(outer, bg=BG)
        footer.pack(fill="x", pady=(12, 0))
        tk.Label(
            footer,
            text="Your links aren't stored. Downloads go straight to your folder.",
            bg=BG,
            fg=MUTED,
            font=self.font_small,
        ).pack(side="left")
        update_button = tk.Button(
            footer,
            text="Update yt-dlp",
            command=self._update_ytdlp,
            bg=BG,
            fg=ACCENT,
            activebackground=BG,
            activeforeground=ACCENT_DARK,
            relief="flat",
            bd=0,
            font=self.font_small,
            cursor="hand2",
        )
        update_button.pack(side="right")
        tk.Label(
            footer, text=f"v{__version__}", bg=BG, fg=MUTED, font=self.font_small
        ).pack(side="right", padx=(0, 14))
        self.retry_btn = tk.Button(
            footer,
            text="Retry setup",
            command=self._start_setup,
            bg=BG,
            fg=ACCENT,
            activebackground=BG,
            activeforeground=ACCENT_DARK,
            relief="flat",
            bd=0,
            font=self.font_small,
            cursor="hand2",
        )

    def _settings_field(
        self,
        parent: tk.Widget,
        column: int,
        label: str,
        variable: tk.StringVar,
        values,
    ) -> ttk.Combobox:
        cell = tk.Frame(parent, bg=CARD)
        cell.grid(
            row=0,
            column=column,
            sticky="ew",
            padx=(0 if column == 0 else 14, 0),
        )
        ttk.Label(cell, text=label, style="CardHeading.TLabel").pack(anchor="w")
        combo = ttk.Combobox(
            cell,
            textvariable=variable,
            state="readonly",
            values=list(values),
            font=self.font_body,
        )
        combo.pack(fill="x", pady=(6, 0))
        return combo

    def _load_config_into_ui(self) -> None:
        data = self.config_data
        self.folder_var.set(data.download_dir or default_download_dir())
        self.playlist_var.set(data.playlist)
        self.thumb_var.set(data.embed_thumbnail)
        self.meta_var.set(data.embed_metadata)
        self.mode_var.set(data.mode)
        self.video_format_var.set(_label_for(VIDEO_FORMATS, data.video_format))
        self.resolution_var.set(_label_for(RESOLUTIONS, data.video_quality))
        self.video_bitrate_var.set(_label_for(VIDEO_BITRATES, data.video_bitrate))
        self.audio_format_var.set(
            _label_for(AUDIO_FORMATS, data.audio_format)
        )
        self.audio_bitrate_var.set(_label_for(AUDIO_BITRATES, data.audio_bitrate))
        self._sync_mode_settings()
        self._on_audio_format_change()

    def _sync_mode_settings(self) -> None:
        if self.mode_var.get() == "audio":
            self.video_settings.pack_forget()
            self.audio_settings.pack(fill="x")
        else:
            self.audio_settings.pack_forget()
            self.video_settings.pack(fill="x")

    def _on_mode_change(self) -> None:
        self._sync_mode_settings()

    def _on_audio_format_change(self) -> None:
        if AUDIO_FORMATS.get(self.audio_format_var.get()) in ("flac", "wav"):
            self.audio_bitrate_var.set(_label_for(AUDIO_BITRATES, "best"))
            self.audio_bitrate_box.configure(state="disabled")
        else:
            self.audio_bitrate_box.configure(state="readonly")

    def _output_dir(self) -> str:
        folder = self.folder_var.get().strip().strip('"')
        return folder or default_download_dir()

    def _collect_options(self, url: str) -> downloader.DownloadOptions:
        return downloader.DownloadOptions(
            url=url,
            mode=self.mode_var.get(),
            video_quality=RESOLUTIONS.get(self.resolution_var.get(), "best"),
            video_format=VIDEO_FORMATS.get(self.video_format_var.get(), "auto"),
            video_bitrate=VIDEO_BITRATES.get(self.video_bitrate_var.get(), "best"),
            audio_format=AUDIO_FORMATS.get(self.audio_format_var.get(), "mp3"),
            audio_bitrate=AUDIO_BITRATES.get(self.audio_bitrate_var.get(), "best"),
            output_dir=self._output_dir(),
            playlist=self.playlist_var.get(),
            embed_thumbnail=self.thumb_var.get(),
            embed_metadata=self.meta_var.get(),
        )

    def _split_urls(self) -> list[str]:
        raw = self.url_var.get().replace(",", " ").replace(";", " ").split()
        urls: list[str] = []
        for item in raw:
            item = item.strip()
            if item and item not in urls:
                urls.append(item)
        return urls

    def _set_status(self, message: str, color: str = TEXT) -> None:
        self.status_var.set(message)
        self.status_label.configure(fg=color)

    def _paste(self) -> None:
        try:
            text = self.clipboard_get().strip()
        except tk.TclError:
            text = ""
        if not text:
            self._set_status("There was nothing to paste. Copy a link first.", ACCENT_DARK)
            return
        links = text.replace(",", " ").replace(";", " ").split()
        self.url_var.set(" ".join(links))
        if len(links) > 1:
            self._set_status(
                f"{len(links)} links pasted. Hit Download to grab them all.", TEXT
            )
        else:
            self._set_status("Link pasted. Hit Download when you're ready.", TEXT)

    def _choose_folder(self) -> None:
        current = self._output_dir()
        chosen = filedialog.askdirectory(
            title="Where should downloads go?",
            initialdir=current if Path(current).is_dir() else str(Path.home()),
            mustexist=False,
        )
        if chosen:
            self.folder_var.set(chosen)

    def _save_config(self, folder: str | None = None) -> None:
        data = self.config_data
        data.mode = self.mode_var.get()
        data.download_dir = folder or self._output_dir()
        data.playlist = self.playlist_var.get()
        data.embed_thumbnail = self.thumb_var.get()
        data.embed_metadata = self.meta_var.get()
        data.video_quality = RESOLUTIONS.get(
            self.resolution_var.get(), data.video_quality
        )
        data.video_format = VIDEO_FORMATS.get(
            self.video_format_var.get(), data.video_format
        )
        data.video_bitrate = VIDEO_BITRATES.get(
            self.video_bitrate_var.get(), data.video_bitrate
        )
        data.audio_format = AUDIO_FORMATS.get(
            self.audio_format_var.get(), data.audio_format
        )
        data.audio_bitrate = AUDIO_BITRATES.get(
            self.audio_bitrate_var.get(), data.audio_bitrate
        )
        data.save()

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        if busy:
            self.download_btn.configure(state="disabled", text="Downloading...")
            self.cancel_btn.configure(state="normal")
            self.cancel_btn.pack(side="right", padx=(10, 0))
        else:
            self.download_btn.configure(state="normal", text="Download")
            self.cancel_btn.pack_forget()

    def _remember_process(self, process) -> None:
        self._proc = process

    def _on_download(self) -> None:
        if self._busy:
            return
        urls = self._split_urls()
        if not urls:
            self._set_status(
                "Paste a link first and we'll take it from there.", ACCENT_DARK
            )
            self.url_entry.focus_set()
            return
        if any(not downloader.looks_like_url(url) for url in urls):
            self._set_status(
                "That doesn't look like a link. Try something like "
                "https://youtube.com/watch?v=...",
                ERROR,
            )
            return
        if not self._ready:
            self._pending_download = True
            self._set_status(
                "Getting things ready. Your download will start automatically.",
                TEXT,
            )
            self.detail_var.set("This only takes a moment the first time.")
            if not self._setting_up:
                self._start_setup()
            return
        folder = self._output_dir()
        try:
            Path(folder).mkdir(parents=True, exist_ok=True)
        except OSError:
            self._set_status("I couldn't use that folder. Pick another one?", ERROR)
            return
        self._save_config(folder)
        options = [self._collect_options(url) for url in urls]
        self._cancel.clear()
        self._proc = None
        self._last_folder = folder
        self._saved_any = False
        self._current_title = ""
        self._set_busy(True)
        self.progress.configure(mode="determinate", maximum=100, value=0)
        self._set_status("Reading the link...", TEXT)
        self.detail_var.set("")
        self.open_btn.pack_forget()
        threading.Thread(
            target=self._download_worker, args=(options,), daemon=True
        ).start()

    def _download_worker(self, options_list: list[downloader.DownloadOptions]) -> None:
        try:
            ffmpeg = self._ffmpeg
            if os.name == "nt" and not ffmpeg:
                self.events.put(
                    (
                        "status",
                        "One-time setup: getting ffmpeg ready... this can take a minute.",
                    )
                )
                try:
                    ffmpeg = deps.ensure_ffmpeg_windows(
                        on_progress=lambda done, total: self.events.put(
                            ("setup_progress", done, total)
                        ),
                        on_status=lambda message: self.events.put(("status", message)),
                    )
                    self._ffmpeg = ffmpeg
                    self.events.put(("ffmpeg_ready", ffmpeg))
                except Exception as exc:
                    self.events.put(
                        (
                            "failed",
                            downloader.DownloadResult(
                                ok=False,
                                error=f"I couldn't get ffmpeg ready: {exc}",
                            ),
                        )
                    )
                    return
            total = len(options_list)
            finished = 0
            for index, options in enumerate(options_list, 1):
                if self._cancel.is_set():
                    break
                if total == 1:
                    self.events.put(("status", "Reading the link..."))
                else:
                    self.events.put(("status", f"Reading link {index} of {total}..."))
                result = downloader.download(
                    options,
                    on_progress=lambda progress: self.events.put(("progress", progress)),
                    on_process=self._remember_process,
                    ffmpeg_path=ffmpeg,
                    cancel_event=self._cancel,
                )
                if self._cancel.is_set() and not result.ok:
                    break
                if not result.ok:
                    self.events.put(("failed", result))
                    return
                finished += 1
                self.events.put(("file_done", result, finished, total))
            self.events.put(("all_done", self._cancel.is_set()))
        except deps.DependencyError as exc:
            self.events.put(
                ("failed", downloader.DownloadResult(ok=False, error=str(exc)))
            )
        except Exception:
            self.events.put(
                (
                    "failed",
                    downloader.DownloadResult(
                        ok=False,
                        error="Something unexpected happened. Please try again.",
                    ),
                )
            )

    def _on_cancel(self) -> None:
        if not self._busy:
            return
        self._cancel.set()
        self._set_status("Cancelling...", MUTED)
        self.cancel_btn.configure(state="disabled")
        process = self._proc
        if process is not None and process.poll() is None:
            try:
                process.terminate()
            except OSError:
                pass

    def _render_progress(self, progress: downloader.Progress) -> None:
        if progress.title:
            self._current_title = progress.title
        if progress.status == "starting":
            if progress.title:
                self._set_status(f"Found: {progress.title}", TEXT)
            return
        if progress.status == "downloading" and progress.percent is not None:
            self.progress.stop()
            self.progress.configure(
                mode="determinate",
                maximum=100,
                value=max(0.0, min(100.0, progress.percent)),
            )
            title = progress.title or self._current_title
            self._set_status(
                f"Downloading: {title}" if title else "Downloading...", TEXT
            )
            pieces = []
            if progress.downloaded and progress.total:
                pieces.append(f"{progress.downloaded} of {progress.total}")
            if progress.speed:
                pieces.append(progress.speed)
            if progress.eta:
                pieces.append(f"{progress.eta} left")
            self.detail_var.set("  |  ".join(pieces))
            return
        if progress.status == "processing":
            self.progress.configure(mode="determinate", value=100)
            self._set_status("Finishing up...", TEXT)
            if progress.message:
                self.detail_var.set(progress.message)

    def _on_file_done(
        self,
        result: downloader.DownloadResult,
        finished: int,
        total: int,
    ) -> None:
        self._saved_any = True
        if result.filepaths:
            self._last_folder = str(Path(result.filepaths[-1]).parent)
        title = result.title
        if not title and result.filepaths:
            title = Path(result.filepaths[-1]).stem
        title = title or "your download"
        if finished < total:
            self._set_status(f"Saved: {title}. Working on the next one...", SUCCESS)
        else:
            self._set_status(f"Saved: {title}", SUCCESS)
        self.detail_var.set(self._last_folder or "")
        self.progress.configure(mode="determinate", maximum=100, value=100)
        self.open_btn.pack(side="right")

    def _on_failed(self, result: downloader.DownloadResult) -> None:
        self._set_busy(False)
        self._set_status("That didn't work. Here's what happened:", ERROR)
        self.detail_var.set(result.error or "Something went wrong. Please try again.")
        self.progress.configure(mode="determinate", value=0)

    def _on_all_done(self, cancelled: bool) -> None:
        self._set_busy(False)
        if cancelled:
            self._set_status("Cancelled. Nothing else will be downloaded.", MUTED)
        elif self._saved_any:
            self._set_status("All done. Enjoy!", SUCCESS)
        self.progress.configure(mode="determinate")

    def _start_setup(self) -> None:
        if self._setting_up:
            return
        self._setting_up = True
        self._ready = False
        self.download_btn.configure(state="normal", text="Download")
        self.retry_btn.pack_forget()
        self.open_btn.pack_forget()
        self.progress.configure(mode="determinate", maximum=100, value=0)
        self._set_status("Getting things ready...", TEXT)
        self.detail_var.set("This only takes a moment the first time.")
        threading.Thread(target=self._setup_worker, daemon=True).start()

    def _setup_worker(self) -> None:
        try:
            command, ffmpeg = deps.prepare(
                on_progress=lambda done, total: self.events.put(
                    ("setup_progress", done, total)
                ),
                on_status=lambda message: self.events.put(("status", message)),
                check_updates=True,
            )
            self.events.put(("setup_done", command, ffmpeg, None))
        except Exception as exc:
            self.events.put(("setup_done", None, None, str(exc) or "Unknown error"))

    def _apply_setup(
        self,
        command: list[str] | None,
        ffmpeg: str | None,
        error: str | None,
    ) -> None:
        self._setting_up = False
        if error or not command:
            self._ready = False
            self._pending_download = False
            self.download_btn.configure(state="normal", text="Download")
            self._set_status("I couldn't get yt-dlp ready.", ERROR)
            self.detail_var.set(
                str(
                    error
                    or "Check your internet connection, then press Download to retry."
                )
            )
            self.progress.configure(value=0)
            self.retry_btn.pack(side="right", padx=(0, 14))
            return
        self._ytdlp = command
        self._ffmpeg = ffmpeg
        self._ready = True
        self.retry_btn.pack_forget()
        self.download_btn.configure(state="normal", text="Download")
        self.progress.configure(value=0)
        self._set_status("Ready when you are.", TEXT)
        if os.name == "nt" and not ffmpeg:
            self.detail_var.set(
                "Almost ready. ffmpeg will be fetched automatically on your first download."
            )
        else:
            self.detail_var.set("Everything is ready. Paste a link to get started.")
        if self._pending_download:
            self._pending_download = False
            self.after(50, self._on_download)

    def _update_ytdlp(self) -> None:
        if self._busy:
            return
        self._set_status("Checking for a newer yt-dlp...", TEXT)
        self.detail_var.set("")
        threading.Thread(target=self._update_worker, daemon=True).start()

    def _update_worker(self) -> None:
        try:
            command = deps.update_ytdlp(
                on_progress=lambda done, total: self.events.put(
                    ("setup_progress", done, total)
                ),
                on_status=lambda message: self.events.put(("status", message)),
            )
            self.events.put(("update_done", command, None))
        except Exception as exc:
            self.events.put(("update_done", None, str(exc)))

    def _open_folder(self) -> None:
        folder = self._last_folder or self._output_dir()
        try:
            if sys.platform.startswith("win"):
                os.startfile(folder)  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", folder])
            else:
                subprocess.Popen(["xdg-open", folder])
        except OSError:
            self._set_status("I couldn't open that folder.", ERROR)

    def _handle_event(self, event: tuple) -> None:
        kind = event[0]
        if kind == "status":
            self._set_status(event[1], TEXT)
        elif kind == "setup_progress":
            done, total = event[1], event[2]
            if total:
                self.progress.configure(
                    mode="determinate",
                    maximum=100,
                    value=done * 100 / total,
                )
                self.detail_var.set(
                    f"{downloader.human_bytes(done)} of {downloader.human_bytes(total)}"
                )
        elif kind == "setup_done":
            self._apply_setup(event[1], event[2], event[3])
        elif kind == "ffmpeg_ready":
            self._ffmpeg = event[1]
        elif kind == "progress":
            self._render_progress(event[1])
        elif kind == "file_done":
            self._on_file_done(event[1], event[2], event[3])
        elif kind == "failed":
            self._on_failed(event[1])
        elif kind == "all_done":
            self._on_all_done(event[1])
        elif kind == "update_done":
            command, error = event[1], event[2]
            if error:
                self._set_status("yt-dlp couldn't update itself.", ERROR)
                self.detail_var.set(str(error))
            else:
                self._ytdlp = command
                self._set_status("yt-dlp is up to date. You're good to go!", SUCCESS)
                self.detail_var.set("")
            self.progress.configure(mode="determinate", maximum=100, value=0)

    def _poll_events(self) -> None:
        try:
            while True:
                self._handle_event(self.events.get_nowait())
        except queue.Empty:
            pass
        self.after(100, self._poll_events)

    def _on_close(self) -> None:
        if self._busy:
            keep_open = messagebox.askyesno(
                APP_NAME, "A download is still running. Stop it and close?"
            )
            if not keep_open:
                return
            self._cancel.set()
            if self._proc is not None and self._proc.poll() is None:
                try:
                    self._proc.terminate()
                except OSError:
                    pass
        self._save_config()
        self.destroy()


def main() -> int:
    _enable_dpi_awareness()
    app = TubeGrabApp()
    app.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
