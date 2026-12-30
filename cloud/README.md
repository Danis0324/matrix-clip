# WL视频内容助手 · 可选的抖音解析服务

旧版 v1 仅解析抖音公开链接，视频由手机向平台请求，转写使用 iOS 系统动作。视频号不经过此服务。收到旧客户端的视频号请求时只返回 personal_login 提示。请勿配置个人元宝会话。

## 蓝色云端版 v2

这是独立的单进程服务，使用 Python 3.12。旧版 Compose 仅启动 v1。v2 不需要原工作台、元宝登录、抖音 Cookie 或云端语音 API 密钥。

1. 将 jobs.py 和 app.py 放入 /opt/wl-video/jobs。在 /opt/wl-video/venv 的虚拟环境中安装 requirements.txt。可用 pip install --target /opt/wl-video/jobs/deps -r jobs-requirements.txt 安装额外依赖。
2. 根据 [Sherpa-ONNX 模型说明](https://k2-fsa.github.io/sherpa/onnx/sense-voice/pretrained.html) 下载 sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17，将 model.int8.onnx 和 tokens.txt 放在 jobs.py 旁。部署者请核对模型和依赖的许可及适用条件。
3. 选择服务范围。在 /etc/wl-jobs.env 中设置 WL_PUBLIC=yes 会开放公开任务，下载与转写消耗服务器流量和算力。私用可设置 WL_PUBLIC=no，在该文件中指定 WL_KEY_FILE 为服务可读的独立邀请码路径，邀请码至少 20 个字符，构建时加 --invite。
4. 确认 18962 回环端口空闲，将 wl-jobs.service 安装到 /etc/systemd/system，执行 systemctl daemon-reload 和 systemctl enable --now wl-jobs。将 jobs.location 放到现有 HTTPS server 块中，备份配置，nginx -t 成功后平滑 reload。勿暴露回环端口。保持单进程，否则内存任务状态无法共享。
5. 从项目根目录运行 python3 cloud/client.py 主机名或IPv4 --output WLCloud.cherri，再用 Cherri 编译签名。测试可在 cloud 目录运行 python -m unittest test_api test_jobs。

快捷指令向 /wl-video/v2/start 提交抖音链接和 text 或 video 模式。服务只访问已知平台域名，每次重定向重新检查 HTTPS。通过随机任务编号获取进度与结果，编号等同于临时访问凭证，避免记录或转发。结果保存约 5 分钟，每 10 秒清理一次，转写临时视频在处理后删除。单条最多 100 MB，转写限 10 分钟。每分钟每 IP 最多 6 次创建请求，全局最多 30 次，最多 3 个待处理和运行中的任务，实际串行处理。公网分发前应按自身带宽与费用预算控制访问规模。

## 旧版 v1 兼容接口

部署前确认 Docker Compose 可用、项目名 wl-video、回环端口 18961 和 HTTPS 路径 /wl-video/ 均未被使用。检查现有 HTTPS 虚拟主机及证书续期，保留原配置备份。执行以下命令前先确认可公开提供服务。

    WL_PUBLIC=yes docker compose up -d --build
    curl -fsS http://127.0.0.1:18961/health

默认关闭公开访问。邀请制可通过 Compose override 只读挂载独立随机邀请码文件至 /run/secrets/wl_key，确保容器用户 10001 可读，至少 20 个字符，客户端生成时加 --invite。不要挂载主机账号目录。

仅将 nginx.location 的内容加入对应 HTTPS server 块，先 nginx -t，成功后平滑 reload。保留原 location、证书和 FRP 配置。验证 /wl-video/health、原站和现有转发。回退时仅撤掉新 location 并校验后 reload，再在此目录停止本项目。不要将容器端口直接暴露到公网。
