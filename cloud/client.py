"""Build a Cherri source with an HTTPS host. The invitation is supplied only on-device."""

import argparse
import ipaddress
import re
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument("host")
p.add_argument("--invite", action="store_true")
p.add_argument("--output", type=Path, default=Path("WLCloud.cherri"))
args = p.parse_args()
try:
    ipaddress.IPv4Address(args.host)
except ValueError:
    if not re.fullmatch(r"(?:[A-Za-z0-9-]{1,63}\.)+[A-Za-z]{2,63}", args.host):
        p.error("expected a hostname, without scheme, port or path")

original = (Path(__file__).resolve().parents[1] / "iphone/Personal.cherri").read_text()
code = r"""
const viaCloud = matchText('(?i)^https?://(?:[a-z0-9-]+\.)*(?:ies)?douyin\.com(?:/|$)', "{@link}")
if viaCloud {
INVITATION
    const answer = jsonRequest("https://SERVER/wl-video/v2/start","POST",{"url":"{@link}","mode":"{@mode}"}HEADERS)
    const data = getDictionary(answer)
    const job = getValue(data, "id")
    if !job {
        const issue = getValue(data, "error")
        alert("{issue}", "WL视频内容助手")
        stop()
    }
    if @mode == "video" {
        showNotification("正在获取抖音视频，请稍候", "WL视频内容助手")
    } else {
        showNotification("正在云端转写，完成后自动复制文字", "WL视频内容助手")
    }
    repeat attempt for 90 {
        wait(2)
        const check = downloadURL("https://SERVER/wl-video/v2/status/{job}")
        const statusData = getDictionary(check)
        const phase = getValue(statusData, "state")
        const phaseText = text("{phase}")
        if phaseText == "ready" {
            if @mode == "video" {
                const movie = downloadURL("https://SERVER/wl-video/v2/video/{job}.mp4")
                savePhoto(movie)
                showNotification("视频已保存到相册", "WL视频内容助手")
            } else {
                const words = getValue(statusData, "text")
                const plain = text("{words}")
                if plain {
                    setClipboard(plain, true)
                    show("{plain}")
                } else {
                    alert("服务器没有返回文字，请重试。", "WL视频内容助手")
                }
            }
            stop()
        }
        if phaseText == "error" {
            const reason = getValue(statusData, "error")
            alert("{reason}", "WL视频内容助手")
            stop()
        }
    }
    alert("已等待三分钟，任务尚未完成。请稍后重试。", "WL视频内容助手")
    stop()
}
"""
question = '#question invite "请输入服务邀请码，请勿转发配置后的快捷指令。" ""\n    const access = text(invite)'
code = (
    code.replace("SERVER", args.host)
    .replace("INVITATION", question if args.invite else "")
    .replace("HEADERS", ',{"Authorization":"Bearer {access}"}' if args.invite else "")
)
original = original.replace("#define color teal", "#define color blue")
original = original.replace(
    "const shareText = getText(clipboard)",
    r"""const pasted = getText(clipboard)
const shareText = replaceText('(?i)https?\\://', "https://", pasted, true, true)""",
)
args.output.write_text(original.replace("const short =", code + "\nconst short ="))
