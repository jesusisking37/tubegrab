from __future__ import annotations

import sys


def main() -> int:
    args = sys.argv[1:]
    if "--run-yt-dlp" in args:
        index = args.index("--run-yt-dlp")
        sys.argv = [sys.argv[0], *args[index + 1 :]]
        from tubegrab.ytdlp_entry import main as yt_dlp_main

        return yt_dlp_main()
    if "--cli" in args:
        sys.argv = [sys.argv[0], *[item for item in args if item != "--cli"]]
        from tubegrab.cli import main as cli_main

        return cli_main()
    from tubegrab.gui import main as gui_main

    return gui_main()


if __name__ == "__main__":
    raise SystemExit(main())
