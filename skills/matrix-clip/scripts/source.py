"""Public share links and plain subtitles. No external transcription service."""

import html
import json
import re
import shutil
import urllib.request
from http.client import HTTPException
from pathlib import Path
from urllib.parse import urlsplit

MOBILE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_2 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Mobile/15E148 Safari/604.1"
)
DESKTOP = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class ClipError(Exception):
    pass


def extract(raw):
    match = re.search(r"""https?://[^\s<>"'，。；！）、】》“”「」【（\u4e00-\u9fff]+""", raw, re.I)
    url = match[0].rstrip(".,;:!?)]") if match else ""
    try:
        parts = urlsplit(url)
        if parts.hostname and parts.username is None and parts.password is None and parts.port != 0:
            return url
    except ValueError:
        pass
    raise ClipError("没有找到有效链接，请复制含 http 或 https 的分享文案。")


def domain(url, *names):
    host = urlsplit(url).hostname or ""
    return any(host == name or host.endswith("." + name) for name in names)


def plain(raw):
    """Keep repetitions in separate sentences. Remove rolling caption overlap only."""
    lines = []
    previous = []
    raw = raw.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    for block in re.split(r"\n[ \t]*\n", raw):
        rows = block.strip().splitlines()
        if not rows or rows[0].startswith(("NOTE", "STYLE", "REGION")):
            continue
        start = next((i for i, s in enumerate(rows) if "-->" in s), None)
        if start is None:
            continue
        cue = [html.unescape(re.sub(r"<[^>]+>|\{\\[^}]+\}", "", s)).strip() for s in rows[start + 1 :]]
        cue = [s for s in cue if s]
        overlap = 0
        for count in range(min(len(previous), len(cue)), 0, -1):
            if previous[-count:] == cue[:count]:
                overlap = count
                break
        lines.extend(cue[overlap:])
        previous = cue
    return "\n".join(lines).strip()


def request(url, headers):
    if urlsplit(url).scheme not in ("https", "http"):
        raise ClipError("仅接受网页或视频链接。")
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=25)


def state(page, name):
    match = re.search(r"window\." + name + r"\s*=\s*(\{.*?\})\s*;?\s*</script>", page, re.S)
    if not match:
        return {}
    return json.loads(re.sub(r":\s*undefined(?=\s*[,}])", ":null", match[1]))


def public_share(url):
    dy = domain(url, "douyin.com", "iesdouyin.com")
    xhs = domain(url, "xiaohongshu.com", "xhslink.com")
    if not (dy or xhs):
        return None
    headers = {"User-Agent": MOBILE if dy else DESKTOP, "Accept-Language": "zh-CN,zh;q=0.9"}

    def page(link):
        with request(link, headers) as reply:
            return reply.geturl(), reply.read(6000000).decode("utf-8", "replace")

    if dy:
        if domain(url, "v.douyin.com"):
            url, _ = page(url)
        vid = re.search(r"(?:/video/|modal_id=)(\d+)", url)
        if vid:
            url = "https://www.iesdouyin.com/share/video/" + vid[1] + "/"
        _, body = page(url)
        for data in state(body, "_ROUTER_DATA").get("loaderData", {}).values():
            items = (data.get("videoInfoRes") or {}).get("item_list") if isinstance(data, dict) else None
            if items:
                media = ((items[0].get("video") or {}).get("play_addr") or {}).get("url_list")
                if media:
                    return media[0], dict(headers, Referer="https://www.douyin.com/")
    else:
        _, body = page(url)
        notes = state(body, "__INITIAL_STATE__").get("note", {}).get("noteDetailMap", {})
        for obj in notes.values():
            note = obj.get("note") or {}
            if note.get("type") == "normal":
                raise ClipError("这是图文笔记，请复制视频笔记的链接。")
            stream = ((note.get("video") or {}).get("media") or {}).get("stream") or {}
            for codec in ("h264", "h265"):
                for track in stream.get(codec, []):
                    if track.get("masterUrl"):
                        return track["masterUrl"], dict(headers, Referer="https://www.xiaohongshu.com/")
    return None


