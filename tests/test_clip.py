import json
import subprocess
import sys
import tempfile
import threading
import unittest
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/matrix-clip/scripts"
sys.path.insert(0, str(SCRIPTS))
import source  # noqa: E402

SRT = """1
00:00:00,000 --> 00:00:00,300
<i>你好</i> &amp; Hello

2
00:00:00,300 --> 00:00:00,600
2026

3
00:00:00,600 --> 00:00:00,900
你好 &amp; Hello
"""


class ClipTests(unittest.TestCase):
    def test_share(self):
        self.assertEqual(
            source.extract("复制 https://v.douyin.com/abc/。打开抖音"), "https://v.douyin.com/abc/"
        )
        self.assertEqual(
            source.extract("https://xhslink.com/a?x=1&y=2 分享 https://example.org"),
            "https://xhslink.com/a?x=1&y=2",
        )
        for bad in ("无链接", "file:///tmp/video", "http://u:p@host", "https://"):
            with self.assertRaises(source.ClipError):
                source.extract(bad)
        self.assertFalse(source.domain("https://evildouyin.com/", "douyin.com"))

    def test_srt(self):
        self.assertEqual(source.plain(SRT), "你好 & Hello\n2026\n你好 & Hello")

    def test_rolling(self):
        vtt = "WEBVTT\n\n00:01.000 --> 00:02.000\n一\n二\n\n00:02.000 --> 00:03.000\n二\n三\n"
        self.assertEqual(source.plain(vtt), "一\n二\n三")

    def test_languages(self):
        info = {
            "automatic_captions": {"zh-Hans": [{"ext": "vtt", "data": SRT}]},
            "subtitles": {"en": [{"ext": "srt", "data": SRT.replace("你好", "Hi")}]},
        }
        self.assertTrue(source.captions(info, None, ["zh", "en"]).startswith("你好"))
        self.assertTrue(source.captions(info, None, ["en"]).startswith("Hi"))

    def test_public_share(self):
        with patch.object(source, "request") as req:
            reply = req.return_value.__enter__.return_value
            media = "https://cdn.example.org/video.mp4"
            item = {"video": {"play_addr": {"url_list": [media]}}}
            data = {"loaderData": {"page": {"videoInfoRes": {"item_list": [item]}}}}
            reply.read.return_value = ("window._ROUTER_DATA = " + json.dumps(data) + "</script>").encode()
            self.assertEqual(source.public_share("https://www.douyin.com/video/123")[0], media)
            note = {"video": {"media": {"stream": {"h264": [{"masterUrl": media}]}}}}
            state = {"note": {"noteDetailMap": {"test": {"note": note}}}}
            reply.read.return_value = (
                "window.__INITIAL_STATE__=" + json.dumps(state) + ";</script>"
            ).encode()
            self.assertEqual(source.public_share("https://xhslink.com/test")[0], media)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "cc.srt").write_text(SRT, encoding="utf-8")
            subprocess.run(
                [
                    "ffmpeg",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=c=teal:s=160x120:d=1",
                    "-i",
                    str(root / "cc.srt"),
                    "-c:v",
                    "libx264",
                    "-c:s",
                    "mov_text",
                    str(root / "demo.mp4"),
                ],
                check=True,
            )
            server = ThreadingHTTPServer(
                ("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=tmp)
            )
            self.addCleanup(server.server_close)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            self.addCleanup(server.shutdown)
            url = f"http://127.0.0.1:{server.server_port}"

            def call(mode, link):
                result = subprocess.run(
                    [sys.executable, str(SCRIPTS / "clip.py"), mode, "--out", str(root / "out")],
                    input="试试 " + url + link + "。",
                    check=True,
                    text=True,
                    capture_output=True,
                )
                return Path(json.loads(result.stdout)["path"])

            txt = call("text", "/demo.mp4")
            self.assertIn("2026", txt.read_text(encoding="utf-8"))
            self.assertEqual(txt.read_bytes(), call("text", "/cc.srt").read_bytes())
            movie = call("video", "/demo.mp4")
            codec = subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-select_streams",
                    "v:0",
                    "-show_entries",
                    "stream=codec_name",
                    "-of",
                    "csv=p=0",
                    str(movie),
                ]
            )
            self.assertEqual(codec.strip(), b"h264")
            self.assertEqual(len(list((root / "out").iterdir())), 3)


if __name__ == "__main__":
    unittest.main()
