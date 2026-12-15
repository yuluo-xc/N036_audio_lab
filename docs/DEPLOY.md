# 部署说明（本地 / Docker / 华为云 ECS）

本文档提供本项目的三种运行与部署方式。其中**本地部署**与**华为云 ECS 部署**已完成实际验证；**Docker 与 Nginx 反向代理**已在仓库中提供配置模板，尚未进行完整构建与公网 TLS 实测。

---

## 1. 本地运行（推荐优先验证）

在项目根目录执行：

```powershell
03_web.cmd
```

或使用等效命令行：

```powershell
.\.venv\Scripts\python.exe -m audio_watermark serve --port 8000
```

**服务特性与限制**：
- 默认仅监听 `127.0.0.1:8000`，完全离线运行，不依赖外部 CDN 或网络接口。
- 每次 Web 操作的中间文件保存在 `outputs/web/<32位随机任务ID>/`，可随时手动清理（切勿误删 `data/` 目录）。
- 若 8000 端口被占用，可通过 `--port 8001` 或设置环境变量 `N036_PORT=8001` 更换端口。
- 资源限制：单次上传上限 **16 MiB**，音频时长上限 **30 秒**，服务端采用单任务锁机制（并发请求将返回 HTTP 429 提示排队）；输入音频经 `libsndfile` 解码，支持 **WAV / FLAC / MP3 / OGG / AIFF** 等，**M4A / AAC / AMR / WMA** 不支持。

**界面实测记录**：经 `scripts/verify_browser.py`（Playwright 无头浏览器）验证，`sample → attack → detect → recover` 完整流程正常，页面可正确渲染 4 个音频播放控件及波形/频谱图，JS 运行零报错，在 1280px 桌面端与 390px 移动端视口下均无横向溢出。

---

## 2. Docker 容器化（配置已备）

1. 在项目根目录创建 `.env` 文件（请勿提交至版本库）：

```text
N036_USER=n036
N036_PASSWORD=请自行设置高强度随机口令
```

2. 使用 Docker Compose 构建并启动服务：

```powershell
docker compose up --build -d
docker compose logs -f
```

**说明**：
- `compose.yaml` 默认将容器 `8000` 端口映射至宿主机回环地址 `127.0.0.1:8000`，输出持久化至 named volume（`results:/app/outputs`），内存上限设为 2 GiB。
- 启动后在本地浏览器访问 `http://127.0.0.1:8000`，使用 `.env` 中设置的凭据进行 Basic 认证登录。
- 当前状态：已完成 `Dockerfile` 与 `compose.yaml` 编写，Windows 本机未执行完整镜像构建验证。

---

## 3. 华为云 ECS 云端部署

### 3.1 已验证的云端演示实例

本项目已完成华为云 ECS 部署并通过远程浏览器全流程实测（详细验证日志见 [PROJECT_REPORT.md](PROJECT_REPORT.md) 附录 C）：

- **服务器规格**：华北-北京四 / 可用区 1，`s6.medium.2`（1 vCPU / 2 GiB 内存，通用计算型），Ubuntu 24.04 server 64bit，40 GiB 系统盘，5 Mbit/s 按需带宽
- **网络与端口**：弹性公网 IP `124.70.92.208`，安全组入方向放行 `TCP:8000`
- **服务状态**：通过 `systemd` 托管为 `n036.service`（`active (running)` / 开机自启），常驻内存约 82.8 MB；开启 Basic 认证，`/api/health` 未携带凭据返回 `401`，携带凭据返回 `200`
- **常用运维命令**：
  - 查看凭据：`grep -E '^N036_(USER|PASSWORD)=' /etc/n036/n036.env`
  - 查看日志：`journalctl -u n036 -f`
  - 重启 / 停止：`systemctl restart n036` / `systemctl stop n036`

### 3.2 一键部署步骤（推荐）

