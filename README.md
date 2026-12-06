# N036 音频内容保护：基于压缩感知的半脆弱水印复现

复现论文 **Hu et al., "A semi fragile watermarking algorithm based on compressed sensing applied for audio tampering detection and recovery", Multimedia Tools and Applications, 2022, 81: 17729–17746**（DOI: 10.1007/s11042-022-12719-0）。

工程定位：**带明确假设的研究复现**，不是作者源码复跑。作者邮件未回复，源码、私有语料与若干实现细节未公开，缺口以假设 A-01～A-10 补全并逐条声明，见 [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md)。所有数字都在本机、公开替代语料上实测，论文数值只作引用参考。

组员：王俊贤、何雨晨（课程大作业）。

- 工程版本 0.2.0 ｜ Python 3.11/3.12 64 位 ｜ 纯 CPU，无需 GPU、无需训练
- 论文原文与课程要求（pdf/pptx）含版权材料，**不在本包内**，需要时自取
- 交付物：可运行项目 + [docs/PROJECT_REPORT.md](docs/PROJECT_REPORT.md)（项目报告）

---

## 1. 这份复现做到了什么（结论先行）

| 能力 | 实测结论 | 证据 |
|---|---|---|
| 篡改检测与帧级定位 | **帧级 recall = 1.000、FPR = 0.000**（190 个正式 case，三类攻击 10%–60% 破坏率） | `outputs/tampering_19153_16180/` |
| 篡改内容恢复 | **显著低于论文**：20% 随机帧破坏下全局恢复 SNR **7.25 dB**（论文同口径 40.45 dB） | 同上 §3.5.3 |
| 恢复失败的根因 | 不是方程欠定，而是 **8 bit 量化误差被接近方阵的病态子矩阵放大约 200 倍**；超定时用真值可完美恢复，用量化值误差 158%，提到 16 bit 可降到 2% | [docs/PROJECT_REPORT.md](docs/PROJECT_REPORT.md) §4.6 |
| 半脆弱性（抗良性处理） | **未实现**：MP3 64 kbps 转码后误报约 70%，8 kHz 重采样误报（`best_balanced`）见 §3.5.7 实测表 | §3.5.7、`outputs/ortho_*` |
| 论文判据的漏洞 | 论文表 4 只报 BER 不报误报率；按逐位一致判据，BER=0.12 时单帧 80 bit 全对概率仅 (1−0.12)⁸⁰ ≈ 3.6×10⁻⁵，几乎必然误报 | §4.7 |
| 大 M 方案 | 把 DCT 覆盖从 0–1073 Hz 提到 0–2.7 kHz，恢复增益 test +1.94/+1.65 dB、CET4 +10.21/+8.62 dB，代价是嵌入 SNR 降到 22.33/26.40 dB | §3.5.8 |

本工程**不声称**达到论文的 SNR/感知指标，也不把合成信号的 demo 结果当成语料实验结论。全部失败项、跳过项与未做项在报告 §4.4 与附录里逐条列出。

---

## 2. 快速开始

```powershell
# ① 建虚拟环境并装依赖（不碰全局 Python）
01_setup.cmd
# ② 跑自动测试 + 合成信号冒烟实验（不需要数据集、不需要 FFmpeg）
02_smoke.cmd
# ③ 启动本地网页，浏览器打开 http://127.0.0.1:8000
03_web.cmd
```

