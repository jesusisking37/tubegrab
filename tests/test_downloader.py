from __future__ import annotations

from pathlib import Path

from tubegrab import downloader


def make_options(**overrides):
    values = {
        "url": "https://www.youtube.com/watch?v=abc123",
        "mode": "video",
        "video_quality": "best",
        "audio_format": "mp3",
        "output_dir": "/tmp/downloads",
    }
    values.update(overrides)
    return downloader.DownloadOptions(**values)


def test_video_best_command_requests_best_video_and_audio():
    command = downloader.build_command(make_options(), ytdlp=["yt-dlp"])
    assert command[0] == "yt-dlp"
    assert "-f" in command
    assert command[command.index("-f") + 1] == "bv*+ba/b"
    assert "--merge-output-format" in command
    assert command[command.index("--merge-output-format") + 1] == "mp4"
    assert command[-1] == "https://www.youtube.com/watch?v=abc123"


def test_video_quality_limit_is_applied():
    command = downloader.build_command(
        make_options(video_quality="720"), ytdlp=["yt-dlp"]
    )
    assert command[command.index("-f") + 1] == "bv*[height<=720]+ba/b[height<=720]"


def test_video_container_is_respected():
    mp4 = downloader.build_command(
        make_options(video_format="mp4"), ytdlp=["yt-dlp"]
    )
    assert mp4[mp4.index("-f") + 1].startswith("bv*[ext=mp4]")
    assert mp4[mp4.index("--merge-output-format") + 1] == "mp4"
    webm = downloader.build_command(
        make_options(video_format="webm"), ytdlp=["yt-dlp"]
    )
    assert webm[webm.index("-f") + 1].startswith("bv*[ext=webm]")
    assert webm[webm.index("--merge-output-format") + 1] == "webm"
    mkv = downloader.build_command(make_options(video_format="mkv"), ytdlp=["yt-dlp"])
    assert mkv[mkv.index("--merge-output-format") + 1] == "mkv"


def test_video_bitrate_preference_adds_format_sort():
    command = downloader.build_command(
        make_options(video_quality="720", video_bitrate="2000"), ytdlp=["yt-dlp"]
    )
    assert command[command.index("-S") + 1] == "res:720,br:2000"


def test_video_bitrate_with_best_resolution_prefers_resolution_first():
    command = downloader.build_command(
        make_options(video_bitrate="1000"), ytdlp=["yt-dlp"]
    )
    assert command[command.index("-S") + 1] == "res,br:1000"


def test_audio_bitrate_is_passed_to_ffmpeg():
    command = downloader.build_command(
        make_options(mode="audio", audio_bitrate="192"), ytdlp=["yt-dlp"]
    )
    assert command[command.index("--audio-quality") + 1] == "192K"


def test_lossless_audio_skips_bitrate():
    command = downloader.build_command(
        make_options(mode="audio", audio_format="flac", audio_bitrate="128"),
        ytdlp=["yt-dlp"],
    )
    assert "--audio-quality" not in command


def test_audio_command_extracts_requested_format():
    command = downloader.build_command(
        make_options(mode="audio", audio_format="flac"), ytdlp=["yt-dlp"]
    )
    assert "-x" in command
    assert command[command.index("--audio-format") + 1] == "flac"
    assert "--merge-output-format" not in command


def test_unknown_audio_format_falls_back_to_mp3():
    command = downloader.build_command(
        make_options(mode="audio", audio_format="midi"), ytdlp=["yt-dlp"]
    )
    assert command[command.index("--audio-format") + 1] == "mp3"


def test_playlist_and_embedding_flags():
    command = downloader.build_command(
        make_options(playlist=True, embed_thumbnail=True, embed_metadata=True),
        ytdlp=["yt-dlp"],
    )
    assert "--yes-playlist" in command
    assert "--no-playlist" not in command
    assert "--embed-thumbnail" in command
    assert "--embed-metadata" in command


def test_playlists_are_off_by_default():
    command = downloader.build_command(make_options(), ytdlp=["yt-dlp"])
    assert "--no-playlist" in command
    assert "--yes-playlist" not in command


def test_output_template_uses_chosen_folder(tmp_path):
    options = make_options(output_dir=str(tmp_path))
    command = downloader.build_command(options, ytdlp=["yt-dlp"])
    template = command[command.index("-o") + 1]
    assert template.startswith(str(tmp_path))
    assert template.endswith("%(title)s.%(ext)s")


def test_ffmpeg_location_is_passed():
    command = downloader.build_command(
        make_options(), ytdlp=["yt-dlp"], ffmpeg_path="/usr/bin/ffmpeg"
    )
    assert command[command.index("--ffmpeg-location") + 1] == "/usr/bin/ffmpeg"


def test_parse_progress_line():
    line = "###PROGRESS### 42.5%|2.31MiB/s|00:12|1048576|2500000"
    progress = downloader.parse_line(line)
    assert progress is not None
    assert progress.status == "downloading"
    assert progress.percent == 42.5
    assert progress.speed == "2.31MiB/s"
    assert progress.eta == "00:12"
    assert progress.downloaded == "1.0 MiB"
    assert progress.total == "2.4 MiB"


def test_parse_title_and_file_markers():
    title = downloader.parse_line("###TITLE###My Video")
    path = downloader.parse_line("###FILE###/tmp/My Video.mp4")
    assert title is not None and title.title == "My Video"
    assert path is not None and path.filepath == "/tmp/My Video.mp4"


def test_parse_processing_line():
    progress = downloader.parse_line("[ExtractAudio] Destination: song.mp3")
    assert progress is not None
    assert progress.status == "processing"


def test_friendly_error_maps_common_messages():
    assert "bot" in downloader.friendly_error(
        ["ERROR: Sign in to confirm you're not a bot"]
    ).lower()
    assert "aren't stored" not in downloader.friendly_error(["ERROR: Private video"])
    assert "private" in downloader.friendly_error(["ERROR: Private video"]).lower()
    assert "isn't available" in downloader.friendly_error(
        ["ERROR: [youtube] abc: This video is unavailable"]
    )
    assert "quality" in downloader.friendly_error(
        ["ERROR: Requested format is not available"]
    ).lower()
    assert "internet" in downloader.friendly_error(
        ["ERROR: Unable to download webpage: timed out"]
    ).lower()


def test_url_detection():
    assert downloader.looks_like_url("https://youtu.be/abc")
    assert downloader.looks_like_url("http://example.com/video")
    assert not downloader.looks_like_url("not a url")
    assert not downloader.looks_like_url("youtube.com/watch?v=abc")


def test_human_bytes():
    assert downloader.human_bytes(None) == ""
    assert downloader.human_bytes(999) == "999 B"
    assert downloader.human_bytes(2048) == "2.0 KiB"


def test_default_download_dir_is_a_string():
    from tubegrab.config import default_download_dir

    assert isinstance(default_download_dir(), str)
    assert Path(default_download_dir()).is_absolute()
