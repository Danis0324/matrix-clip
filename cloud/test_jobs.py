import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app
import httpx
import jobs
from fastapi.testclient import TestClient


class Tests(unittest.TestCase):
    def setUp(self):
        app.calls.clear()
        self.client = TestClient(jobs.app)
        self.addCleanup(self.client.close)
        self.enterContext(patch.dict(os.environ, WL_PUBLIC="yes"))
        self.url = "https://v.douyin.com/example/"
        self.body = {"url": self.url, "mode": "video"}

    def test_reject(self):
        with patch.object(jobs.pool, "submit") as queue:
            for bad in ["https://weixin.qq.com/sph/example", "https://example.com", 42]:
                res = self.client.post("/v2/start", json=dict(self.body, url=bad))
                self.assertIn("error", res.json())
            self.assertIn(
                "error",
                self.client.post("/v2/start", json=dict(self.body, mode="bad")).json(),
            )
            with patch.dict(os.environ, WL_PUBLIC="no", WL_KEY_FILE="absent"):
                self.assertIn(
                    "error", self.client.post("/v2/start", json=self.body).json()
                )
            queue.assert_not_called()

    def test_job(self):
        blob = b"\0\0\0 ftyp" + b"x" * 2048
        with (
            patch.object(jobs.pool, "submit", side_effect=lambda fn, *args: fn(*args)),
            patch.object(jobs, "douyin", return_value="unused"),
            patch.object(
                jobs, "fetch", side_effect=lambda url, path: path.write_bytes(blob)
            ),
            patch.object(jobs, "transcribe", return_value="你好") as speech,
        ):
            for mode in ["video", "text"]:
                data = self.client.post(
                    "/v2/start", json=dict(self.body, mode=mode)
                ).json()
                token = data["id"]
                meta = self.client.get("/v2/status/" + token).json()
                self.assertEqual(meta["state"], "ready")
                response = self.client.get("/v2/video/" + token + ".mp4")
                if mode == "text":
                    self.assertEqual(meta["text"], "你好")
                    self.assertIn("error", response.json())
                    self.assertFalse(speech.call_args.args[0].exists())
                else:
                    speech.assert_not_called()
                    self.assertEqual(response.content, blob)
                    file = jobs.records[token][2]
                with patch.object(jobs.time, "monotonic", return_value=10**12):
                    jobs.expire()
                self.assertFalse(file.exists())
                self.assertEqual(
                    self.client.get("/v2/status/" + token).json()["state"], "error"
                )

    def test_bad_media(self):
        real_client = httpx.Client
        for response in (
            httpx.Response(302, headers={"location": "https://127.0.0.1/"}),
            httpx.Response(200, content=b"<html>" + b"x" * 2048),
            httpx.Response(200, headers={"content-length": str(jobs.MAX_SIZE + 1)}),
        ):

            def handle(req, response=response):
                self.assertEqual(req.url.host, "test.douyinvod.com")
                return response

            with (
                patch.object(
                    jobs.httpx,
                    "Client",
                    return_value=real_client(transport=httpx.MockTransport(handle)),
                ),
                tempfile.TemporaryDirectory() as folder,
                self.assertRaises(jobs.Issue),
            ):
                jobs.fetch("https://test.douyinvod.com/a", Path(folder) / "movie")
        for bad in [
            "http://x.douyinvod.com/",
            "https://x.douyinvod.com:444/",
            "https://x.douyinvod.com.evil.example/",
        ]:
            with self.assertRaises(jobs.Issue):
                jobs.fetch(bad, None)

    def test_shortcut_source(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "test.cherri"
            subprocess.run(
                [
                    sys.executable,
                    str(Path(__file__).with_name("client.py")),
                    "example.com",
                    "--output",
                    str(out),
                ],
                check=True,
            )
            source = out.read_text()
            self.assertIn("#define color blue", source)
            branch = source.split("const viaCloud = ")[1].split("const short =")[0]
            self.assertNotIn("transcribeText", branch)
            self.assertNotIn("selectPhotos", branch)
            self.assertIn("savePhoto(movie)", branch)
            self.assertIn("setClipboard(plain, true)", branch)
            self.assertEqual(
                re.findall(r"https://([^/]+)/wl-video/v2/", branch), ["example.com"] * 3
            )
            self.assertIn(r"https?\\://", source)
