# N036 音频内容保护：基于压缩感知的半脆弱水印算法复现

本项目复现论文 **Hu et al., "A semi fragile watermarking algorithm based on compressed sensing applied for audio tampering detection and recovery", *Multimedia Tools and Applications*, 2022, 81: 17729–17746**（DOI: [10.1007/s11042-022-12719-0](https://doi.org/10.1007/s11042-022-12719-0)）。

- **项目成员**：王俊贤、何雨晨（课程大作业）
- **工程定位**：带显式假设的独立研究复现（由于作者源码、私有语料及部分实现细节未公开，本工程在完整保留论文主链路的前提下，以显式假设 `A-01`～`A-10` 补全缺口，见 [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md)）
- **工程版本**：`0.2.0` ｜ **运行环境**：Python 3.11 / 3.12（64 位），纯 CPU 运行，无需 GPU 或模型训练
- **核心交付**：可运行工程（CLI + Web 演示界面 + 批量实验框架 + 44 项自动化测试）与完整项目报告 [docs/PROJECT_REPORT.md](docs/PROJECT_REPORT.md)

---

## 1. 核心成果与实测结论

本项目在公开替代语料（LibriSpeech 真实语音子集 + 公开 CET4 听力材料）上完成了基线复现、定量误差溯源、算法改进探索及云端部署验证。以下为各能力维度的实测结论（论文原表数值仅作引用参考）：

| 能力维度 | 本工程实测结论 | 详情与证据位置 |
|---|---|---|
| **篡改检测与帧级定位** | **达成预期**：190 个正式测试案例（3 类篡改、10%–60% 破坏率）下，**帧级召回率 Recall = 1.000、误报率 FPR = 0.000** | [项目报告](docs/PROJECT_REPORT.md) §3.4.2、`outputs/tampering_19153_16180/` |
| **篡改内容恢复** | **显著低于论文**：20% 随机帧破坏下全局恢复 SNR 为 **7.25 dB**（论文同口径引用值为 40.45 dB），局部损坏区增益约 +0.05 dB | [项目报告](docs/PROJECT_REPORT.md) §3.4.3 |
| **恢复瓶颈根因分析** | **定量查明主因**：失败主因并非方程欠定，而是 **8 bit 量化误差被接近方阵的病态子矩阵放大约 200 倍**；超定方程使用无量化真值可完美恢复，使用 8 bit 量化值解误差达 158%，将位宽提至 16 bit 可降至 2% | [项目报告](docs/PROJECT_REPORT.md) §4.2 |
| **半脆弱性（抗良性处理）** | **未能达成并发现原论文判据漏洞**：基线在 MP3 64 kbps 转码与 8 kHz 重采样下均出现 **100% 误报**；即使按论文最优 BER = 0.12，在逐位一致判据下每帧 80 bit 全对概率仅 $(1-0.12)^{80} \approx 3.6\times10^{-5}$，必然误报 | [项目报告](docs/PROJECT_REPORT.md) §4.3 |
| **结构改进方案（`best_recovery`）** | 提出 **3 级 DWT 分离载荷 + 大 $M$（0–2.7 kHz 全覆盖）+ QR 行正交化 + 盲编码增益搜索**：8 kHz 重采样误报降至 27.4%（test）/ 10.0%（CET4），16 kHz 降至 0% / 3.3%，MP3 128 kbps 误报降至 11.4% / 17.5%，恢复增益提升至 +1.94 / +10.21 dB；MP3 64 kbps 误报仍约 70%–72% | [项目报告](docs/PROJECT_REPORT.md) §4.4–§4.5 |

---

## 2. 快速开始

### 本地一键初始化与验证（Windows）

```powershell
# 1. 创建 .venv 虚拟环境并安装依赖（不修改全局 Python）
01_setup.cmd

# 2. 运行 44 项自动化测试 + 合成信号全流程冒烟演示（无需外部数据集与 FFmpeg）
02_smoke.cmd

# 3. 启动本地 Web 交互演示，浏览器访问 http://127.0.0.1:8000
03_web.cmd
```

手工等价命令（通用）：

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --timeout 180 -e ".[test]"
.\.venv\Scripts\python.exe -m audio_watermark doctor
.\.venv\Scripts\python.exe -m pytest tests -q
.\.venv\Scripts\python.exe -m audio_watermark demo --out outputs\first_demo
```

运行 `demo` 后，可在 `outputs/first_demo/` 查看 `demo_summary.json` 指标汇总，并在 `case/` 子目录查看 `embed/watermarked.wav`、`attack/attacked.wav`、`receive/recovered.wav`、`report.json` 及 `waveforms.png`、`spectra.png`。

> **提示**：`demo` 使用的是合成谐波与噪声测试信号，仅用于功能自检，不代表真实语音实验指标。

### 在线演示与云端部署

- **华为云 ECS 在线演示**：<http://124.70.92.208:8000>（已启用 Basic 认证，用户名 `n036`，口令由部署者在服务器 `/etc/n036/n036.env` 中维护；演示实例**计划运行至 2027-03-31**（云主机到期），期间可能按需启停；到期后可按下方“一键部署脚本”或本地 `03_web.cmd` 自建同一服务）
- **一键部署脚本**：在 Ubuntu 24.04 上克隆仓库后执行 `sudo bash deploy/install.sh`，即可自动安装依赖、配置 systemd 服务与 Basic 认证。详见 [docs/DEPLOY.md](docs/DEPLOY.md)。
- **算法研究平台接入**：课程「算法研究前端」平台通过公开端点 `POST /platform/process` 调用本方法（免 Basic 认证、开放 CORS、结果文件白名单），方法 ID `group_n036_audio_watermark`；本组 Fork 提交仓库与提交说明见 <https://github.com/yuluo-xc/algorithm_research_frontend>（提交分支 `group_n036_submission`）。端点、参数与本地校验方式见 [docs/DEPLOY.md](docs/DEPLOY.md) 第 5 节。
- **数据与权重声明**：本方法为纯 CPU 信号处理算法，**无模型权重**；原始音频语料、实验产物（`outputs/`、`data/`）与发布压缩包因体积与版权原因不随 Git 仓库分发，可由公开数据集按 [docs/EXPERIMENTS.md](docs/EXPERIMENTS.md) 重建；发布包 `N036_audio_lab_20261215_public.zip` 的字节数与 SHA-256 记于 `outputs/` 同名 `.sha256`，独立解压验证见报告附录 C.3。

---

## 3. 三套主推预设

算法参数配置位于 `audio_watermark/presets/*.json`（控制算法行为），批量实验编排位于 `configs/*.json`（控制数据集、攻击列表与参数网格）。两者相互独立。

| 预设名称 | 定位与适用场景 | 核心参数配置 | 实测表现（LibriSpeech test / CET4） |
|---|---|---|---|
| `paper_faithful`（默认） | **基准复现**：最贴近论文主结构（2 级 DWT、$M=88$、$k=100$、8 bit），`grouping=permuted`、`index_mode=keyed`、`recovery_solver=lasso` | 帧长 884 点、组阈值 $\delta=3$、$q=2.5$、$R_{\max}=128$ | 嵌入 SNR 28.29 / 32.36 dB；帧级召回 1.000；20% 破坏增益 +0.09 / +0.25 dB；8 kHz 重采样误报 100% |
| `best_recovery` | **恢复最佳 · 综合推荐**（允许更低 SNR）：3 级 DWT、24 bit 检测码独存 `cA3`（`split_payload`）、覆盖 0–2.7 kHz、QR 行正交化与盲增益搜索 | 帧长 880 点、$M=110$、$k=400$、8 bit、$q=3.5$、$R_{\max}=128$、容差 6 | 嵌入 SNR 22.33 / 26.40 dB；20% 破坏增益 **+1.94 / +10.21 dB**；8 kHz 误报 **27.4% / 10.0%**；16 kHz 误报 **0% / 3.3%** |
| `best_balanced` | **恢复增强**（仅小降 SNR）：缩小频率范围（0–1073 Hz），提高参考值密度与量化精度 | 2 级 DWT、$M=44$、$k=160$、10 bit、$q=3.5$、$R_{\max}=512$、组阈值 0 | 嵌入 SNR 25.53 / 29.60 dB；20% 破坏增益 **+1.15 / +8.29 dB**；40% 增益 +0.94 / +4.45 dB；8 kHz 误报 100% |

---

## 4. 命令行速查

所有 CLI 功能均通过 `python -m audio_watermark <子命令>`（或安装后使用入口命令 `n036`）调用：

```powershell
# 环境自检（检查 Python、依赖库版本及 FFmpeg 可用性）
python -m audio_watermark doctor

# 合成信号全流程演示（嵌入 -> 攻击 -> 检测 -> 恢复 -> 绘图）
python -m audio_watermark demo --out outputs\d1

# 单文件全流程独立调用
python -m audio_watermark embed   --input in.wav --out out\ --preset best_recovery
python -m audio_watermark attack  --input out\watermarked.wav --metadata out\metadata.json --out out\atk --kind random_frames --ratio 0.2
python -m audio_watermark detect  --input out\atk\attacked.wav --metadata out\metadata.json --out out\recv
python -m audio_watermark recover --input out\atk\attacked.wav --metadata out\metadata.json --out out\recv --force

# 数据集准备与批量实验
python -m audio_watermark prepare --source data\raw\LibriSpeech\test-clean --out data\prepared_test --split test --group-by speaker --category speech --sr 44100 --seconds 5 --limit 100
python -m audio_watermark experiment --manifest data\prepared_test\manifest.json --suite configs\tampering.json --split test --out outputs\my_run
python -m audio_watermark summarize --run outputs\my_run

# 启动 Web 交互服务
python -m audio_watermark serve --port 8000
```

**运行注意事项**：
- 输出目录必须为新目录（不能覆盖已有结果）；批量实验中断后可通过 `--resume` 参数严格校验环境与配置指纹后继续运行。
- 检测与恢复为**盲接收模式**，仅依赖含水印/受攻击音频与 `metadata.json`（不含原始录音、参考值或真值掩码）。
- 当真实删除/插入操作导致音频长度变化超过对齐容限（$>2048$ 采样点尾填充）时，系统将明确返回 `unsupported_alignment`，不生成伪造恢复结果。

---

## 5. 目录结构与文档导航

### 目录结构

```text
N036_audio_lab/
├─ audio_watermark/          # 核心 Python 包（21 个 .py 模块，共 2,945 行）
│  ├─ presets/               # 3 个主推算法预设（paper_faithful / best_balanced / best_recovery）
│  └─ static/                # Web 前端静态资源（index.html / app.js / style.css）
├─ configs/                  # 11 个批量实验套件配置（JSON）
├─ docs/                     # 项目文档中心
├─ examples/                 # 示例脚本（demo.py 等）
├─ scripts/                  # 发布打包与核验脚本（make_release / verify_release / verify_browser）
│  └─ analysis/              # 14 个定量分析与实验辅助脚本
├─ tests/                    # 7 个测试文件（共 44 个自动化测试用例）
├─ deploy/                   # 云上部署脚本与反向代理配置（install.sh / nginx.conf）
├─ 01_setup.cmd ～ 04_experiments.cmd   # Windows 快捷入口脚本
├─ Dockerfile / compose.yaml # 容器化部署配置
├─ pyproject.toml / requirements.txt / constraints-tested.txt
└─ MANIFEST_SHA256.json      # 发布包文件白名单与 SHA-256 校验清单
```

**主包模块分层**：
- **基础原语层**：`config.py`（参数校验与指纹）、`io.py`（音频读写与头空间保护）、`framing.py`（分帧、补零与置乱映射）、`transform.py`（DCT/DWT/QIM/选位）、`quantize.py`（标量量化）、`cs.py`（测量矩阵与求解器）、`watermark.py`（比特编解码与检测码）
- **算法核心层**：`embed.py`、`detect.py`、`recover.py`
- **业务与评测层**：`pipeline.py`（单案例流程编排）、`attacks.py`（攻击模拟）、`metrics.py`（指标计算）、`datasets.py`（数据预处理）、`experiments.py`（批量实验与断点续跑）、`plotting.py`（图表导出）
- **交互入口层**：`cli.py`（10 个子命令）、`web.py`（FastAPI 服务与单任务锁）

### 文档导航

| 文档 | 核心内容 | 适用场景 |
|---|---|---|
| [docs/PROJECT_REPORT.md](docs/PROJECT_REPORT.md) | **项目主报告**：研究背景、算法实现、实验设计、基准结果、根因定量分析、改进方案与多端自测附录 | **项目汇报、技术评审与全面了解** |
| [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md) | **实现假设说明**：论文公开细节与缺失项对照表（A-01～A-10）、容量约束、盲恢复边界与代码映射 | **核对论文细节与算法参数规格** |
| [docs/EXPERIMENTS.md](docs/EXPERIMENTS.md) | **实验操作指南**：公开替代语料准备、`manifest` 生成、11 个套件说明、指标公式与断点续跑 | **复跑批量实验与核查数据口径** |
| [docs/DEPLOY.md](docs/DEPLOY.md) | **部署与运维手册**：本地启动、Docker Compose 配置、华为云 ECS 一键部署与常见故障处理 | **本地/云端部署演示服务** |

---

## 6. 环境要求、能力边界与故障排查

### 环境与已知边界

- **Python 与依赖**：必须使用 64 位 Python 3.11 或 3.12；版本组合见 `pyproject.toml` 与 `constraints-tested.txt`。单进程、BLAS 单线程运行，无需 GPU。
- **可选扩展**：FFmpeg 用于 MP3 / AAC / Opus 编码攻击（缺失时对应实验自动记为 `skipped`）；`pip install -e ".[speech]"` 可安装 STOI/PESQ 感知评测库（Windows 安装 `pesq` 需 C++ 编译环境）。
- **网页安全边界**：默认仅监听 `127.0.0.1`；若需绑定非回环地址（如 `0.0.0.0`），程序强制要求设置 `N036_PASSWORD` 启用 Basic 认证。单次上传限制 16 MiB、音频最长 30 秒，内置单任务队列（并发请求返回 HTTP 429）。
- **输入格式与时长限制**：音频统一经 `libsndfile`（soundfile）解码，支持 **WAV / FLAC / MP3 / OGG / AIFF** 等常见格式；**不支持 M4A / AAC / AMR / WMA** 等需 ffmpeg 解码的容器（FFmpeg 仅用于生成 MP3/AAC/Opus 攻击实验，不参与输入解码）。平台端点与网页：时长 **≤30 秒**、单文件 **≤10 MB**（平台）/ 单次上传 **≤16 MiB**（本地网页）；本地 CLI 默认上限 **120 秒**。接收端要求 44.1 kHz 单声道（平台/网页会自动重采样与混单；CLI `detect`/`recover` 需输入已是 44.1 kHz 单声道）。
- **已知未实现项**：真实删除/插入引起的帧网格失步盲重同步；低码率有损编码（如 MP3/AAC 64 kbps）下的完全抗误报；人工 ABX / MOS 主观听测；Docker 镜像构建实测与生产级 HTTPS/反向代理部署（仓库已提供配置模板）。

### 常见故障排查

| 异常现象 / 报错信息 | 原因与解决方法 |
|---|---|
| `python` / `py` 命令不存在 | 请安装 64 位 Python 3.11 或 3.12 并勾选添加到 PATH，随后重开终端 |
| `pip` 安装下载超时 | 保持 `--timeout 180` 参数重试，或指定官方/可信国内镜像源 |
| `No module named soundfile` / `multipart` | 确认使用项目虚拟环境 `.\.venv\Scripts\python.exe`，重新执行 `pip install -e ".[test]"` |
| `threadpoolctl ... NoneType ... split` | 与旧版 Anaconda 环境中的 `threadpoolctl` 冲突，请确保虚拟环境中安装 `threadpoolctl>=3.6` |
| `payload exceeds capacity` | 当前参数组合的载荷比特数超出 DWT 子带容量，请调小 $k$（`refs_per_group`）或位宽 |
| `unsupported_alignment` | 音频长度发生超出自动裁剪范围（$>2048$ 采样点）的变化；当前工程不支持盲重同步 |
| 输出目录已存在 | 请指定新的 `--out` 目录；仅在代码、数据、配置完全一致时可使用 `--resume` 续跑 |
| 网页接口返回 HTTP 429 | 服务端采用单任务 CPU 锁保护资源，请等待当前音频任务处理完成后重试 |

---

## 7. 参考文献与致谢

- **原始论文**：Hu et al., *A semi fragile watermarking algorithm based on compressed sensing applied for audio tampering detection and recovery*, *Multimedia Tools and Applications*, 2022, 81: 17729–17746. DOI: [10.1007/s11042-022-12719-0](https://doi.org/10.1007/s11042-022-12719-0)。
- **替代数据集**：LibriSpeech（Panayotov et al., ICASSP 2015）公开语音子集及公开 CET4 听力材料。因版权与存储体积限制，原始论文 PDF、课程材料及音频语料均不随代码仓库分发；本方法为纯 CPU 信号处理算法，无模型权重，实验产物与发布包可由公开数据按 `docs/EXPERIMENTS.md` 重建（发布包哈希见 `outputs/` 同名 `.sha256`）。
- **代码仓库**：<https://github.com/yuluo-xc/N036_audio_lab>
