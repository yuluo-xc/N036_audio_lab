#!/usr/bin/env bash
# 一行部署：Ubuntu 22.04/24.04 上把本仓库装成 systemd 服务，监听 0.0.0.0:8000。
#
#   cd N036_audio_lab
#   sudo bash deploy/install.sh
#
# 可选环境变量：
#   INSTALL_DIR=/opt/n036_audio_lab   安装目录（默认 /opt/n036_audio_lab）
#   PORT=8000                         监听端口（默认 8000）
#   PIP_INDEX_URL=https://pypi.org/simple   覆盖默认的华为云 PyPI 镜像（失败会自动重试清华镜像）
#
# 脚本幂等：重复执行会重建 venv 并重启服务，不会覆盖已有口令。
set -euo pipefail
# 云主机网页终端的 locale 常不是 UTF-8，中文日志会变成乱码方块
export LANG=C.UTF-8 LC_ALL=C.UTF-8

INSTALL_DIR="${INSTALL_DIR:-/opt/n036_audio_lab}"
PORT="${PORT:-8000}"
SERVICE_USER="n036svc"
ENV_DIR="/etc/n036"
ENV_FILE="$ENV_DIR/n036.env"
UNIT="/etc/systemd/system/n036.service"

log() { printf '\n[install] %s\n' "$*"; }
die() { printf '\n[install] 错误：%s\n' "$*" >&2; exit 1; }

# ---------- 0. 前置检查 ----------
[ "$(id -u)" -eq 0 ] || die "请用 root 运行：sudo bash deploy/install.sh"
command -v apt-get >/dev/null || die "本脚本只支持 Debian/Ubuntu（apt-get）"
command -v python3 >/dev/null || die "缺少 python3"
PYV=$(python3 -c 'import sys; print("%d.%d" % sys.version_info[:2])')
log "检测到 Python $PYV"
python3 -c 'import sys; sys.exit(0 if sys.version_info[:2] >= (3, 11) else 1)' \
  || die "Python 需 >= 3.11（当前 $PYV）。Ubuntu 22.04 请改用 24.04 镜像，或装 python3.11 后重试"

SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
[ -f "$SRC_DIR/pyproject.toml" ] || die "找不到 pyproject.toml，请在仓库根目录执行本脚本"

# ---------- 1. 系统依赖 ----------
log "安装系统依赖（python3-venv / git / ffmpeg / curl）"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq python3-venv python3-pip git ffmpeg curl ca-certificates >/dev/null

# ---------- 1b. 小内存机型加 swap ----------
MEM_MB=$(awk '/MemTotal/{printf "%d", $2/1024}' /proc/meminfo)
if [ "$MEM_MB" -lt 1800 ] && [ ! -f /swapfile ]; then
  log "内存仅 ${MEM_MB}MB，创建 2G swap 防止 pip 安装/处理音频时 OOM"
  fallocate -l 2G /swapfile 2>/dev/null || dd if=/dev/zero of=/swapfile bs=1M count=2048 status=none
  chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

# ---------- 2. 复制代码 ----------
log "安装到 $INSTALL_DIR"
mkdir -p "$INSTALL_DIR"
if [ "$SRC_DIR" != "$INSTALL_DIR" ]; then
  tar -C "$SRC_DIR" \
      --exclude='.git' --exclude='.venv' --exclude='outputs' --exclude='data' \
      --exclude='.backup' --exclude='__pycache__' -cf - . | tar -C "$INSTALL_DIR" -xf -
fi
mkdir -p "$INSTALL_DIR/outputs/web"

# ---------- 3. 服务账号 ----------
if ! id "$SERVICE_USER" >/dev/null 2>&1; then
  log "创建服务账号 $SERVICE_USER"
  useradd --system --home-dir "$INSTALL_DIR" --shell /usr/sbin/nologin "$SERVICE_USER"
fi
chown -R "$SERVICE_USER":"$SERVICE_USER" "$INSTALL_DIR"

# ---------- 4. Python 环境 ----------
log "创建 venv 并安装依赖（首次约 1-3 分钟）"
sudo -u "$SERVICE_USER" python3 -m venv "$INSTALL_DIR/.venv"

# 国内网络直连 PyPI 经常 Read timed out，默认走国内镜像；可用 PIP_INDEX_URL 覆盖。
MIRROR="${PIP_INDEX_URL:-https://mirrors.huaweicloud.com/repository/pypi/simple}"
python_pip() {
  sudo -u "$SERVICE_USER" "$INSTALL_DIR/.venv/bin/pip" install -q \
    --disable-pip-version-check --timeout 60 --retries 3 \
    --index-url "$1" "${@:2}"
}
log "pip 源：$MIRROR"
python_pip "$MIRROR" -U pip || log "pip 自升级失败，继续（不影响后续安装）"
if ! python_pip "$MIRROR" "$INSTALL_DIR"; then
  log "镜像 $MIRROR 安装失败，改用清华镜像重试"
  python_pip "https://pypi.tuna.tsinghua.edu.cn/simple" "$INSTALL_DIR" \
    || die "pip 安装失败：检查网络，或用 PIP_INDEX_URL 指定其他镜像后重跑"
