# 部署说明（本地 / Docker / 华为云 ECS）

三个层次，按需要走到哪一步。**配置文件不等于部署成功**：仓库里有 Docker 与反向代理配置，但云上实际部署、HTTPS、截图仍需组内完成。

---

## 1. 本地（推荐先做，最快验证）

```powershell
03_web.cmd
# 等价命令
.\.venv\Scripts\python.exe -m audio_watermark serve --port 8000
```

- 默认仅监听 `127.0.0.1:8000`，不需要公网、不依赖任何 CDN，安装完成后可断网使用。
- 每次操作写到 `outputs/web/<随机任务ID>/`；关闭服务后可自行备份或清理这个专用目录，**不要**清理 `data/` 原始数据。
- 端口被占用时换端口：`serve --port 8001`。
- 网页限制：上传 16 MiB、原音频最长 30 秒、同时只处理一个任务（超出返回 429）。

浏览器实测记录（Playwright）：sample → attack → detect → recover 全流程、4 个音频控件、2 张实际生成图、页面 JS 错误 0、1280px 桌面与 390px 手机宽度无横向溢出。复查脚本 `scripts/verify_browser.py`（需要 Playwright，非运行必需依赖）。

---

## 2. Docker

先在项目根目录创建 `.env`（**不要提交、不要外传**）：

```text
N036_USER=n036
N036_PASSWORD=请自行设置长随机口令
```

```powershell
docker compose up --build -d
docker compose logs -f
```

- 浏览器打开 `http://127.0.0.1:8000`，用上面的用户名/口令登录。
- Compose 只把容器端口映射到宿主**回环地址**，输出保存在 named volume。
- Docker 不是 Windows 本地运行的必要依赖；本机未做过完整镜像构建验证，报告里按"配置已备、未验证"记录。

---

## 3. 华为云 ECS（作业要求 10 分的那一项）

> 脚本与文档已备，**云上实例截至 2026-12-06 尚未创建**。这一步必须用组内自己的云账号完成，实例截图是"部署完成"的唯一凭据。

### 3.1 快速路径（推荐）：一条命令装成 systemd 服务

1. 控制台创建 ECS：地域就近；镜像 **Ubuntu 24.04 LTS**（22.04 自带 Python 3.10，低于工程要求的 3.11）；规格 `s6.small.1`（1 核 2 GB）足够，**无需 GPU**；分配弹性公网 IP。
2. 安全组入方向：`22`（来源尽量限自己 IP）+ `8000`（演示期间可 `0.0.0.0/0`）。
3. 控制台"远程登录"或本机 `ssh root@<公网IP>` 登录，然后：

```bash
apt-get update && apt-get install -y git
git clone https://github.com/yuluo-xc/N036_audio_lab.git /opt/src
cd /opt/src && bash deploy/install.sh
```

`deploy/install.sh` 会依次：装 `python3-venv/ffmpeg` → 复制代码到 `/opt/n036_audio_lab` → 建 venv 装依赖 → 建系统账号 `n036svc` → 生成随机口令写入 `/etc/n036/n036.env`（权限 600）→ 注册并启动 `n036.service`（监听 `0.0.0.0:8000`）→ 健康检查并打印访问地址、用户名与口令。
改端口/目录：`PORT=8080 INSTALL_DIR=/opt/x bash deploy/install.sh`。脚本默认用华为云 PyPI 镜像装依赖（失败自动重试清华镜像）——国内直连 PyPI 常报 `Read timed out`，这是最常见的一处坑；需要别的源就 `PIP_INDEX_URL=https://pypi.org/simple bash deploy/install.sh`。
运维：`journalctl -u n036 -f`、`systemctl restart n036`、`systemctl stop n036`（演示完可随时停，按需计费关机不收费）。

4. 浏览器打开 `http://<公网IP>:8000`，Basic 认证登录（用户名默认 `n036`）。

### 3.2 手工路径（讲原理 / 不想用脚本）

1. 自己的 Ubuntu/Debian ECS（无需 GPU）。先小规模实测 CPU/内存再定规格，不要按显卡型号估。
2. `apt install -y python3-venv git ffmpeg`；`git clone` 后 `python3 -m venv .venv && . .venv/bin/activate && pip install .`。**不要上传**私人录音、`.venv`、论文 PDF。
3. `export N036_PASSWORD=<长随机串>` 后 `python -m audio_watermark serve --host 0.0.0.0 --port 8000`；绑非回环地址不设口令会启动即报错（`audio_watermark/cli.py` 的保护）。
4. 也可按第 2 节用 Docker Compose（本机未做过完整镜像构建验证）。
5. 想加反向代理/HTTPS 用 `deploy/nginx.conf`，把 `YOUR_DOMAIN` 换成自己的域名。**Basic 认证不加密口令**，正式公网前应配 HTTPS；国内域名需备案，课程演示可只在报告里如实声明"端口直连、未配 HTTPS"。
6. 安全组尽量限制来源 IP。
7. 留证据（缺一不可）：实例页（规格/区域/公网 IP）、安全组规则、服务启动日志、浏览器首页、`/api/health` 返回、一次 detect/recover 结果截图。

### 安全检查表

- [ ] `.env` 里的口令是长随机串，未进入 git / 未发群里
- [ ] 只暴露 443（或 8443），8000 不对外
- [ ] 有 HTTPS（证书有效）
- [ ] 上传大小/时长限制保持默认（16 MiB / 30 s）
- [ ] 反向代理加了限流与磁盘配额（应用自身只做单任务锁与路径限制）
- [ ] 记录了实例规格与实测并发表现

> 本工程定位是**受控课程演示**，不是通过安全审计的多租户生产服务。它有 Basic 认证、随机任务目录、单任务 CPU 锁、路径限制，但缺少 IP 级限流、配额、审计日志。

---

## 4. 常见部署问题

| 现象 | 原因 / 处理 |
|---|---|
| 非本机访问被拒 | 故意设计：非 `127.0.0.1/localhost/::1` 绑定必须设 `N036_PASSWORD`，否则启动即报错 |
| 网页 429 | 单任务锁，等上一次跑完 |
| `unsupported_alignment` | 上传的音频长度变了；本工程没有盲重同步 |
| 容器里没声音/没图表 | 容器只跑服务，图表由服务端生成，检查 volume 权限 |
| 云上很慢 | 单进程 + BLAS 单线程；小规格 CPU 跑 5 s 音频 × 数十 case 会明显变慢，属预期 |