1. **创建云主机**：
   - **镜像**：选择 **Ubuntu 24.04 LTS**（自带 Python 3.12，满足项目 `>= 3.11` 的要求；Ubuntu 22.04 默认 Python 3.10 需额外升级）。
   - **规格**：推荐通用计算型 **`s6.medium.2`（1 vCPU / 2 GiB）** 及以上，无需 GPU；避免使用 1 GiB 内存或 CPU 积分受限的突发性能实例（`t6.*`）。
   - **安全组**：入方向放行 `TCP:22`（建议限制为个人 IP）与演示端口 `TCP:8000`。
2. **拉取代码并执行一键脚本**：

```bash
apt-get update && apt-get install -y git
git clone https://github.com/yuluo-xc/N036_audio_lab.git /opt/src
cd /opt/src && sudo bash deploy/install.sh
```

`deploy/install.sh` 将自动完成以下操作：
- 安装 `python3-venv`、`ffmpeg`、`curl` 等系统依赖（若内存 $< 1800\text{ MB}$ 则自动创建 2 GB swap 防止编译/安装 OOM）；
- 将项目代码部署至 `/opt/n036_audio_lab`，创建受限系统账号 `n036svc` 与独立虚拟环境；
- 使用华为云 PyPI 镜像安装依赖（失败时自动回退清华镜像，避免国内直连 PyPI 超时）；
- 自动生成 24 位随机口令写入 `/etc/n036/n036.env`（权限 `600`）；
- 注册并启动 `n036.service`（监听 `0.0.0.0:8000`，`CPUQuota=200%`），执行健康检查并打印访问地址与登录凭据。

> 如需自定义安装目录、端口或 PyPI 源，可通过环境变量传入：`PORT=8080 INSTALL_DIR=/opt/x PIP_INDEX_URL=https://pypi.org/simple bash deploy/install.sh`。

### 3.3 手工部署与 HTTPS 反向代理建议

如果不使用一键脚本，可按以下要点手工启动：
1. 安装 `python3-venv`、`git`、`ffmpeg`，克隆代码后创建虚拟环境并执行 `pip install .`；
2. 绑定公网地址前**必须**设置环境变量 `export N036_PASSWORD=<高强度随机口令>`，再启动 `python -m audio_watermark serve --host 0.0.0.0 --port 8000`（`cli.py` 强制禁止无口令暴露非回环地址）；
3. **反向代理与 HTTPS**：由于 HTTP Basic 认证不加密传输凭据，若用于长期公网开放，建议使用仓库中的 `deploy/nginx.conf` 模板配合 HTTPS 证书进行反向代理（将 `YOUR_DOMAIN` 替换为实际域名，并将安全组外网入口收窄至 443 端口）。

### 安全检查清单（对外开放前参考）

- [ ] 口令为高强度随机字符串，保存在 `/etc/n036/n036.env` 或 `.env` 中，未提交至 Git 仓库
- [ ] 公网侧通过 Nginx 配置 HTTPS（443 端口），避免明文传输 Basic 认证头
- [ ] 上传大小（16 MiB）与时长（30 秒）限制保持启用，并已在反向代理层补充连接/速率限制
- [ ] 安全组仅放行必要端口，演示结束后及时停止实例或服务以控制费用

> **定位声明**：本 Web 服务定位为受控的课程与科研演示平台（已内置 Basic 认证、路径防穿越、单任务锁与随机任务目录隔离），尚未包含多租户隔离、IP 级限流与安全审计日志，不建议直接作为生产级互联网服务使用。

---

## 4. 常见部署问题排查

| 现象 | 原因与解决方法 |
|---|---|
| 非本机地址启动服务时报错退出 | 程序安全保护机制：绑定非 `127.0.0.1/localhost/::1` 地址时必须先设置 `N036_PASSWORD` |
| 浏览器提示 HTTP 429 | 服务端单任务锁生效中，等待上一音频任务处理完成即可 |
| 上传处理返回 `unsupported_alignment` | 接收音频相对嵌入时发生长度改变（超过 2048 采样点自动裁剪上限），系统当前不支持盲重同步 |
| 云端单次处理耗时较长 | 默认单进程 + BLAS 单线程运行；1 vCPU 小规格主机处理长音频耗时较长属正常现象 |
| `pip` 报错 `ReadTimeoutError` | 云主机直连官方 PyPI 网络不稳定；请使用华为云/清华 PyPI 镜像（最新版 `install.sh` 已内置自动镜像与回退） |
| 健康检查曾误报失败但服务实际已运行 | 开启 Basic 认证后 `/api/health` 未带凭据返回 `401` 属正常行为；新版 `install.sh` 已将 `401` 视为就绪并自动携口令复验 |
| 更换口令后浏览器仍沿用旧凭据 | 浏览器缓存了 Basic 认证信息，请关闭全部标签页重开或使用无痕/隐私窗口访问 |