def direct_download(url, path):
    try:
        media = public_share(url)
        if not media:
            return False
        with request(*media) as response:
            if response.headers.get_content_type().startswith(("text/", "application/json")):
                return False
            with path.open("wb") as out:
                shutil.copyfileobj(response, out, 256 * 1024)
        if path.stat().st_size:
            return True
    except ClipError:
        raise
    except (OSError, HTTPException, ValueError, AttributeError, TypeError, KeyError, IndexError):
        pass
    path.unlink(missing_ok=True)
    return False


def captions(info, ydl, languages):
    for lang in languages:
        for group in ("subtitles", "automatic_captions"):
            tracks = info.get(group) or {}
            keys = [k for k in tracks if k.lower() == lang or k.lower().startswith(lang + "-")]
            for key in sorted(keys, key=len)[:3]:
                for item in sorted(tracks[key], key=lambda x: x.get("ext") not in ("vtt", "srt")):
                    if item.get("ext") not in ("vtt", "srt", "json3", "json"):
                        continue
                    try:
                        raw = item.get("data")
                        if not raw:
                            with ydl.urlopen(item["url"]) as reply:
                                raw = reply.read(8_000_001)
                            if len(raw) > 8_000_000:
                                continue
                            raw = raw.decode("utf-8-sig")
                        if item.get("ext") == "json":
                            text = "\n".join(row["content"] for row in json.loads(raw)["body"]).strip()
                        elif item.get("ext") == "json3":
                            text = "\n".join(
                                "".join(seg.get("utf8", "") for seg in row.get("segs", [])).strip()
                                for row in json.loads(raw)["events"]
                                if row.get("segs")
                            ).strip()
                        else:
                            text = plain(raw)
                        if text:
                            return text
                    except Exception:
                        continue
    return ""


class Silent:
    def debug(self, message):
        pass

    info = warning = error = debug


def fetch(url, root, mode, languages=("zh", "en"), browser=None):
    """Return (plain text, None) or ('', path). No remote transcription."""
    if urlsplit(url).path.lower().endswith((".srt", ".vtt")):
        if mode != "text":
            raise ClipError("该链接是字幕文件，请提供视频地址。")
        with request(url, {"User-Agent": DESKTOP}) as reply:
            raw = reply.read(8_000_001)
        if len(raw) > 8_000_000:
            raise ClipError("字幕过大，请先保存到本地再使用 --file 处理。")
        text = plain(raw.decode("utf-8-sig", errors="replace"))
        if not text:
            raise ClipError("链接中没有可读取的字幕。")
        return text, None
    path = root / "share.mp4"
    if direct_download(url, path):
        return "", path
    try:
        import yt_dlp
    except ImportError:
        raise ClipError("请先安装 requirements.txt 中的 yt-dlp。")
    fmt = "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b"
    if mode == "text":
        fmt = "ba/b"
    opts = dict(
        noplaylist=True,
        playlistend=1,
        quiet=True,
        logger=Silent(),
        socket_timeout=25,
        retries=2,
        fragment_retries=2,
        format=fmt,
        outtmpl=str(root / "media.%(ext)s"),
    )
    if browser:
        opts["cookiesfrombrowser"] = (browser,)
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            # Obtain metadata before choosing a format so a subtitle-only request can succeed.
            info = ydl.extract_info(url, download=False, process=False)
            for _ in range(6):
                if info.get("_type") not in ("url", "url_transparent"):
                    break
                info = ydl.extract_info(
                    info["url"], ie_key=info.get("ie_key"), download=False, process=False
                )
            else:
                raise ClipError("链接重定向过多，请使用完整视频链接。")
            if info.get("_type") in ("playlist", "multi_video"):
                raise ClipError("请复制单条视频的链接。")
            if info.get("is_live"):
                raise ClipError("暂不支持正在直播的内容。")
            if mode == "text":
                result = captions(info, ydl, languages)
                if result:
                    return result, None
            result = ydl.process_ie_result(info, download=True)
            path = Path(result.get("filepath") or ydl.prepare_filename(result))
            if path.is_file() and path.stat().st_size:
                return "", path
    except ClipError:
        raise
    except Exception as exc:
        if "sign in" in str(exc).lower() or "cookie" in str(exc).lower():
            raise ClipError("平台要求登录或验证，请更换公开链接，或在电脑上使用自己的授权。") from None
        raise ClipError("解析失败，请检查链接、网络和平台访问权限，或更新 yt-dlp 后重试。") from None
    raise ClipError("未获得可用的媒体文件。")
