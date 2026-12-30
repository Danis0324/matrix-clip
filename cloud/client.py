"""Build a Cherri source with an HTTPS host. The invitation is supplied only on-device."""

from pathlib import Path
import argparse, re, ipaddress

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

original = (
    Path(__file__).resolve().parents[1] / "iphone/Personal.cherri"
).read_text()
code = r"""
const viaCloud = matchText('(?i)(^|\.)(?:(?:ies)?douyin\.com)$', "{originalHost}")
if viaCloud {
INVITATION
    const answer = jsonRequest("https://SERVER/wl-video/v1/resolve","POST",{"url":"{@link}"}HEADERS)
    const data = getDictionary(answer)
    const resource = getValue(data, "media")
    if resource {
        const ref = getValue(data, "referer")
        const movie = downloadURL("{resource}", {"Referer":"{ref}","User-Agent":"Mozilla/5.0 (iPhone; CPU iPhone OS 17_2 like Mac OS X) AppleWebKit/605.1.15 Version/17.2 Mobile/15E148 Safari/604.1"})
        const fileMP4 = setName(movie, "WL.mp4")
        if @mode == "video" {
            savePhoto(fileMP4)
            showNotification("视频已保存到相册", "WL视频内容助手")
        } else {
            const recording = encodeAudio(fileMP4)
            const words = transcribeText(recording)
            if words {
                setClipboard(words, true)
                show("{words}")
            } else {
                alert("没有识别到人声，请检查系统语音识别权限。","WL视频内容助手")
            }
        }
    } else {
        const issue = getValue(data, "error")
        alert("{issue}", "WL视频内容助手")
    }
    stop()
}
"""
question = '#question invite "请输入服务邀请码，请勿转发配置后的快捷指令。" ""\n    const access = text(invite)'
code = (
    code.replace("SERVER", args.host)
    .replace("INVITATION", question if args.invite else "")
    .replace("HEADERS", ',{"Authorization":"Bearer {access}"}' if args.invite else "")
)
args.output.write_text(original.replace("const short =", code + "\nconst short ="))
