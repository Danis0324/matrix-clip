# WL视频内容助手

复制一条视频分享文案，选 **提取纯文本** 或 **下载视频**。不用手动删掉链接前后的文字。

[**下载 iPhone 直连版**](https://raw.githubusercontent.com/Danis0324/matrix-clip/main/iphone/WL%E8%A7%86%E9%A2%91%E5%86%85%E5%AE%B9%E5%8A%A9%E6%89%8B.shortcut)　·　[**下载 Agent Skill**](https://github.com/Danis0324/matrix-clip/releases/latest/download/matrix-clip.zip)　·　[版本与校验值](https://github.com/Danis0324/matrix-clip/releases/latest)

## iPhone 云端试验版 · 抖音链接推荐使用蓝色版

[下载 WL-Cloud-iPhone.zip](https://github.com/Danis0324/matrix-clip/releases/download/v0.5.0-beta.1/WL-Cloud-iPhone.zip) · [个人账号操作说明](iphone/Personal.md)

在 iPhone「文件」中解压，打开「WL视频内容助手.shortcut」。添加后在「轻点两下」重新选中蓝色版本，避免继续运行旧版。复制分享文案，轻点两下手机背面，选择提取纯文本或下载视频。首次请允许读取剪贴板、连接服务器和保存照片。

首条链接是抖音时，手机将该链接和所选操作发给广州服务器。服务器获取公开 MP4 或在服务器上识别语音。手机只向这个 HTTPS 服务取回结果，文字会自动复制，不需要选择音频。可用移动数据，不依赖个人电脑。仅处理有权使用的内容。

单个视频最多 100 MB，转写最多 10 分钟，建议保持快捷指令在前台。任务完成后约 5 分钟清理结果，转写用的视频处理后即删除。服务有排队和频率限制，识别可能有误。两个公开样本通过了服务端验证，iPhone 端仍待真机验收。[部署与隐私说明](cloud/README.md)

视频号由手机请求微信预览。预览缺少播放地址时，可在 Safari 登录自己的元宝账号，播放后从分享菜单再次运行助手。该流程只尝试读取页面中可见的单个视频，尚待 iPhone 真机验证。助手服务器不接收元宝账号或登录信息。

## iPhone 直连版与轻点背面设置

<img src="iphone/install.png" width="158" alt="用 iPhone 相机扫描，下载 WL视频内容助手.shortcut">

1. 用 Safari 下载并打开签名文件，添加「WL视频内容助手」。公网直连版不需要电脑、IP 地址或同一 Wi-Fi，使用移动数据也可以。下载站点打不开时，可让分享者发送 [离线压缩包](https://github.com/Danis0324/matrix-clip/releases/latest/download/WL-iPhone.zip)，在「文件」中解压后点开。如果保留同名旧版，请先将旧版改名，避免混淆。
2. 打开 **设置 → 辅助功能 → 触控 → 轻点背面 → 轻点两下**，选刚添加的快捷指令。[Apple 设置指南](https://support.apple.com/zh-cn/111772)
3. 在视频 App 中点「分享 → 复制链接」，轻点两下手机背面。首次使用按系统提示允许读取剪贴板、访问所选网站、语音识别或保存到相册。

| 选择 | 得到什么 |
| --- | --- |
| 提取纯文本 | 转写视频里的人声，复制到本机剪贴板并显示。也能清理 SRT、VTT 直链的时间码。 |
| 下载视频 | 保存到「照片」。保留平台提供的画面和水印，画质取决于平台返回的文件。 |

建议使用 iOS 18 及以上。已核查签名文件中的动作，用其解析规则测试了公开抖音链接，尚未在 iPhone 上完成真机验收。

**视频号限制**　本版仅访问微信公开预览。如果预览只提供封面和描述，就不能从该链接下载或转写。可以选择相册中已获准保存的视频来转写。需要已有工作台授权的用户可以继续使用 [v0.2.0 工作台版](https://github.com/Danis0324/matrix-clip/releases/download/v0.2.0/WL-iPhone.zip)，该旧版需要保持电脑运行，并连接同一局域网。

**手机直连模式**

- 优先试公开 MP4、MOV、M4V 直链。可解析部分抖音分享页及 B 站 BV 链接的单文件视频。小红书、快手、TikTok 为实验支持，只尝试读取页面提供的播放地址。
- 登录验证、分段视频、地区限制和页面改版都可能导致失败。手机直连未接入 YouTube。若未解析出地址，可在文字模式从相册选取已保存的视频。若网络请求直接报错，系统可能提前结束运行。
- 视频转写由系统「转录音频」处理，识别语言和可用时长取决于设备及系统。画面里的无声文字不会被识别。长视频可使用下方的 Agent Skill。
- 快捷指令只读取剪贴板里的第一条网址，请只复制可信链接。它会访问视频来源及媒体服务器。开发时使用 [Shortcuty Sign](https://sign.shortcuty.app/) 签署公开的快捷指令文件，运行时不会把链接交给签名服务。[查看快捷指令源码](iphone/MatrixClip.cherri)

## 在 Agent 里使用

把下面这段话发给支持本地文件和终端的 Agent 即可。

> 请从 https://github.com/Danis0324/matrix-clip 安装 skills/matrix-clip 这个 Skill，按 SKILL.md 检查 Python 和 FFmpeg。之后我发视频分享文案时，帮我提取纯文本或下载 MP4。

也可以解压 [Skill 压缩包](https://github.com/Danis0324/matrix-clip/releases/latest/download/matrix-clip.zip)，把里面的 matrix-clip 文件夹放入 Agent 的技能目录，例如 Codex 的 ~/.codex/skills/ 或 Claude Code 的 ~/.claude/skills/，再开新会话。只支持聊天、不能运行脚本的客户端无法直接运行此 Skill。

- 「提取这条视频的纯文本，保留原话，不要总结。」
- 「把这个链接里的视频下载成 MP4，放进下载文件夹。」
- 「把这份本地 SRT 去掉序号和时间码，保存为 TXT。」

电脑端优先读取中文、英文字幕，支持本地 SRT、VTT 与媒体文件。没有可读字幕时可以用本地 Whisper 转写。支持抖音、小红书公开分享页和 [yt-dlp 支持的网站](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md)，包括 B 站、YouTube、TikTok、X 等。各站可用性随访问条件变化。微信视频号需另行安装并授权兼容的 sph 命令，或传入已有文件。

## 命令行

准备 Python 3.11 或 3.12、FFmpeg 和 ffprobe。以下命令适合安装了 uv 的环境。把 URL 替换为实际链接，用引号包住。也可以省略链接，通过标准输入传入整段分享文案。

~~~sh
git clone https://github.com/Danis0324/matrix-clip.git
cd matrix-clip/skills/matrix-clip
uv run --python 3.12 --with-requirements requirements.txt python scripts/clip.py video 'URL' --out Downloads
uv run --python 3.12 --with-requirements requirements-asr.txt python scripts/clip.py text 'URL' --out Downloads
python3 scripts/clip.py text --file captions.srt --out Downloads
~~~

不用 uv 时，在 Python 虚拟环境内执行 **python -m pip install -r requirements-asr.txt**，再直接运行 python scripts/clip.py。只下载和读字幕可改装 requirements.txt。首次语音识别需要联网下载模型，Apple 芯片 Mac 使用 MLX Whisper，其他环境使用 faster-whisper。成功后返回 JSON，包含文件路径、处理方式和字节数。临时媒体随任务退出清理。

仅处理自己创作或获准使用的内容。默认不读取浏览器登录态。需要登录时，可在自己的电脑上显式传入 **--browser chrome** 等参数。请勿分享 Cookie、含授权参数的链接或私人文件。桌面 Skill 在本机运行。

## 开发与验证

在仓库根目录安装 Skill 基础依赖后运行 **python -m unittest discover -s tests -v**。测试使用临时合成视频、示例字幕和本机 HTTP 服务。

快捷指令使用 [Cherri](https://github.com/electrikmilk/cherri) v3.0.1 编写。在已登录 iCloud 的 Mac 上执行 **cherri iphone/MatrixClip.cherri --share=anyone** 即可自行编译签名。发布前检查剪贴板无链接、视频直链、含中文的分享文案、拒绝权限、图文笔记等情况。请在自己的设备上分别试运行两个菜单项。
