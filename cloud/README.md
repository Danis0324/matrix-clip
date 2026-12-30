# WL视频内容助手 · 可选的抖音解析服务

仅解析抖音公开链接，视频由手机向平台请求，转写使用 iOS 系统动作。视频号不经过此服务。收到旧客户端的视频号请求时只返回 personal_login 提示。请勿配置个人元宝会话。

部署前确认 Docker Compose 可用、项目名 wl-video、回环端口 18961 和 HTTPS 路径 /wl-video/ 均未被使用。检查现有 HTTPS 虚拟主机及证书续期，保留原配置备份。执行以下命令前先确认可公开提供服务。

    WL_PUBLIC=yes docker compose up -d --build
    curl -fsS http://127.0.0.1:18961/health

默认关闭公开访问。邀请制可通过 Compose override 只读挂载独立随机邀请码文件至 /run/secrets/wl_key，确保容器用户 10001 可读，至少 20 个字符，客户端生成时加 --invite。不要挂载主机账号目录。

仅将 nginx.location 的内容加入对应 HTTPS server 块，先 nginx -t，成功后平滑 reload。保留原 location、证书和 FRP 配置。验证 /wl-video/health、原站和现有转发。回退时仅撤掉新 location 并校验后 reload，再在此目录停止本项目。不要将容器端口直接暴露到公网。

从项目根目录运行 python3 cloud/client.py 主机名或IPv4 --output WLCloud.cherri，再用 Cherri 编译签名。仅在公网 HTTPS 与实际下载均验证通过后分发。独立个人版无需服务器。测试用 python -m unittest test_api（在 cloud 目录，需安装 requirements.txt）。
