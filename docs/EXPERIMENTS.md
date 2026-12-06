# 实验协议、数据准备与结果文件

本文是复跑实验的唯一说明。数据、输出都不随包分发（`.gitignore` 已排除 `data/`、`outputs/`），按需本地生成。

---

## 1. 数据从哪来（本次没下载、也没附带）

程序需要的是**音频语料目录**，不需要 MySQL 之类数据库服务。合成示例和网页上传自己的录音都不需要数据集。

| 数据 | 官方入口 | 用途 |
|---|---|---|
| LibriSpeech | <https://www.openslr.org/12/> | 本次实际使用；`dev-clean` 调参、`test-clean` 测试，只用几百 MB，不需要 train-960h |
| AISHELL-1（可选） | <https://www.openslr.org/33/> | 中文语音补充，包更大，先跑通英文流程再考虑 |
| GTZAN（可选） | <https://marsyas.info/downloads/datasets.html> | 音乐类别补充；官方页/镜像可能变动，核对许可与损坏文件 |

授权以提供方页面为准；**不要把大型语料提交 GitHub**，也不要从来路不明的"数据下载器"取数据。

本次实际用的是 hf-mirror 上可核验来源的 LibriSpeech 小规模真实语音子集（原始 FLAC 16 kHz）：

| split | 说话人 | 音频条数 | 预处理后段数 | 来源 |
|---|---|---:|---:|---|
| dev | 1272、2277 | 93 | 65 | `hf-internal-testing/librispeech_asr_dummy` 验证集、`sanchit-gandhi/librispeech_asr_dummy` validation.clean |
| test | 6930 | 20 | 24 | `sanchit-gandhi/librispeech_asr_dummy` test.clean |
| cet4 | 真实听力录音 | 13 条 | 13 | 公开 CET4 听力材料 |

来源 URL 与文件 SHA256 记在 `data/raw/hf/SOURCES.json`。dev/test 按**说话人**隔离，无跨划分泄漏。

**偏差声明**：这不是论文的六类私有语料；样本量（113 条）远小于论文（6000 条）；16 kHz→44.1 kHz 上采样补不回高频；类别只有英语语音 + 少量中文听力，没有五类音乐。所有数值只能视为替代语料条件下的结果。

---

## 2. 预处理（生成 manifest）

```powershell
# LibriSpeech：dev 调参、test 测试。--limit 是最多输出片段数
.\.venv\Scripts\python.exe -m audio_watermark prepare --source "data\raw\LibriSpeech\dev-clean"  --out "data\prepared_dev"  --split dev  --group-by speaker --category speech --sr 44100 --seconds 5 --limit 100
.\.venv\Scripts\python.exe -m audio_watermark prepare --source "data\raw\LibriSpeech\test-clean" --out "data\prepared_test" --split test --group-by speaker --category speech --sr 44100 --seconds 5 --limit 100

# 通用 WAV/FLAC 目录（如 CET4 听力）
.\.venv\Scripts\python.exe -m audio_watermark prepare --source "data\raw\cet4_listening" --out "data\prepared_cet4" --split test --group-by file --category speech --sr 44100 --seconds 5 --limit 100
```

- 输出 `manifest.json` + `audio/*.wav`（schema `n036-dataset-v1`），可重复生成；`data/prepared_*` 因此不算原始数据。
- `--group-by speaker` 用于有说话人目录结构的语料（LibriSpeech）；`file` 用于其它结构。正式实验要做说话人隔离时，必须自己整理 `manifest.source_group` 并检查划分，程序不会假装自动识别所有语料。
- `--split auto` 以**源录音**为单位分配约 30% dev / 70% test，避免同一录音切片泄漏；小样本可能某一划分为空。
- `--limit` 按文件顺序取样，不保证说话人均衡；正式实验应检查 manifest 的说话人数/时长分布，按事先约定的清单抽样，而不是挑最容易恢复的录音。

