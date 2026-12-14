# 实验协议、数据准备与指标口径

本文档说明本项目的替代语料来源、预处理命令、批量实验流程、11 套实验配置清单以及各项指标的精确计算口径。因数据体积与版权限制，原始语料与实验输出目录（`data/`、`outputs/`）不随代码仓库分发，可通过本文命令在本地完整复现。

---

## 1. 替代语料说明

本工程不需要外部数据库服务，仅读取本地 WAV/FLAC 音频目录。单文件命令行测试与 Web 合成示例均不依赖外部语料库。

### 可选公开语料入口

| 语料 | 官方来源 | 用途说明 |
|---|---|---|
| **LibriSpeech** | <https://www.openslr.org/12/> | 本项目主力语料：`dev-clean` 用于参数筛选与消融，`test-clean` 用于冻结测试 |
| **AISHELL-1**（可选） | <https://www.openslr.org/33/> | 中文语音补充语料，体积较大，可按需扩展 |
| **GTZAN**（可选） | <https://marsyas.info/downloads/datasets.html> | 音乐类别补充语料，使用前需自行核对文件完整性 |

### 本项目实际使用的语音子集

由于 OpenSLR 完整压缩包体积较大且实测下载较慢，本项目采用可核验来源的 LibriSpeech 公开小规模真实语音子集与公开 CET4 听力材料作为替代语料：

| 划分 (`split`) | 说话人 / 来源标识 | 原始音频条数 | 预处理后 5 秒段数 | 数据来源 |
|---|---|---:|---:|---|
| `dev`（调参划分） | 说话人 `1272`、`2277` | 93 条 | 65 段 | `hf-internal-testing/librispeech_asr_dummy` 验证集、`sanchit-gandhi/librispeech_asr_dummy` `validation.clean` |
| `test`（测试划分） | 说话人 `6930` | 20 条 | 24 段 | `sanchit-gandhi/librispeech_asr_dummy` `test.clean` |
| `cet4`（补充语料） | 真实英语听力录音 | 13 条 | 13 段 | 公开 CET4 听力材料 |

**语料偏差声明**：
- `dev` 与 `test` 严格按**说话人**隔离，确保无跨划分数据泄漏；来源与文件哈希记录于实验时的 `data/raw/hf/SOURCES.json`。
- 该替代语料与论文使用的“6000 条 6 类（含中文语音及 5 类音乐）私有语料”存在显著差异：样本量更小，类别以英语语音为主，且原始 16 kHz FLAC 上采样至 44.1 kHz 无法恢复 8 kHz 以上的高频内容。因此所有实验数值均代表替代语料条件下的实测表现。

---

## 2. 数据预处理与 Manifest 生成

使用 `prepare` 子命令将原始音频重采样至 44.1 kHz 单声道，按 5 秒切分并导出为 PCM16 WAV 及 `manifest.json`（格式 `n036-dataset-v1`）：

```powershell
# 1. 准备 LibriSpeech 语料（--group-by speaker 按说话人分组防泄漏）
.\.venv\Scripts\python.exe -m audio_watermark prepare --source "data\raw\LibriSpeech\dev-clean"  --out "data\prepared_dev"  --split dev  --group-by speaker --category speech --sr 44100 --seconds 5 --limit 100
.\.venv\Scripts\python.exe -m audio_watermark prepare --source "data\raw\LibriSpeech\test-clean" --out "data\prepared_test" --split test --group-by speaker --category speech --sr 44100 --seconds 5 --limit 100

# 2. 准备通用 WAV/FLAC 目录（如 CET4 听力）
.\.venv\Scripts\python.exe -m audio_watermark prepare --source "data\raw\cet4_listening" --out "data\prepared_cet4" --split test --group-by file --category speech --sr 44100 --seconds 5 --limit 100
```

**参数要点**：
- `--group-by speaker` 适用于 LibriSpeech 风格的说话人目录结构；其他目录使用 `--group-by file` 按源录音隔离。
- `--split auto` 会基于源分组哈希自动按约 30% `dev` / 70% `test` 分配，防止同一录音的不同切片跨集泄漏。
- `--limit` 按排序后的文件顺序截断；正式实验前建议检查生成的 `manifest.json` 中说话人与时长分布。

### 可选工具安装

- **感知语音指标（STOI / PESQ）**：执行 `.\.venv\Scripts\python.exe -m pip install -e ".[speech]"`（注：Windows 下编译 `pesq` 需本地安装 MSVC 生成工具；缺失时实验自动记状态字段而不影响其他指标）。
- **有损编码攻击（MP3 / AAC / Opus）**：需安装 FFmpeg 并将 `bin` 目录加入系统 `PATH`，确保 `ffmpeg -version` 包含 `libmp3lame`、`aac`、`libopus`。若缺失 FFmpeg，涉及编码的 case 将如实记为 `skipped`。

---

## 3. 批量实验流程与断点续跑

### 标准执行顺序

