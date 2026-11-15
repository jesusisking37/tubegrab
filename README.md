# TubeGrab

A friendly YouTube downloader for Windows and Linux.

- **Windows** gets a small, welcoming app (a single `TubeGrab.exe`) with a big Download button and no command line in sight.
- **Linux** gets a clean, colourful CLI that stays out of your way.
- **Both** share the same download engine, so features and fixes land everywhere at once.

TubeGrab does the boring setup for you. On Windows it downloads `yt-dlp` automatically, and if `ffmpeg` is missing it fetches that too, so video and audio downloads just work.

> Download only content you own or have permission to download. Respect YouTube's Terms of Service and the rights of creators.

## Features

- Video downloads with resolution choices from 4K down to 360p
- MP4, MKV, and WebM containers
- Video and audio bitrate controls
- Audio-only downloads as MP3, M4A, FLAC, WAV, or Opus
- Whole-playlist support (off by default)
- Optional thumbnail and metadata embedding
- Live progress, speed, and ETA
- Remembers your last settings
- Friendly error messages instead of raw stack traces
- Automatic `yt-dlp` setup on Windows, with a one-click updater
- A Linux CLI that asks for a link if you forget to pass one

## Get it

### Windows

Pick one from the [Releases](../../releases) page:

- **Single file:** download `TubeGrab-onefile.exe` and run it. This is the simplest option, but Windows is more likely to warn about it because it unpacks itself at startup.
- **Folder app (recommended):** download `TubeGrab-windows-x64.zip`, extract it, then run `TubeGrab.exe`. Starts faster and avoids the most common antivirus false positive.

No installer or Python is needed either way. The first launch downloads `yt-dlp` into `%LOCALAPPDATA%\TubeGrab\bin`. `ffmpeg` is fetched automatically the first time a download needs it.

Each release also includes `SHA256SUMS.txt`. To check your download in PowerShell:

```powershell
Get-FileHash .\TubeGrab-onefile.exe -Algorithm SHA256
```


### Linux

The CLI works with Python 3.9+:

```bash
git clone https://github.com/DanielGaming953/tubegrab.git
cd tubegrab
pipx install .
```

Or run it straight from a checkout:

```bash
python -m pip install -r requirements.txt
python -m tubegrab
```

TubeGrab uses your system `yt-dlp` and `ffmpeg` when they are installed, and falls back to the bundled Python packages otherwise. On Arch:

```bash
sudo pacman -S yt-dlp ffmpeg
pipx install .
```

## Using the Linux CLI

```bash
# Paste a link when asked
tubegrab

# Direct link
tubegrab https://youtu.be/VIDEO_ID

# Audio only
tubegrab -a https://youtu.be/VIDEO_ID
tubegrab --audio --format flac https://youtu.be/VIDEO_ID

# Pick a resolution and a folder
tubegrab -q 720 -o ~/Videos https://youtu.be/VIDEO_ID
tubegrab --resolution 1080 --video-format mkv --video-bitrate 4000 https://youtu.be/VIDEO_ID

# Audio with a specific format and bitrate
tubegrab -a -f m4a --audio-bitrate 256 https://youtu.be/VIDEO_ID

# Whole playlist
tubegrab --playlist https://www.youtube.com/playlist?list=PLAYLIST_ID

# Several links at once
tubegrab https://youtu.be/ONE https://youtu.be/TWO

# Update yt-dlp
tubegrab --update
```

Run `tubegrab --help` for the full list.

## How the Windows setup works

On launch, TubeGrab:

1. Looks for a usable `yt-dlp` (a downloaded copy, a bundled one, or a system install).
2. Downloads the latest `yt-dlp.exe` from the official GitHub releases if it is missing or broken.
3. Checks for a newer release every few days and updates quietly in the background.
4. Finds `ffmpeg`, and if none exists, downloads a one-time build the first time a download needs it.

Everything lives under `%LOCALAPPDATA%\TubeGrab`, and your preferences are stored in `%APPDATA%\TubeGrab\config.json`. Nothing else is written outside the folder you pick.

You can force an update at any time with the **Update yt-dlp** link in the app.

## Windows SmartScreen and antivirus warnings

TubeGrab is unsigned and packages Python with PyInstaller, so Windows may show
"Windows protected your PC" or an antivirus heuristic such as `Wacatac.B!ml`.
The folder zip is much less likely to be flagged because it does not
self-extract. The single-file `TubeGrab-onefile.exe` does self-extract to
`%TEMP%` at launch, so antivirus tools are more likely to flag it. No unsigned
Python app is guaranteed to avoid every scanner.

If you trust the source and the checksum matches:

- **SmartScreen:** click **More info**, then **Run anyway**.
- **Defender quarantined it:** open Windows Security, go to **Protection
  history**, find the item, and choose **Actions > Allow**. Do not disable
  Defender globally.
- **Report a false positive:** https://www.microsoft.com/en-us/wdsi/filesubmission

The permanent fix is a code-signing certificate, which costs money. Until then,
you can always build the app yourself from source, or test it in Windows Sandbox
or a VM if you want to be extra careful.

## Build the Windows exe yourself

On a Windows machine with Python 3.9+ installed:

```bat
scripts\build_windows.bat
```

This produces two builds:

- Folder app: `dist\TubeGrab\TubeGrab.exe` (the release zip contains that folder)
- Single file: `dist\TubeGrab-onefile.exe`

The underlying commands are:

```bat
python -m pip install -r requirements-dev.txt
python -m PyInstaller --noconfirm --clean packaging\tubegrab.spec
python -m PyInstaller --noconfirm --clean packaging\tubegrab-onefile.spec
```

## Put it on GitHub

The repository is already laid out for GitHub Actions. Create the repo and push:

```bash
git init
git add .
git commit -m "Initial commit: friendly YouTube downloader"
gh auth login
gh repo create tubegrab --public --source=. --push
```

Every push runs the tests on Linux and builds both Windows variants. Push a tag to publish a release with both attached:

```bash
git tag v0.1.0
git push origin v0.1.0
```

The workflow in `.github/workflows/build.yml` uses `softprops/action-gh-release` to attach the folder zip, the single-file exe, and checksums automatically.

## Project layout

```text
app.py                     entry point used by the Windows exe
tubegrab/config.py         preferences that persist between runs
tubegrab/deps.py           yt-dlp and ffmpeg discovery, download, and updates
tubegrab/downloader.py     shared download engine and progress parsing
tubegrab/gui.py            Windows-friendly Tkinter app
tubegrab/cli.py            Linux-friendly command line interface
packaging/tubegrab.spec    PyInstaller recipe for the folder app
packaging/tubegrab-onefile.spec  PyInstaller recipe for the single-file exe
packaging/icon.ico         app and window icon
scripts/build_windows.bat  double-click Windows build
tests/                     unit tests for the shared engine
```

## Troubleshooting

**Something stopped working after a YouTube change.**
Click **Update yt-dlp** in the app, or run `tubegrab --update`. YouTube changes things often, and yt-dlp ships fixes quickly.

**Windows says the app can't be verified.**
The exe is unsigned, so SmartScreen may warn you. Choose **More info** then **Run anyway**, or build it yourself with the script above.

**Setup says the certificate could not be verified.**
Update to TubeGrab 0.1.3 or newer. It uses the Windows certificate store plus a bundled CA list. On Linux, make sure `ca-certificates` is installed.

**Downloads land in the wrong place.**
Use the **Change** button in the app, or pass `-o /path/to/folder` on Linux.

## License

MIT. See [LICENSE](LICENSE).
