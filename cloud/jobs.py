"""Single-process, bounded Douyin jobs. Never accept an arbitrary media URL."""

import asyncio
import hmac
import os
import secrets
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import httpx
from app import UA, douyin, identify, permitted, reply
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse

MAX_SIZE = 100 * 1024**2
HOSTS = (
    ".snssdk.com",
    ".douyin.com",
    ".douyinvod.com",
    ".bytecdn.cn",
    ".bytedance.com",
)
MODEL = Path(os.environ.get("WL_MODEL", "."))
guard = threading.Lock()
slots = threading.BoundedSemaphore(3)
pool = ThreadPoolExecutor(max_workers=1)
storage = tempfile.TemporaryDirectory(prefix="wl-")
records = {}
recognizer = None


class Issue(Exception):
    pass


def fetch(url, path):
    headers = {
        "User-Agent": UA,
        "Referer": "https://www.douyin.com/",
        "Accept-Encoding": "identity",
    }
    deadline = time.monotonic() + 60
    with httpx.Client(headers=headers, timeout=12, follow_redirects=False) as client:
        for _ in range(6):
            p = urlsplit(url)
            if (
                p.scheme != "https"
                or not (p.hostname or "").endswith(HOSTS)
                or p.username is not None
                or p.port not in (None, 443)
                or "\\" in p.netloc
                or httpx.URL(url).host != p.hostname
            ):
                raise Issue("平台返回了不支持的媒体地址，已停止下载。")
            with client.stream("GET", url) as res:
                if res.is_redirect:
                    url = urljoin(url, res.headers["location"])
                    continue
                if res.status_code != 200:
                    raise Issue("抖音未提供完整视频，请重新复制有效的分享链接。")
                if int(res.headers.get("content-length", 0)) > MAX_SIZE:
                    raise Issue("视频超过 100 MB，请选择较短的视频。")
                with path.open("wb") as output:
                    for chunk in res.iter_bytes(65536):
                        if time.monotonic() > deadline:
                            raise Issue("从抖音下载超时，请稍后重试。")
                        if output.tell() + len(chunk) > MAX_SIZE:
                            raise Issue("视频超过 100 MB，请选择较短的视频。")
                        if not output.tell() and chunk[4:8] != b"ftyp":
                            raise Issue("平台返回的内容不是 MP4 视频。")
                        output.write(chunk)
                    if output.tell() < 1024:
                        raise Issue("平台返回的文件不完整。")
                return
    raise Issue("视频地址跳转次数过多。")


def transcribe(path):
    import imageio_ffmpeg
    import numpy as np
    import sherpa_onnx

    global recognizer
    cmd = [
        imageio_ffmpeg.get_ffmpeg_exe(),
        "-nostdin",
        "-v",
        "error",
        "-threads",
        "1",
        "-protocol_whitelist",
        "file",
        "-f",
        "mov",
        "-i",
        str(path),
        "-map",
        "0:a:0",
        "-t",
        "601",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-f",
        "s16le",
        "pipe:1",
    ]
    proc = subprocess.run(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=40, check=False
    )
    if proc.returncode or not proc.stdout:
        raise Issue("文件没有可读取的音轨，无法转写。")
    if len(proc.stdout) > 600 * 32000:
        raise Issue("目前支持转写 10 分钟以内的视频。")
    if recognizer is None:
        recognizer = sherpa_onnx.OfflineRecognizer.from_sense_voice(
            model=str(MODEL / "model.int8.onnx"),
            tokens=str(MODEL / "tokens.txt"),
            num_threads=2,
            use_itn=True,
            language="auto",
        )
    pcm = np.frombuffer(proc.stdout, dtype="<i2")
    parts = []
    while len(pcm):
        cut = len(pcm)
        if cut > 20 * 16000:
            # Split inside the quietest 100 ms window near a phrase boundary.
            windows = pcm[13 * 16000 : 18 * 16000].astype(np.float32).reshape(-1, 1600)
            cut = 13 * 16000 + 1600 * int(np.argmin(np.mean(windows**2, axis=1))) + 800
        stream = recognizer.create_stream()
        stream.accept_waveform(16000, pcm[:cut].astype(np.float32) / 32768)
        recognizer.decode_stream(stream)
        line = stream.result.text.strip()
        if line:
            parts.append(line)
        pcm = pcm[cut:]
    if not parts:
        raise Issue("已读取音轨，但未能转写出文字。")
    return "\n".join(parts)


