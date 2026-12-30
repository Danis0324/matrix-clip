"""WL resolver. Only canonical platform URLs leave the service."""

import hmac
import json
import os
import re
import threading
import time
from collections import Counter
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlsplit

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_2 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.2 Mobile/15E148 Safari/604.1"
)
DY = {
    "v.douyin.com",
    "www.douyin.com",
    "douyin.com",
    "www.iesdouyin.com",
    "iesdouyin.com",
    "m.douyin.com",
}
lock = threading.Lock()
slots = threading.BoundedSemaphore(4)
calls = Counter()
minute = 0


class Unavailable(Exception):
    pass


def permitted(ip):
    global minute
    with lock:
        now = int(time.monotonic() // 60)
        if now != minute:
            calls.clear()
            minute = now
        if calls[ip] >= 6 or calls["total"] >= 30:
            return False
        calls[ip] += 1
        calls["total"] += 1
        return True


def identify(url):
    u = urlsplit(url)
    if (
        u.scheme not in ("https", "http")
        or u.username is not None
        or u.port is not None
    ):
        raise ValueError
    params = parse_qs(u.query)
    if u.hostname in ("weixin.qq.com", "channels.weixin.qq.com"):
        code = (
            params.get("id", [""])[0]
            if u.path == "/finder-preview/pages/sph"
            else u.path.removeprefix("/sph/").strip("/")
        )
        if re.fullmatch("[A-Za-z0-9_-]{6,64}", code):
            return "wx", code
    if u.hostname == "v.douyin.com" and re.fullmatch(r"/[A-Za-z0-9_-]{4,40}/?", u.path):
        return "short", u.path.strip("/")
    if u.hostname in DY:
        match = re.fullmatch(r"/(?:share/)?(?:video|note)/([0-9]{10,22})/?", u.path)
        if match:
            return "dy", match[1]
        for key in ("modal_id", "aweme_id", "item_id"):
            if re.fullmatch("[0-9]{10,22}", params.get(key, [""])[0]):
                return "dy", params[key][0]
    raise ValueError


def douyin(kind, code):
    with httpx.Client(
        headers={"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"},
        timeout=9,
        follow_redirects=False,
    ) as client:
        if kind == "short":
            short = "https://v.douyin.com/" + code + "/"
            with client.stream("GET", short) as r:
                if not r.is_redirect:
                    raise Unavailable
                kind, code = identify(urljoin(short, r.headers["location"]))
                if kind != "dy":
                    raise Unavailable
        r = client.get("https://www.iesdouyin.com/share/video/" + code + "/")
        r.raise_for_status()
        m = re.search(r"window\._ROUTER_DATA\s*=\s*", r.text)
        if m:
            state, _ = json.JSONDecoder().raw_decode(r.text[m.end() :])
            for page in state.get("loaderData", {}).values():
                if not isinstance(page, dict):
                    continue
                items = (page.get("videoInfoRes") or {}).get("item_list") or []
                if items:
                    for url in (
                        items[0]
                        .get("video", {})
                        .get("play_addr", {})
                        .get("url_list", [])
                    ):
                        p = urlsplit(url)
                        if (
                            p.scheme == "https"
                            and p.hostname
                            and p.hostname.endswith(
                                (
                                    ".snssdk.com",
                                    ".douyin.com",
                                    ".douyinvod.com",
                                    ".bytecdn.cn",
                                    ".bytedance.com",
                                )
                            )
                        ):
                            return url
    raise Unavailable


def reply(**fields):
    return JSONResponse(
        fields, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}
    )


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/v1/resolve")
def lookup(request: Request, payload: dict):
    try:
        path = os.getenv("WL_KEY_FILE", "/run/secrets/wl_key")
        if os.getenv("WL_PUBLIC") != "yes":
            try:
                expected = Path(path).read_text().strip()
            except OSError:
                return reply(error="服务尚未启用。")
            if len(expected) < 20 or not hmac.compare_digest(
                request.headers.get("authorization", "").encode(),
                ("Bearer " + expected).encode(),
            ):
                return reply(error="邀请码无效。")
        if not permitted(request.client.host):
            return reply(error="请求频繁，请稍后再试。")
        raw = payload.get("url")
        if not isinstance(raw, str) or len(raw) > 4096:
            raise ValueError
        kind, code = identify(raw)
        if kind == "wx":
            return reply(
                action="personal_login",
                error="请在自己的 iPhone 上使用元宝，服务器不代登录。",
            )
        if not slots.acquire(False):
            return reply(error="服务繁忙，请稍后重试。")
        try:
            return reply(media=douyin(kind, code), referer="https://www.douyin.com/")
        finally:
            slots.release()
    except ValueError:
        return reply(error="请复制单条抖音分享链接。")
    except Exception:
        return reply(error="平台未返回播放地址，请检查链接、网络和平台权限。")
