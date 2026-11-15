from __future__ import annotations

import ssl
import urllib.error
from pathlib import Path

from tubegrab import deps


class FakeResponse:
    def __init__(self, body: bytes = b"") -> None:
        self.body = body
        self.headers = {"Content-Length": str(len(body))}

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, size: int = -1) -> bytes:
        chunk, self.body = self.body[:size], self.body[size:]
        return chunk


def test_ssl_contexts_include_a_fallback():
    contexts = deps._ssl_contexts()
    assert contexts
    assert all(isinstance(context, ssl.SSLContext) for context in contexts)


def test_open_url_retries_after_certificate_error(monkeypatch):
    calls = []
    response = FakeResponse(b"ok")

    def fake_urlopen(request, timeout, context):
        calls.append(context)
        if len(calls) == 1:
            raise urllib.error.URLError(
                ssl.SSLCertVerificationError("certificate verify failed")
            )
        return response

    monkeypatch.setattr(deps.urllib.request, "urlopen", fake_urlopen)
    result = deps._open_url("https://example.com", 5)
    assert result is response
    assert len(calls) == 2


def test_latest_ytdlp_version_uses_the_github_api(monkeypatch):
    class JsonResponse(FakeResponse):
        def read(self, size: int = -1) -> bytes:
            return b'{"tag_name": "2026.10.26"}'

    monkeypatch.setattr(deps, "_open_url", lambda *_args, **_kwargs: JsonResponse())
    assert deps.latest_ytdlp_version() == "2026.10.26"


def test_download_file_writes_content_and_reports_progress(monkeypatch, tmp_path):
    monkeypatch.setattr(
        deps, "_open_url", lambda *_args, **_kwargs: FakeResponse(b"hello")
    )
    seen = []
    destination = tmp_path / "file.bin"
    deps.download_file("https://example.com/file.bin", destination, on_progress=lambda done, total: seen.append((done, total)))
    assert destination == Path(destination)
    assert destination.read_bytes() == b"hello"
    assert seen[-1] == (5, 5)
