"""Matrix Clip command line. Input from stdin, web share link or a local file."""

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from http.client import HTTPException
from pathlib import Path
from uuid import uuid4

from source import ClipError, domain, extract, fetch, plain


def run(*args):
    proc = subprocess.run(args, check=False, capture_output=True, timeout=1800)
    if proc.returncode:
        raise ClipError("媒体处理失败，请确认文件完好并含所需的音轨或视频轨。")
    return proc.stdout


def convert(src, root, audio=False):
    for binary in ("ffmpeg", "ffprobe"):
        if not shutil.which(binary):
            raise ClipError("请先安装 FFmpeg，确保 ffmpeg 和 ffprobe 都在 PATH。")
    streams = json.loads(
        run("ffprobe", "-v", "error", "-protocol_whitelist", "file", "-show_streams", "-of", "json", src)
    )["streams"]
    codecs = {
        s["codec_type"]: s.get("codec_name")
        for s in streams
        if not s.get("disposition", {}).get("attached_pic")
    }
    args = ["ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "file", "-i", src]
    if audio:
        if "audio" not in codecs:
            raise ClipError("没有可转写的音轨。")
        out = root / "speech.wav"
        run(*args, "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", out)
    else:
        if "video" not in codecs:
            raise ClipError("未找到视频轨。")
        out = root / "output.mp4"
        v = (
            ["-c:v", "copy"]
            if codecs["video"] in ("h264", "hevc")
            else ["-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p"]
        )
        run(
            *args,
            "-map",
            "0:V:0",
            "-map",
            "0:a:0?",
            *v,
            "-c:a",
            "copy" if codecs.get("audio") == "aac" else "aac",
            "-movflags",
            "+faststart",
            out,
        )
    return out


def transcribe(wav, language):
    try:
        if platform.system() == "Darwin" and platform.machine() == "arm64":
            import mlx_whisper

            result = mlx_whisper.transcribe(
                str(wav),
                language=language,
                verbose=None,
                path_or_hf_repo="mlx-community/whisper-large-v3-turbo",
            )
            return result["text"].strip()
        from faster_whisper import WhisperModel

        model = WhisperModel("small", device="cpu", compute_type="int8")
        segments, _ = model.transcribe(str(wav), language=language, vad_filter=True)
        return "\n".join(s.text.strip() for s in segments).strip()
    except ImportError:
        raise ClipError("无可用字幕，请安装 requirements-asr.txt 中的本地语音依赖。") from None
    except Exception:
        raise ClipError("本地转写失败，请检查模型是否下载成功、可用内存和语言设置。") from None


def channels(url, root):
    binary = os.environ.get("MATRIX_CLIP_SPH") or shutil.which("sph")
    if not binary:
        raise ClipError("微信视频号需单独安装并授权 sph，或提供本地视频。")
    subprocess.run([binary, url, "--out", str(root)], timeout=240, capture_output=True, check=True)
    files = list(root.rglob("video.mp4"))
    if not files:
        raise ClipError("未收到视频号媒体文件，请检查个人授权。")
    return files[0]


def process(args, root):
    mode = args.mode
    text = ""
    if args.file:
        path = args.file.expanduser().resolve(strict=True)
        if path.suffix.lower() in (".vtt", ".srt") and mode == "text":
            text = plain(path.read_text(encoding="utf-8-sig", errors="replace"))
            if not text:
                raise ClipError("字幕文件没有可读取的字幕行。")
    else:
        url = extract(args.link or sys.stdin.read())
        if domain(url, "weixin.qq.com") and any(i in url for i in ("sph/", "channels.", "finder")):
            path = channels(url, root)
        else:
            langs = (args.language,) if args.language else ("zh", "en")
            text, path = fetch(url, root, mode, languages=langs, browser=args.browser)
    if mode == "video":
        return convert(path, root), "video"
    method = "subtitles"
    if not text and not args.language and shutil.which("ffmpeg"):
        # Text-based captions embedded in the media (e.g. mov_text in an MP4).
        try:
            raw = run(
                "ffmpeg",
                "-nostdin",
                "-v",
                "error",
                "-protocol_whitelist",
                "file",
                "-i",
                path,
                "-map",
                "0:s:0",
                "-f",
                "srt",
                "pipe:1",
            )
            text = plain(raw.decode("utf-8-sig", errors="replace"))
        except ClipError:
            pass
    if not text:
        method = "whisper"
        text = transcribe(convert(path, root, audio=True), args.language)
    if not text:
        raise ClipError("未识别到语音，请确认音轨里有清晰的人声。")
    out = root / "transcript.txt"
    out.write_text(text + "\n", encoding="utf-8")
    return out, method


def main():
    parser = argparse.ArgumentParser(description="家叶视频助手 · 提取纯文本或下载 MP4")
    parser.add_argument("mode", choices=["text", "video"])
    group = parser.add_mutually_exclusive_group()
    group.add_argument("link", nargs="?", help="分享链接或整段文案，省略时从标准输入读取")
    group.add_argument("--file", type=Path, help="本地媒体、SRT 或 WebVTT")
    parser.add_argument("--out", type=Path, default=Path.cwd(), help="输出文件夹")
    parser.add_argument("--language", help="指定语言，例如 zh、en、ja")
    parser.add_argument(
        "--browser",
        choices=["chrome", "safari", "firefox", "edge"],
        help="仅在获准时从指定浏览器读取本机登录态",
    )
    args = parser.parse_args()
    try:
        with tempfile.TemporaryDirectory(prefix="matrix-clip-") as temp:
            src, method = process(args, Path(temp))
            folder = args.out.expanduser().resolve()
            folder.mkdir(parents=True, exist_ok=True)
            name = datetime.now().strftime("clip-%Y%m%d-%H%M%S-") + uuid4().hex[:6]
            dest = folder / (name + src.suffix)
            with dest.open("xb") as output:
                try:
                    with src.open("rb") as file:
                        shutil.copyfileobj(file, output)
                except BaseException:
                    output.close()
                    dest.unlink(missing_ok=True)
                    raise
            print(
                json.dumps(
                    {"path": str(dest), "method": method, "bytes": dest.stat().st_size},
                    ensure_ascii=False,
                )
            )
    except (ClipError, OSError, HTTPException, subprocess.SubprocessError) as exc:
        print(
            str(exc) if isinstance(exc, ClipError) else "处理失败，请检查文件、授权、磁盘和网络。",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