可选工具：

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[speech]"   # PESQ + STOI，PESQ 在 Windows 需 MSVC
```

FFmpeg 装好后把 `bin` 加入 PATH，`ffmpeg -version` 能看到 mp3/aac/opus 编码器即可；缺了会在实验里记 `skipped` 并附原因，不会假装跑过。

---

## 3. 运行顺序

```powershell
# 1. 验证输入：少量样本，保留音频和图
.\.venv\Scripts\python.exe -m audio_watermark experiment --manifest data\prepared_test\manifest.json --suite configs\smoke.json --split test --limit 3 --keep-audio --out outputs\smoke01
# 2. 只在 dev 划分选择参数（tuning 套件在 test 上会被拒绝）
.\.venv\Scripts\python.exe -m audio_watermark experiment --manifest data\prepared_dev\manifest.json --suite configs\ablation.json --split dev --limit 10 --out outputs\ablation01
# 3. 冻结参数后跑测试集
.\.venv\Scripts\python.exe -m audio_watermark experiment --manifest data\prepared_test\manifest.json --suite configs\tampering.json --split test --out outputs\tampering01
.\.venv\Scripts\python.exe -m audio_watermark experiment --manifest data\prepared_test\manifest.json --suite configs\robustness.json --split test --out outputs\robustness01
.\.venv\Scripts\python.exe -m audio_watermark experiment --manifest data\prepared_test\manifest.json --suite configs\threshold.json --split test --out outputs\threshold01
```

`--manifest` 支持多个文件（例如语音 manifest 后追加音乐 manifest）；所有输入的 `source_group` 不能跨 dev/test。

默认单进程、BLAS 单线程，避免笔记本多进程复制矩阵/过热；没有 GPU 加速路径，显卡 0% 是正常现象。每种变体 × 每种攻击 × 样本数 = 一个 case，先用 `--limit 3` 估时间。

---

## 4. 套件清单（`configs/`，12 个）

| 套件 | 内容 | 类型 |
|---|---|---|
| `smoke.json` | 干净、随机帧、连续置零、替换 | 自检 |
| `tampering.json` | 三类固定长度损坏 10%–60%，含无攻击控制 | **正式（190 case）** |
| `robustness.json` | 增益/噪声/低通/重采样/有损编码 + 真删除/插入同步压力 | 探索性 |
| `threshold.json` | 每组 1/2/3/4 帧损坏，默认阈值 vs force | 探索性 |
| `ablation.json` | 三预设对照、连续分组、强制恢复、k/M/q/α 网格 | 仅 dev |
| `final_validation_{pf,br,bb}.json` | 三预设 × 两语料 × 7 攻击全量验证 | **正式（777 case）** |
| `ortho_{off,on}.json` | QR 行正交化 A/B 对照 | 正式对照 |
| `codec128_full.json` | MP3 128 kbps 专项全量 | 专项 |
| `speech_metrics_pilot.json` | 真实语音 STOI/PESQ pilot（9 case） | 探索性 |
| `finalval_8k_check.json` | 8 kHz 重采样误报复核（2026-12-06 补跑） | 专项 |

在 `variants[].overrides` 里固定选定参数，另存一份 evaluation 套件，**不要**覆盖原套件；`grid` 只用于调参，最多 64 组合/变体。

### 已产出的正式 run（证据索引）

| config | 输出目录 | 规模 |
|---|---|---|
| `tampering.json` | `outputs/tampering_19153_16180/` | 190 case（10 样本 × 19 攻击） |
| `ablation.json` | `outputs/ablation_571_29534/` | 48 case（dev，探索性） |
| `robustness.json` | `outputs/robustness_3209_30726/` | 15 case |
| `threshold.json` | `outputs/threshold_3807_31605/` | 10 case |
| `smoke.json` | `outputs/smoke_101_21860/` | 12 case |
| `final_validation_{pf,br,bb}.json` | `outputs/finalval_{test,cet4}_{pf,br,bb}/` | 777 case |
| `ortho_{off,on}.json` | `outputs/ortho_{test,cet4}_{off,on}/` | 各 168/91 case |
| `finalval_8k_check.json` | `outputs/finalval_8k_{test,cet4}/` | 8k 误报复核 |
| `speech_metrics_pilot.json` | `outputs/speech_metrics_test_182542/` | 9 case（STOI） |
| （历史参数搜索 60 个 run） | `outputs/_archive/2026-11-15-experiments/` | 不进交付包 |
| `codec128_full.json` | `outputs/_archive/2026-11-15-experiments/codec128_*` | 归档 |

---

## 5. 输出与断点续跑

| 文件 | 内容 |
|---|---|
| `run.json` | 完整套件、模型配置、`code_hash`、样本清单（含 SHA256）、Python/依赖版本、时间 |
| `checkpoints/*.json` | 每个 case 的状态与测量；中断后已完成的 case 不重跑 |
| `metrics.csv` | 逐 case 指标，可用表格软件打开 |
| `summary.json` | 每配置 × 攻击参数 × 类别 × 策略的数量、状态计数、均值/标准差、各指标有效 n |
| `summary_*.png`、`charts.json` | 数据驱动的图表与索引 |
| `cases/*/result.json` | 案例详情；**只有 `--keep-audio` 才保留处理音频与波形/频谱图** |

> 2026-12-05 已清理历史 run 的 `cases/` 与复制音频以控制体积；`metrics.csv`/`summary.json`/`checkpoints/` 完整保留，指标可复核，但**重新生成图表需重跑**。

```powershell
# 参数完全一致，只加 --resume
.\.venv\Scripts\python.exe -m audio_watermark experiment --manifest data\prepared_test\manifest.json --suite configs\tampering.json --split test --out outputs\tampering01 --resume
# 从已完成 checkpoint 重建表和图
.\.venv\Scripts\python.exe -m audio_watermark summarize --run outputs\tampering01
```

代码、数据内容、split、`--limit` 或配置变更时**拒绝续跑**，以免混合条件。failed/skipped 记录保留；修好环境后应开新 run，不把原记录改成成功。没有完成 checkpoint 的遗留 case 会写 `_retryN` 目录。

---

## 6. 指标定义（实现见 `audio_watermark/metrics.py`）

- 帧真值：攻击 mask 与帧任意位置有交集即为正；填充帧不参与帧级统计。
- `recall = TP/(TP+FN)`；`fpr = FP/(FP+TN)`（**不是 1−recall**）；precision、F1、IoU 单独计算。
- 组真值：该逻辑组中有任何被改帧；组预测为是否超过恢复阈值。组级统计与帧级不同，不能混用。
- `embedding_snr_db`：嵌入前已预处理音频 vs **写盘回读**后的水印音频。
- `recovered_snr_db`：原长度范围内的全局恢复 SNR（与论文表 3 同口径）；`region_gain_db`：仅被修改采样点上的恢复后 SNR 减恢复前 SNR。**全局分数高不代表损坏区恢复好。**
- `channel_ber`：接收音频提取的参考位串与**存储后的干净水印**提取结果比较，用于通道诊断，不是对所有嵌入 payload 位的零误码保证。
- 无攻击/良性处理的真值全负，recall/IoU 可能无定义，保存 `null`/CSV 空白，**不会填 0 或 100% 冒充测量**；SNR 无穷或无信号功率时同样存 `null`。
- PESQ/STOI 只对 speech 类且启用 `speech_metrics`；PESQ 显式在 16 kHz 计算；缺包/失败有状态字段，不参与均值。不自动生成人工 MOS/ABX 分数。
- `unsupported_alignment`：长度/网格不同，不生成点对点 SNR 与定位混淆矩阵（AAC/M4A 的 ≤2048 点尾填充是唯一例外，会被自动裁剪）。

---

## 7. 科研记录要求

1. 固定样本清单与 dev/test 划分，在 test 上评估冻结参数；不要同一条录音的切片既调参又测试。
2. 失败/跳过/容量无效 case 都要计数，均值同时报告有效 n。
3. 保留不同内容、不同种子的失败案例；恢复幅度异常时不要截断听感后重新宣称高 SNR。
4. `--keep-audio` 的恢复文件是 FLOAT，可能有超出 [-1,1] 的估计值；试听先调小音量（算法不做无报告的裁剪）。
5. 正文明确替代语料与工程假设；论文均值只作有条件参考，不能当硬性验收线。
6. 只发代表性成功/失败各一例，不要只发最好看的那张图；不上传私人录音或未授权音乐。