---

## 5. 算法研究平台接入端点（/platform/*）

为向课程「算法研究前端」平台提交本组方法，服务在原有 `/api/*` 之外新增了一组**公开**端点（本地 UI 的 Basic 认证与跨域写保护保持不变）：

| 端点 | 方法 | 说明 |
|---|---|---|
| `/platform/process` | POST `multipart/form-data` | 字段：`audio`（音频文件，≤10 MB、≤30 秒）、`method_id`（`group_n036_audio_watermark`）、`parameters`（JSON 字符串）。成功返回 `{"message","artifacts":[{kind,label,filename,url}]}`；错误返回 `{"error":"…"}`（400/404/413/422/429/500）。 |
| `/platform/files/{token}/{filename}` | GET | 公开读取结果文件，白名单：`watermarked.wav`、`attacked.wav`、`recovered.wav`、`detection_recovery.png`、`report.json`。 |
| `/platform/*` | OPTIONS | CORS 预检（`Access-Control-Allow-Origin: *`）。 |

- **免鉴权、开放 CORS**：平台页面以 `credentials: 'omit'` 跨域调用并直接加载结果 URL；`/api/*` 的 Basic 认证与跨域写拒绝不受影响。
- **参数**：`preset`（`paper_faithful` / `best_balanced` / `best_recovery`）、`tamper_type`（`zero_range` / `random_frames` / `replace` / `none`）、`tamper_start`、`tamper_end`、`tamper_ratio`（0.05–0.6）；未列出的参数会被显式拒绝（400）。
- **结果文件**：落在服务 `--workdir`（默认 `outputs/web/`）的 `<token>/` 目录，不自动过期；删除该目录即清理；取消请求不会回滚已写入文件；单任务锁忙时返回 `429 {"error":"算法服务正忙，请稍后重试"}`。
- **平台登记**：fork 仓库 `public/methods/group_n036_audio_watermark.json` 的 `adapter.endpoint` 指向 `http://124.70.92.208:8000/platform/process`；样例由 `scripts/make_platform_samples.py` 经同一 HTTP 契约生成。
- **本地验证**：`pytest tests/test_platform.py -q`（3 项契约测试）；或启动服务后：
  ```bash
  curl -F "audio=@sample.wav" -F "method_id=group_n036_audio_watermark" \
       -F 'parameters={"preset":"best_recovery","tamper_type":"zero_range"}' \
       http://127.0.0.1:8000/platform/process
  ```
- **输入边界**：`audio` 经 `libsndfile` 解码，支持 WAV / FLAC / MP3 / OGG / AIFF 等；**M4A / AAC / AMR / WMA 不支持**（返回 `400 {"error":"无法读取该音频文件：…"}`）；单文件 ≤10 MB、时长 ≤30 秒；内部统一重采样到 44.1 kHz 单声道。
- **在线时限**：演示实例为课程项目云主机，**计划运行至 2027-03-31**（云主机到期后端点不可用；届时按 §1 或 README 的 `03_web.cmd` / `deploy/install.sh` 本地/自建部署）。
- **云端同步**：在云主机上重装（install.sh 会把代码从 `/opt/src` 同步到安装目录并重启服务）：
  ```bash
  ssh root@124.70.92.208
  cd /opt/src && git fetch origin && git reset --hard origin/main
  bash /opt/src/deploy/install.sh
  ```
  重启后验证 `OPTIONS /platform/process` 返回 `204` 且带 `Access-Control-Allow-Origin: *`；`/api/health` 仍为 `401`（带 Basic 凭据为 `200`）。