def run_job(token, kind, code, mode):
    path = Path(storage.name) / (token + ".mp4")
    issue = "未能解析该抖音链接，请确认作品可公开播放。"
    result = None
    try:
        url = douyin(kind, code)
        issue = "从抖音获取文件失败，请稍后重试。"
        fetch(url, path)
        issue = "语音转写服务暂时不可用，请稍后重试。"
        text = transcribe(path) if mode == "text" else ""
        result = {"state": "ready", "text": text}
    except Issue as exc:
        issue = str(exc)
    except Exception as exc:  # noqa: BLE001 - avoid leaking media URLs from worker failures
        print("WL worker:", type(exc).__name__, flush=True)
    finally:
        if result is None or mode != "video":
            path.unlink(missing_ok=True)
        with guard:
            records[token] = (
                time.monotonic() + 300,
                result or {"state": "error", "error": issue},
                path if result and mode == "video" else None,
            )
        slots.release()


def expire():
    with guard:
        for token, (until, _, path) in list(records.items()):
            if until < time.monotonic():
                if path:
                    path.unlink(missing_ok=True)
                del records[token]


async def sweep():
    while True:
        await asyncio.sleep(10)
        expire()


@asynccontextmanager
async def lifespan(app):
    cleanup = asyncio.create_task(sweep())
    try:
        yield
    finally:
        cleanup.cancel()


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


@app.post("/v2/start")
def start(request: Request, payload: dict):
    if os.getenv("WL_PUBLIC") != "yes":
        try:
            secret = (
                Path(os.getenv("WL_KEY_FILE", "/run/secrets/wl_key"))
                .read_text()
                .strip()
            )
        except OSError:
            return reply(error="服务尚未启用。")
        if len(secret) < 20 or not hmac.compare_digest(
            request.headers.get("authorization", "").encode(),
            ("Bearer " + secret).encode(),
        ):
            return reply(error="邀请码无效。")
    if not permitted(request.client.host):
        return reply(error="请求频繁，请稍后再试。")
    try:
        raw = payload.get("url")
        mode = payload.get("mode")
        if not isinstance(raw, str) or len(raw) > 4096 or mode not in ("text", "video"):
            raise ValueError
        kind, code = identify(raw.replace(r"\:", ":"))
        if kind not in ("dy", "short"):
            raise ValueError
    except ValueError:
        return reply(error="请复制一条抖音作品链接。")
    token = secrets.token_hex(24)
    with guard:
        if sum(bool(row[2]) for row in records.values()) >= 10 or not slots.acquire(
            False
        ):
            return reply(error="任务较多，请稍后再试。")
        records[token] = (float("inf"), {"state": "waiting"}, None)
    pool.submit(run_job, token, kind, code, mode)
    return reply(id=token)


@app.get("/v2/status/{token}")
def status(token: str):
    with guard:
        row = records.get(token)
        if row and row[0] > time.monotonic():
            return reply(**row[1])
    return reply(state="error", error="任务已过期，请重新运行。")


@app.get("/v2/video/{token}.mp4")
def video(token: str):
    with guard:
        row = records.get(token)
        if row and row[2] and row[0] > time.monotonic():
            return FileResponse(
                row[2],
                filename="WL.mp4",
                media_type="video/mp4",
                headers={"Cache-Control": "private, no-store"},
            )
    return reply(error="视频已过期，请重新运行。")