```powershell
# 第 1 步：小样本冒烟验证（保留中间音频与图表）
.\.venv\Scripts\python.exe -m audio_watermark experiment --manifest data\prepared_test\manifest.json --suite configs\smoke.json --split test --limit 3 --keep-audio --out outputs\smoke01

# 第 2 步：在 dev 划分上运行消融与参数筛选（tuning 套件禁止在 test 上运行）
.\.venv\Scripts\python.exe -m audio_watermark experiment --manifest data\prepared_dev\manifest.json --suite configs\ablation.json --split dev --limit 10 --out outputs\ablation01

# 第 3 步：冻结参数后在 test 划分上运行正式评估
.\.venv\Scripts\python.exe -m audio_watermark experiment --manifest data\prepared_test\manifest.json --suite configs\tampering.json --split test --out outputs\tampering01
.\.venv\Scripts\python.exe -m audio_watermark experiment --manifest data\prepared_test\manifest.json --suite configs\robustness.json --split test --out outputs\robustness01
.\.venv\Scripts\python.exe -m audio_watermark experiment --manifest data\prepared_test\manifest.json --suite configs\threshold.json --split test --out outputs\threshold01
```

> **提示**：`--manifest` 支持同时传入多个 manifest 文件；系统会自动校验所有输入中是否存在跨 `dev`/`test` 泄漏的 `source_group`。默认采用单进程与 BLAS 单线程，避免多进程内存复制过载。

### 断点续跑与结果重建

```powershell
# 中断后严格保持参数一致并追加 --resume 继续运行未完成的 case
.\.venv\Scripts\python.exe -m audio_watermark experiment --manifest data\prepared_test\manifest.json --suite configs\tampering.json --split test --out outputs\tampering01 --resume

# 仅根据已有 checkpoints 重新汇总生成 metrics.csv、summary.json 与图表
.\.venv\Scripts\python.exe -m audio_watermark summarize --run outputs\tampering01
```

- **严格一致性保护**：`run.json` 中存有整套实验指纹 `signature`（涵盖套件配置、样本 SHA-256、划分、模型配置与源码 `code_hash`）。若任意条件发生变动，`--resume` 将拒绝续跑以防止混用不同实验条件的结果。
- **失败/跳过记录保留**：状态为 `failed`、`skipped` 或 `invalid_config` 的案例均会保留在检查点与统计计数中，不会静默剔除。

---

## 4. 实验套件清单与结果索引

### 套件配置清单（`configs/`，共 11 个）

| 配置文件 | 目的分类 | 实验内容说明 |
|---|---|---|
| `smoke.json` | 流程自检 | 无攻击、20% 随机帧、区间置零、区间替换 |
| `tampering.json` | **正式评估** | `paper_faithful` 在随机帧、置零、替换三类篡改（10%–60%）及无攻击对照下的 190 例评测 |
| `ablation.json` | 仅 `dev` 调参 | 三套预设、连续分组、强制恢复与 $k/M/q/\alpha$ 参数网格对比 |
| `robustness.json` | 探索性评估 | 增益、加噪、3 kHz 低通、8 kHz 重采样、MP3/AAC/Opus 编码与真删插同步测试 |
| `threshold.json` | 探索性评估 | 每组损坏 1/2/3/4 帧下，默认组阈值（$>3$）与强制恢复（`force=true`）对比 |
| `final_validation_pf.json` | **正式全量** | `paper_faithful` 在 7 类攻击（无攻击、20%/40% 随机帧、8k/16k/22k 重采样、MP3 64k）全量验证 |
| `final_validation_balanced.json` | **正式全量** | `best_balanced`（均衡保真档）在上述同口径 7 类攻击下的全量验证 |
| `final_validation_recovery.json` | **正式全量** | `best_recovery`（恢复最佳档，含 QR 行正交化开关开启）在上述同口径 7 类攻击下的全量验证 |
| `ortho_off.json` | 正式对照 | 关闭 `best_recovery` 的 QR 行正交化开关，用于与 `final_validation_recovery.json` 做 A/B 对照 |
| `codec128_full.json` | 专项验证 | `best_recovery` 开启/关闭盲编码增益搜索在 MP3 128 kbps 下的全量对比 |
| `speech_metrics_pilot.json` | 专项试测 | 开启 `speech_metrics` 实测 `best_recovery` 的 STOI 语音可懂度指标 |

### 报告引用的核心实验产出索引

| 实验内容 | 输出目录 | 规模说明 |
|---|---|---|
| 篡改检测与恢复主实验 | `outputs/tampering_19153_16180/` | 190 case（10 样本 × 19 攻击，全量 `ok`） |
| 消融与网格探索 | `outputs/ablation_571_29534/` | 48 case（`dev` 划分，1 样本 × 16 变体 × 3 攻击） |
| 信号处理鲁棒性探索 | `outputs/robustness_3209_30726/` | 15 case（1 样本 × 15 处理/攻击） |
| 组阈值策略对比 | `outputs/threshold_3807_31605/` | 10 case（1 样本 × 2 策略 × 5 密度） |
| 流程冒烟测试 | `outputs/smoke_101_21860/` | 12 case（3 样本 × 4 攻击） |
| 三预设全量验证 | `outputs/finalval_{test,cet4}_{pf,balanced,recovery}/` | 777 case（`test` 24 段 + `cet4` 13 段 × 3 预设 × 7 攻击） |
| QR 正交化对照 & 现行 `best_recovery` 全量复核 | `outputs/ortho_{test,cet4}_{off,on}/` | `test` 168 case / `cet4` 91 case（其中 `ortho_*_on` 即现行 `best_recovery` 全量结果） |
| MP3 128 kbps 与盲增益验证 | `outputs/codec128_*`（历史对照另见归档目录） | `test` 144 case / `cet4` 78 case |
| STOI 语音感知试测 | `outputs/speech_metrics_test_182542/` | 9 case（STOI 实测） |

