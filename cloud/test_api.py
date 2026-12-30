import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
import app


class Tests(unittest.TestCase):
    def setUp(self):
        app.calls.clear()
        self.c = TestClient(app.app)
        self.addCleanup(self.c.close)

    def test_canonical(self):
        for url, kind in [
            ("https://www.douyin.com/video/1234567890123456789", "dy"),
            ("https://v.douyin.com/example/", "short"),
            (
                "https://channels.weixin.qq.com/finder-preview/pages/sph?id=example",
                "wx",
            ),
            ("https://weixin.qq.com/sph/example", "wx"),
        ]:
            self.assertEqual(app.identify(url)[0], kind)
        for bad in [
            "https://127.0.0.1/",
            "http://evil.example/",
            "https://v.douyin.com.evil.example/abcd/",
            "https://v.douyin.com:8888/abcd/",
            "file:///test",
            "https://v.douyin.com/a/b",
        ]:
            with self.assertRaises(ValueError):
                app.identify(bad)

    def test_key(self):
        with tempfile.TemporaryDirectory() as d:
            key = Path(d) / "key"
            with (
                patch.dict(os.environ, WL_KEY_FILE=str(key), WL_PUBLIC="no"),
                patch.object(app, "douyin", return_value="mock") as fetch,
            ):

                def call(headers=None):
                    return self.c.post(
                        "/v1/resolve",
                        json={"url": "https://v.douyin.com/example/"},
                        headers=headers,
                    ).json()

                self.assertIn("error", call())
                key.write_text("x" * 32)
                self.assertIn("error", call())
                fetch.assert_not_called()
                self.assertEqual(
                    call({"Authorization": "Bearer " + "x" * 32})["media"], "mock"
                )

    def test_limit(self):
        with (
            patch.dict(os.environ, WL_PUBLIC="yes"),
            patch.object(app, "douyin", side_effect=RuntimeError("private")),
            patch.object(app.time, "monotonic", return_value=1000),
        ):
            for _ in range(7):
                r = self.c.post(
                    "/v1/resolve", json={"url": "https://v.douyin.com/example/"}
                )
                self.assertNotIn("private", r.text)
            self.assertIn("频繁", r.json()["error"])

    def test_no_shared_session(self):
        with (
            patch.dict(os.environ, WL_PUBLIC="yes", SPH_COOKIE_FILE="/unused"),
            patch.object(app.httpx, "Client") as network,
        ):
            result = self.c.post(
                "/v1/resolve", json={"url": "https://weixin.qq.com/sph/example"}
            )
            self.assertEqual(result.json()["action"], "personal_login")
            self.assertNotIn("media", result.json())
            network.assert_not_called()
