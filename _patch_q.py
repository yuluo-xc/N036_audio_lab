# -*- coding: utf-8 -*-
"""提交前补写：支持格式、时长/大小上限、在线演示期限 2027-03-31；平台端中文错误说明。"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FORK = ROOT / 'outputs/_platform_fork/algorithm_research_frontend'


def repl(path, old, new):
    p = ROOT / path
    t = p.read_text(encoding='utf-8')
    assert old in t, f'NOT FOUND in {path}: {old[:60]}'
    p.write_text(t.replace(old, new, 1), encoding='utf-8')
    print('patched', path)


# ---------- 1) platform_adapter: 中文错误 ----------
HELPER = '''def _describe_audio_error(exc):
    """把底层解码/校验异常翻译成面向平台用户的中文说明。"""
    text = str(exc)
    low = text.lower()
    if ("format not recognised" in low or "unknown format" in low
            or "error opening" in low or "libsndfile" in low):
        return ("无法读取该音频文件：请使用 WAV / FLAC / MP3 / OGG / AIFF 等常见格式"
                "（不支持 M4A / AAC / AMR / WMA 等需要 ffmpeg 的容器）；"
                "单文件 ≤10 MB、时长 ≤30 秒。")
    if "non-empty" in low or "channels" in low or "30s" in low:
        return "音频不可用：需为非空、时长 ≤30 秒、声道数 ≤8 的文件（建议 5 秒左右短语音）。"
    return f"无法读取音频文件：{text}"


'''
repl('audio_watermark/platform_adapter.py',
     'def _tamper_spec(params, duration):', HELPER + 'def _tamper_spec(params, duration):')
repl('audio_watermark/platform_adapter.py',
     '    x, sr, conversion = read_audio(source, prepare=True, target_sr=cfg.sr, max_seconds=MAX_SECONDS)',
     '    try:\n'
     '        x, sr, conversion = read_audio(source, prepare=True, target_sr=cfg.sr, max_seconds=MAX_SECONDS)\n'
     '    except Exception as exc:\n'
     '        raise PlatformInputError(_describe_audio_error(exc)) from exc')

# ---------- 2) N036 README ----------
repl('README.md',
     '- **华为云 ECS 在线演示**：<http://124.70.92.208:8000>（已启用 Basic 认证，用户名 `n036`，口令由部署者在服务器 `/etc/n036/n036.env` 中维护；演示实例可能按需启停）',
     '- **华为云 ECS 在线演示**：<http://124.70.92.208:8000>（已启用 Basic 认证，用户名 `n036`，口令由部署者在服务器 `/etc/n036/n036.env` 中维护；演示实例**计划运行至 2027-03-31**（云主机到期），期间可能按需启停；到期后可按下方“一键部署脚本”或本地 `03_web.cmd` 自建同一服务）')
repl('README.md',
     '- **网页安全边界**：默认仅监听 `127.0.0.1`；若需绑定非回环地址（如 `0.0.0.0`），程序强制要求设置 `N036_PASSWORD` 启用 Basic 认证。单次上传限制 16 MiB、音频最长 30 秒，内置单任务队列（并发请求返回 HTTP 429）。',
     '- **网页安全边界**：默认仅监听 `127.0.0.1`；若需绑定非回环地址（如 `0.0.0.0`），程序强制要求设置 `N036_PASSWORD` 启用 Basic 认证。单次上传限制 16 MiB、音频最长 30 秒，内置单任务队列（并发请求返回 HTTP 429）。\n'
     '- **输入格式与时长限制**：音频统一经 `libsndfile`（soundfile）解码，支持 **WAV / FLAC / MP3 / OGG / AIFF** 等常见格式；**不支持 M4A / AAC / AMR / WMA** 等需 ffmpeg 解码的容器（FFmpeg 仅用于生成 MP3/AAC/Opus 攻击实验，不参与输入解码）。平台端点与网页：时长 **≤30 秒**、单文件 **≤10 MB**（平台）/ 单次上传 **≤16 MiB**（本地网页）；本地 CLI 默认上限 **120 秒**。接收端要求 44.1 kHz 单声道（平台/网页会自动重采样与混单；CLI `detect`/`recover` 需输入已是 44.1 kHz 单声道）。')

# ---------- 3) docs/DEPLOY.md ----------
repl('docs/DEPLOY.md',
     '- 资源限制：单次上传上限 **16 MiB**，音频时长上限 **30 秒**，服务端采用单任务锁机制（并发请求将返回 HTTP 429 提示排队）。',
     '- 资源限制：单次上传上限 **16 MiB**，音频时长上限 **30 秒**，服务端采用单任务锁机制（并发请求将返回 HTTP 429 提示排队）；输入音频经 `libsndfile` 解码，支持 **WAV / FLAC / MP3 / OGG / AIFF** 等，**M4A / AAC / AMR / WMA** 不支持。')
repl('docs/DEPLOY.md',
     '- **云端同步**：在云主机上重装（install.sh 会把代码从 `/opt/src` 同步到安装目录并重启服务）：',
     '- **输入边界**：`audio` 经 `libsndfile` 解码，支持 WAV / FLAC / MP3 / OGG / AIFF 等；**M4A / AAC / AMR / WMA 不支持**（返回 `400 {"error":"无法读取该音频文件：…"}`）；单文件 ≤10 MB、时长 ≤30 秒；内部统一重采样到 44.1 kHz 单声道。\n'
     '- **在线时限**：演示实例为课程项目云主机，**计划运行至 2027-03-31**（云主机到期后端点不可用；届时按 §1 或 README 的 `03_web.cmd` / `deploy/install.sh` 本地/自建部署）。\n'
     '- **云端同步**：在云主机上重装（install.sh 会把代码从 `/opt/src` 同步到安装目录并重启服务）：')

# ---------- 4) docs/ASSUMPTIONS.md ----------
repl('docs/ASSUMPTIONS.md',
     '| | `io.py` | `read_audio`、`write_audio`、`save_json` | WAV/FLAC 读写、头空间保护、PCM16/24/FLOAT 导出 |',
     '| | `io.py` | `read_audio`、`write_audio`、`save_json` | libsndfile 解码（WAV/FLAC/MP3/OGG/AIFF 等）、头空间保护、WAV（PCM16/24/FLOAT）导出 |')

# ---------- 5) docs/PROJECT_REPORT.md ----------
repl('docs/PROJECT_REPORT.md',
     '- **在线演示**：<http://124.70.92.208:8000>（Basic 认证，用户名 `n036`，口令由部署者在服务器维护）',
     '- **在线演示**：<http://124.70.92.208:8000>（Basic 认证，用户名 `n036`，口令由部署者在服务器维护；**计划运行至 2027-03-31**，云主机到期后可按 README 用 `03_web.cmd` 或 `deploy/install.sh` 本地/自建部署）')
repl('docs/PROJECT_REPORT.md',
     '5. **安全与工程边界**：XOR 一致性校验不具备密码学防伪安全性；云端部署定位为受控课程演示环境（HTTP + Basic 认证、单实例），尚未配置域名 HTTPS 反向代理与多机负载均衡，Docker 镜像构建未在本机执行完整实测。\n\n### 5.2 后续改进路线图',
     '5. **安全与工程边界**：XOR 一致性校验不具备密码学防伪安全性；云端部署定位为受控课程演示环境（HTTP + Basic 认证、单实例），尚未配置域名 HTTPS 反向代理与多机负载均衡，Docker 镜像构建未在本机执行完整实测。\n'
     '6. **输入格式与时长边界**：音频统一经 `libsndfile` 解码，支持 WAV / FLAC / MP3 / OGG / AIFF 等常见格式；M4A / AAC / AMR / WMA 等需 ffmpeg 的容器不支持。平台端点与网页上限为单文件 ≤10 MB、时长 ≤30 秒；本地 CLI 上限 120 秒。在线演示实例计划运行至 2027-03-31，到期后可按 README 本地/自建部署。\n\n### 5.2 后续改进路线图')

# ---------- 6) fork README ----------
FORK_README = FORK / 'README.md'
t = FORK_README.read_text(encoding='utf-8')
old_row = '| `audio` | 音频（WAV / FLAC / MP3 / OGG 等 `audio/*`；服务端用 ffmpeg/soundfile 解码并重采样到 44.1 kHz 单声道） | 是 | ≤10 MB，时长 ≤30 秒；建议 5 秒左右短语音；超长/空音频返回 400 错误 |'
new_row = '| `audio` | 音频（**WAV / FLAC / MP3 / OGG / AIFF** 等 libsndfile 可读格式；**不支持 M4A / AAC / AMR / WMA** 等需 ffmpeg 解码的容器；服务端重采样到 44.1 kHz 单声道） | 是 | ≤10 MB，时长 ≤30 秒（建议 5 秒左右短语音）；超长 / 空音频 / 不支持的格式返回 400 与中文错误说明 |'
assert old_row in t
t = t.replace(old_row, new_row, 1)
old8 = '- 接口状态：**在线**（华为云 ECS `124.70.92.208:8000`，工作时段长期运行）；自检命令：'
new8 = '- 接口状态：**在线**（华为云 ECS `124.70.92.208:8000`；**计划运行至 2027-03-31**，云主机到期后端点不可用，届时按 N036 README 用 `03_web.cmd` 或 `deploy/install.sh` 自建）；自检命令：'
assert old8 in t
t = t.replace(old8, new8, 1)
oldin = '- **输入与时长**：单文件 ≤10 MB、≤30 秒；内部按 20 ms 帧对齐，输出恢复/水印音频可能略长于输入（如 5.0 s → 5.19 s）；内部重采样到 44.1 kHz 单声道，立体声/多声道会先混为单声道。'
newin = '- **输入与时长**：单文件 ≤10 MB、≤30 秒；格式限 WAV / FLAC / MP3 / OGG / AIFF 等 libsndfile 可读格式（M4A / AAC / AMR / WMA 不支持，会返回 400 中文提示）；内部按 20 ms 帧对齐，输出恢复/水印音频可能略长于输入（如 5.0 s → 5.19 s）；内部重采样到 44.1 kHz 单声道，立体声/多声道会先混为单声道。'
assert oldin in t
t = t.replace(oldin, newin, 1)
FORK_README.write_text(t, encoding='utf-8')
print('patched fork README')

# ---------- 7) method JSON ----------
json_path = FORK / 'public/methods/group_36_audio_watermark.json'
d = json.loads(json_path.read_text(encoding='utf-8'))
d['summary'] = ('把语音/音频做帧级半脆弱水印：轻处理（压缩、重采样）尽量容忍，内容篡改可定位到 20 ms 帧，'
                '并逐组尝试恢复被改内容。输入支持 WAV / FLAC / MP3 / OGG，≤30 秒、≤10 MB。')
d['description'] = (d['description'].rstrip('。') + '。'
                    '适用范围与输入边界：输入音频经 libsndfile 解码，支持 WAV / FLAC / MP3 / OGG / AIFF 等常见格式；'
                    '不支持 M4A / AAC / AMR / WMA 等需要 ffmpeg 的容器（会返回 400 与中文说明）。'
                    '单文件 ≤10 MB、时长 ≤30 秒（建议 5 秒左右短语音）；服务端统一重采样到 44.1 kHz 单声道。'
                    '本方法在线演示端点由课程项目云主机提供，计划运行至 2027-03-31（云主机到期）；'
                    '之后可在本地按 N036 仓库 README 用 03_web.cmd 或 deploy/install.sh 自建。')
d['inputs'][0]['help'] = ('WAV / FLAC / MP3 / OGG / AIFF 等常见格式（不支持 M4A / AAC / AMR / WMA）；'
                          '时长 ≤30 秒、单文件 ≤10 MB；建议 5 秒左右短语音，演示效果最好。')
json_path.write_text(json.dumps(d, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print('patched fork method json')
print('done')