fi
sudo -u "$SERVICE_USER" "$INSTALL_DIR/.venv/bin/python" -m audio_watermark doctor \
  || die "依赖装上了但 doctor 失败，检查上面输出"

# ---------- 5. 口令 ----------
mkdir -p "$ENV_DIR"
if [ ! -f "$ENV_FILE" ]; then
  log "生成访问口令（Basic 认证）"
  PASSWORD=$(python3 -c 'import secrets,string; a=string.ascii_letters+string.digits; print("".join(secrets.choice(a) for _ in range(24)))')
  cat > "$ENV_FILE" <<EOF
N036_USER=n036
N036_PASSWORD=$PASSWORD
EOF
  chmod 600 "$ENV_FILE"
else
  log "复用已有口令文件 $ENV_FILE"
fi

# ---------- 6. systemd ----------
log "注册 systemd 服务"
cat > "$UNIT" <<EOF
[Unit]
Description=N036 audio watermark web demo
After=network-online.target

[Service]
Type=simple
User=$SERVICE_USER
WorkingDirectory=$INSTALL_DIR
EnvironmentFile=$ENV_FILE
ExecStart=$INSTALL_DIR/.venv/bin/python -m audio_watermark serve --host 0.0.0.0 --port $PORT --workdir $INSTALL_DIR/outputs/web
Restart=always
RestartSec=3
# 单机演示：限制 CPU/内存，避免一个请求吃满机器
CPUQuota=200%

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable n036.service
# 关键：`enable --now` 不会重启已在运行的服务，旧进程会继续用旧代码；必须显式 restart
systemctl restart n036.service
sleep 3
systemctl is-active --quiet n036.service || { journalctl -u n036 -n 40 --no-pager; die "服务启动失败"; }

# ---------- 7. 自检 ----------
log "健康检查 http://127.0.0.1:$PORT/api/health（最多等 60 秒；启用认证时 401 也表示服务正常）"
OK=0
CODE=""
for _ in $(seq 1 30); do
  CODE=$(curl -s -o /dev/null -w '%{http_code}' --max-time 3 "http://127.0.0.1:$PORT/api/health" 2>/dev/null || true)
  case "$CODE" in
    200) OK=1; break ;;
    401) OK=1; break ;;   # 已启用 Basic 认证：未带口令访问就是 401，服务其实是好的
  esac
  sleep 2
done
if [ "$OK" -ne 1 ]; then
  echo "----- systemctl status n036 -----"
  systemctl status n036 --no-pager -l | head -20 || true
  echo "----- journalctl -u n036 -----"
  journalctl -u n036 -n 60 --no-pager || true
  echo "----- 服务配置 -----"
  echo "配置文件: $ENV_FILE"; sed -e 's/^N036_PASSWORD=.*/N036_PASSWORD=***/' "$ENV_FILE" 2>/dev/null || true
  echo "端口情况:"; ss -ltnp 2>/dev/null | grep ":$PORT" || echo "  没有进程监听 $PORT"
  die "健康检查 60 秒内没通过，看上面日志的报错行"
fi
if [ "$CODE" = "401" ]; then
  # 带口令再验一次，确认认证链路也是通的
  HUSER=$(grep '^N036_USER=' "$ENV_FILE" | cut -d= -f2)
  HPASS=$(grep '^N036_PASSWORD=' "$ENV_FILE" | cut -d= -f2)
  if curl -fsS --max-time 5 -u "$HUSER:$HPASS" "http://127.0.0.1:$PORT/api/health" >/dev/null 2>&1; then
    log "服务已就绪：401 = 已开启 Basic 认证（正常），带口令访问成功"
  else
    log "警告：不带凭据返回 401，但带口令访问也失败，请检查 $ENV_FILE 里的 N036_USER/N036_PASSWORD"
  fi
else
  log "服务已就绪：$(curl -sS --max-time 5 "http://127.0.0.1:$PORT/api/health" 2>/dev/null)"
fi

IP=$(curl -fsS --max-time 3 https://ifconfig.me 2>/dev/null || hostname -I | awk '{print $1}')
log "完成。"
echo "  访问地址   http://${IP}:$PORT"
echo "  用户名     $(grep '^N036_USER=' "$ENV_FILE" | cut -d= -f2)"
echo "  口令       $(grep '^N036_PASSWORD=' "$ENV_FILE" | cut -d= -f2)"
echo "  日志       journalctl -u n036 -f"
echo "  重启服务   systemctl restart n036"
echo
echo "  提示：口令只在本机 $ENV_FILE 里，别提交到 git、别发群里。"
echo "  安全组需放行 $PORT 端口；演示结束后 systemctl stop n036 可随时关闭。"