手工等价命令：

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --timeout 180 -e ".[test]"
.\.venv\Scripts\python.exe -m audio_watermark doctor
.\.venv\Scripts\python.exe -m pytest tests -q
.\.venv\Scripts\python.exe -m audio_watermark demo --out outputs\first_demo
```

看结果：`outputs/first_demo/demo_summary.json` 是本次指标；`case/` 下有 `embed/watermarked.wav`、`attack/attacked.wav`、`receive/recovered.wav`、`report.json` 和 `waveforms.png`/`spectra.png`。

> 这是**合成谐波/噪声**，不是语音。恢复指标不高、某些组被阈值跳过都是正常行为；`--force` 属于单独策略，不要当成默认结果。

**云上部署（华为云 ECS，2026-12-06 已完成实测）**：Ubuntu 24.04 上 `git clone` 后 `bash deploy/install.sh`，一键装成 systemd 服务（开机自启、Basic 认证）并打印访问口令。
**在线演示**：<http://124.70.92.208:8000> —— 用户名 `n036`，口令由部署者在服务器 `/etc/n036/n036.env` 中维护，**不写进仓库**；演示实例可能随时关闭，长期可用的部署步骤见 [docs/DEPLOY.md](docs/DEPLOY.md) §3。实测记录见报告附录 D.6。

---

## 3. 命令行速查

```powershell
python -m audio_watermark doctor                       # 环境自检（记录版本，缺 FFmpeg 会标 false）
python -m audio_watermark demo    --out outputs\d1      # 合成信号全流程（嵌入→攻击→检测→恢复→图表）
python -m audio_watermark embed   --input in.wav --out out\ --preset best_balanced
python -m audio_watermark attack  --input out\watermarked.wav --metadata out\metadata.json --out out\atk --kind random_frames --ratio 0.2
python -m audio_watermark detect  --input out\atk\attacked.wav --metadata out\atk\metadata.json --out out\recv
python -m audio_watermark recover --input out\atk\attacked.wav --metadata out\atk\metadata.json --out out\recv --force
python -m audio_watermark prepare --source data\raw\LibriSpeech\test-clean --out data\prepared_test --split test --group-by speaker --category speech --sr 44100 --seconds 5 --limit 100
python -m audio_watermark experiment --manifest data\prepared_test\manifest.json --suite configs\tampering.json --split test --out outputs\my_run
python -m audio_watermark summarize --run outputs\my_run   # 从 checkpoint 重建表和图
python -m audio_watermark serve --port 8000
```

要点：输出目录**不可重复**（要新目录，或批量实验用 `--resume` 续跑）；检测/恢复只吃「音频 + metadata.json」，不需要原始录音；真实删除/插入导致长度变化时明确返回 `unsupported_alignment`，不伪造恢复。

---

## 4. 三个主推预设

参数在 `audio_watermark/presets/*.json`（算法参数），实验编排在 `configs/*.json`（套件）。两者是两层，不能混。

| 预设 | 定位 | 关键参数 | 实测（test / CET4） |
|---|---|---|---|
| `paper_faithful`（默认） | 最接近论文：2 级 DWT、8 bit、M=88、k=100 | `grouping=permuted`、`index_mode=keyed`、`recovery_solver=lasso`（后三项**偏离**论文） | 嵌入 28.29 dB；召回 1.0；8k FPR 100% |
| `best_recovery` | 只恢复 0–1073 Hz、抬增益 | M=44、k=160、10 bit、q=3.5、组阈值 0 | 嵌入 25.53 dB；20%/40% 增益 +1.15/+0.94 dB |
| `best_balanced` | 综合：3 级 DWT + 24 bit 检测码独存 cA3（`split_payload`）+ QR 行正交矩阵 | M=110（0–2.7 kHz）、k=400、8 bit、容差 6 | 嵌入 22.33/26.40 dB；20%/40% 增益 +1.94/+1.65 与 +10.21/+8.62 dB；8k FPR 见 §3.5.7 与 `outputs/finalval_8k_*` |

`best_balanced` 冻结前筛选过的 12 个诊断预设已删除，备份在 `outputs/_archive/2026-12-02/removed_presets/`，结论见报告 §4.6–§4.9。

---

## 5. 目录结构

```text
N036_audio_lab/
├─ audio_watermark/        主包（20 个模块，见下方分层）；presets/ 算法参数；static/ 前端
├─ configs/                11 个批量实验套件（JSON）
├─ data/                   raw 原始语料 + prepared_dev/test/cet4 预处理结果（不进交付包）
├─ docs/                   PROJECT_REPORT / ASSUMPTIONS / EXPERIMENTS / DEPLOY
├─ outputs/                证据目录：只保留报告引用过的 run；其余归档在 outputs/_archive/
├─ scripts/                make_release / verify_release / verify_browser + analysis/ 历史分析脚本
├─ tests/                  41 个 pytest 用例（全合成数据）
├─ examples/               demo.py（可选的人工 ABX/MOS 采集表 `abx_mos_collector.html` 只在工作区，不进交付包）
├─ deploy/                 nginx.conf
├─ 01_setup.cmd 02_smoke.cmd 03_web.cmd 04_experiments.cmd
├─ pyproject.toml  requirements.txt  constraints-tested.txt
├─ Dockerfile  compose.yaml  .dockerignore  .gitignore
├─ MANIFEST_SHA256.json    发布包白名单与哈希（由 scripts/make_release.py 生成）
└─ README.md
```

主包分层：基础层 `config / io / framing / transform / quantize / cs`，算法层 `embed / detect / recover / watermark`，编排层 `pipeline / experiments / web / cli`。

`outputs/_archive/` 里的东西**是历史证据，不进交付包**：`2026-11-15-experiments/`（参数搜索 60 个 run）、`legacy-runs/`、`listening-superseded/`、`web-sessions/`、`config-snapshots/`、`work-logs/`、`essay_opti/`、`docs-superseded/`、`course-materials/`（论文 PDF/课程 PPT）。整理过程见同目录 `reorg_20261206.log`。

> 已放弃 `essay_opti/` 研究分支（RS/CRC/双副本 7 个候选方案全部 `meets_dev_fpr=false`，未证明有效），代码与结论归档到 `outputs/_archive/essay_opti/`，报告 §4.7 只保留结论。

---

## 6. 文档

| 文档 | 内容 | 读者 |
|---|---|---|
| [docs/PROJECT_REPORT.md](docs/PROJECT_REPORT.md) | **项目报告主文**：背景、方法、实验、结果分析、局限、附录（复现步骤/交付自检/诚信声明/自测记录/加分项证据） | 报告与验收 |
| [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md) | 论文缺口与 10 条实现假设（A-01～A-10）、参数规格、盲恢复边界、对早期说法的更正 | 核对"哪些来自论文、哪些是本实现补全" |
| [docs/EXPERIMENTS.md](docs/EXPERIMENTS.md) | 数据准备、实验协议、指标定义、断点续跑规则、结果文件结构 | 要复跑实验 |
| [docs/DEPLOY.md](docs/DEPLOY.md) | 本地 / Docker / 华为云 ECS 部署步骤与安全检查表 | 要部署 |

论文中文译文与历史工作记录因版权与整洁原因不在本包内，如需核对可向维护者索取。

---

## 7. 环境与已知限制

- **必须** Python 3.11/3.12 64 位；依赖见 `pyproject.toml`，`constraints-tested.txt` 是实测通过的版本组合（不锁传递依赖）。
- **可选** FFmpeg（MP3/AAC/Opus 攻击；缺了会跳过并记 skipped）、PESQ/STOI（`pip install -e ".[speech]"`；Windows 装 PESQ 需 MSVC）。
- 默认单进程、BLAS 单线程（避免笔记本多线程复制矩阵/过热）；无 GPU 路径。
- 网页默认只监听 `127.0.0.1`；对外暴露必须设 `N036_PASSWORD`（云上演示即 `0.0.0.0` + Basic 认证 + HTTP；生产环境应加 HTTPS 反向代理）。上传限制 16 MiB / 30 秒。
- 未实现：真实删插后的盲重同步、Docker 构建实测、HTTPS/反向代理、GPU 加速、人工 MOS/ABX 评分。

### 常见故障

| 提示 | 处理 |
|---|---|
| `python`/`py` 不存在 | 装 Python 3.11/3.12 64 位，重开终端 |
| 依赖下载超时 | 重试并保留 `--timeout 180`；不要用来源不明镜像 |
| `No module named soundfile` / `multipart` | 用 `.venv\Scripts\python.exe`，重跑 `pip install -e ".[test]"` |
| `threadpoolctl ... NoneType ... split` | 旧 Anaconda 冲突，装 `threadpoolctl>=3.6` 到本项目 venv |
| `payload exceeds capacity` | 参数组合装不下水印，减小 k/位宽，不要关容量检查硬跑 |
| `unsupported_alignment` | 长度变了；本工程没有盲重同步 |
| 输出目录已存在 | 换新目录；只有同配置同数据才能 `--resume` |
| 大量干净帧被标记 | 检查 preset/metadata/是否另做了归一化或重采样 |
| 网页 429 | 同时只处理一个任务，等上一次完成 |

---

## 8. 与作业评分项的对应

| 要求 | 本工程对应 | 状态 |
|---|---|---|
| 接入系统前端（10） | `audio_watermark/web.py` + `static/`（合成示例/上传→嵌入→篡改→检测→恢复→下载），Playwright 实测 0 JS 错误、桌面/手机无横向溢出 | 已完成 |
| 核心方法复现（25） | 分帧分组→DCT 压缩→行归一化高斯测量→量化→双通道 DWT 嵌入→盲检测定位→组级恢复，含 3 个预设与逐模块说明 | 已完成 |
| 实验结果验证（10） | 190 case 正式实验 + 777 case 三预设全量 + 消融/鲁棒性/阈值，`run.json` 记录 code_hash 与环境 | 已完成 |
| 案例可视化与结果分析（10） | 波形/频谱图、`charts.json`、§3.5/§4 的定量归因（含失败根因） | 已完成 |
| 部署华为云（10） | 华为云 ECS（s6.medium.2 / Ubuntu 24.04）已部署：`deploy/install.sh` 一键装成 systemd 服务 + Basic 认证，实测 <http://124.70.92.208:8000> 全流程；另备 `Dockerfile`/`compose.yaml`/`deploy/nginx.conf` | 已完成 |
| readme（5） | 本文件 | 已完成 |
| 加分项（≤15） | 真实场景问题（转码误报）、控制实验、机理分析、已证伪的改进方案，汇总在报告附录 E | 已完成 |

**已完成（2026-12-06）**：GitHub 建仓并 push（<https://github.com/yuluo-xc/N036_audio_lab>）、华为云 ECS 真实部署 + 浏览器全流程验证 + 5 张证据截图。
**后续工作（如实列出，不影响已交付能力）**：在其他机器与操作系统上重跑 `01_setup`/`02_smoke`、按 `docs/EXPERIMENTS.md` 重新准备数据并复核 `dev` 划分上的调参、Docker 镜像构建实测、HTTPS/反向代理。数据与音频不进包，大文件在 readme 声明网盘链接即可。

---

## 9. 诚信声明

- 论文原文、作者私有语料、作者源码均未获得；本工程是依据论文正文与公式的**独立实现**，所有偏离都写在 `docs/ASSUMPTIONS.md`。
- 所有实验数字来自本机 `.venv` 实际运行，`outputs/` 保留 `run.json`（含环境、code_hash、样本 SHA256）、`metrics.csv`、`checkpoints/`。
- 未做人工 MOS/ABX、未在其他硬件上验证、未做 Docker 构建与 HTTPS——这些项目**没有**被包装成已完成；云端部署是课程演示环境（HTTP + Basic 认证），不宣称生产级可用。
- 语料只使用公开可下载的替代数据（LibriSpeech 小规模子集 + 公开 CET4 听力），授权遵循提供方条款；原始音频与下载链接不入包。

---

## 10. 引用与致谢

- 原始论文：Hu et al., *A semi fragile watermarking algorithm based on compressed sensing applied for audio tampering detection and recovery*, Multimedia Tools and Applications, 81: 17729–17746, 2022. DOI: [10.1007/s11042-022-12719-0](https://doi.org/10.1007/s11042-022-12719-0)（作者与单位信息以 DOI 页面为准）。
- 数据集：LibriSpeech（Panayotov et al., ICASSP 2015）与公开 CET4 听力材料，仅使用小规模子集；原始音频不随包分发。
- 本工程为依据论文正文与公式的独立实现，未使用作者源码。