> 注：为控制交付包与工作区体积，上述 `outputs/` 目录及历史参数搜索归档（`outputs/_archive/`）不随发布压缩包分发，均可在本地按本文命令重新生成。
>
> 命名说明（2026-12-14 对调）：旧 `best_recovery`（保 SNR 均衡档）→ 现 `best_balanced`；旧 `best_balanced`（恢复最好档）→ 现 `best_recovery`。历史输出目录已按新名归档（`finalval_*_{balanced,recovery}`、`ortho_*`），`run.json` 内嵌的 `spec.preset` 为当时记录，保留旧名不改。

---

## 5. 输出结构与核心指标定义

### 单次批量实验目录结构

| 文件 / 目录 | 内容与作用 |
|---|---|
| `run.json` | 实验元信息：完整配置、模型参数、`code_hash`、样本 SHA-256 列表、环境版本与时间 |
| `checkpoints/*.json` | 逐 case 结果缓存，支持断电/中断后安全续跑 |
| `metrics.csv` | 全部 case 的扁平化指标总表，便于表格或脚本分析 |
| `summary.json` | 按“配置 × 攻击参数 × 类别 × force 策略”分组的均值、标准差、有效样本数 $n$ 与状态计数 |
| `summary_*.png`、`charts.json` | 各维度汇总折线图及图表索引文件 |
| `cases/<id>/` | 案例详情（默认仅保留元信息；指定 `--keep-audio` 时额外保存各阶段 WAV 音频与波形/频谱图） |

### 指标精确口径（实现见 `audio_watermark/metrics.py`）

- **帧级检测真值与指标**：攻击掩码与该帧任意采样点有交集即视为真实被篡改帧（末尾补零帧不参与统计）。
  - $\text{Recall} = \frac{TP}{TP + FN}$，$\text{FPR} = \frac{FP}{FP + TN}$（注：误报率针对阴性帧计算，**并非** $1 - \text{Recall}$）。另单独统计 Precision、F1 与 IoU。
- **组级检测指标**：逻辑组内包含任意被改帧即为组真值正例；组预测正例为组内被标帧数 $> \text{tamper\_threshold}$。组级统计与帧级统计严格区分。
- **信噪比与增益指标**：
  - `embedding_snr_db`：嵌入前已预处理音频 vs 写盘回读后含水印音频的 SNR，反映不可感知性。
  - `recovered_snr_db`：原长度范围内的全局恢复 SNR（与论文表 3 口径一致）。
  - `region_gain_db`：**仅在真实被修改的采样点集合上**，计算 $\text{SNR}(\text{原}, \text{恢复}) - \text{SNR}(\text{原}, \text{攻击后})$。由于全局 SNR 容易被未损坏部分稀释，**`region_gain_db` 为正才是损坏区域真正获得修复的直接证据**。
- **通道诊断误码率 `channel_ber`**：接收音频提取出的参考位串 $W'$ 与干净含水印音频提取结果之间的逐位不一致率，用于诊断信道损伤程度。
- **失真与连续性指标**：`lsd_recovered_db`（平均对数谱距离，衡量频谱失真与听感毛刺）、`boundary_jump_ratio`（帧边界幅度跳变与帧内平均步长之比）。
- **缺失与异常值处理规则**：无攻击/纯良性处理下无真实正例时，Recall / IoU 存为 `null`（CSV 留空），绝不以 `0` 或 `100%` 替代；未安装可选依赖时记状态字段；长度改变超出裁剪范围时返回 `unsupported_alignment`，不输出点对点 SNR 或混淆矩阵。

---

## 6. 实验与科研记录规范

1. **严格划分隔离**：所有调参、网格搜索（`purpose: "tuning"`）仅允许在 `dev` 划分运行；测试结果必须使用冻结后的预设或配置在 `test` 划分生成。
2. **全量透明计数**：汇总指标时必须同时报告有效样本数 $n$ 以及 `failed` / `skipped` / `invalid_config` 数量，不剔除异常或负增益样本。
3. **如实保留浮动输出**：开启 `--keep-audio` 时，恢复音频 `recovered.wav` 以 `FLOAT` 格式存储，失败估计可能出现超出 $[-1, 1]$ 的幅值（算法不做隐藏裁剪），试听前请注意调低播放音量。
4. **对比口径对齐**：报告中明确区分“论文引用数值”与“替代语料实测数值”，并同时展示代表性的成功与失败案例。
