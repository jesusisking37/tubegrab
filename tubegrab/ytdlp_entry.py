from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    from yt_dlp import main as yt_dlp_main

    args = list(sys.argv[1:] if argv is None else argv)
    try:
        result = yt_dlp_main(args)
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 0
    return int(result or 0)
