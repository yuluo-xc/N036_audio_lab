# 论文映射与实现假设说明

本文档说明本项目复现论文（Hu et al., *Multimedia Tools and Applications*, 2022, 81: 17729–17746）时的**设计对应关系**、**工程假设**与**边界定义**。由于作者未公开源码、私有语料及部分参数细节，本实现严格保留论文主结构，并在信息缺口处采用显式假设（`A-01`～`A-10`）补全，便于学术汇报与独立核查。

---

## 1. 论文主流程与本实现的对应关系

本工程按论文第 3–4 节实现了完整链路。按论文原叙可归纳为下面七个环节（本报告 §2.3–§2.4 将其进一步拆为 11 个步骤，第 1–7 步对应发送端、第 8–11 步对应接收端）：

1. **分帧与分组**：将音频按固定帧长切片，每 `m = 10` 帧划为一组，末尾补零对齐；
2. **DCT 压缩表示**：对每帧做正交归一化 DCT-II，截断保留低频系数，组内拼接为向量 $v$；
3. **压缩感知测量**：由共享随机种子生成行归一化高斯测量矩阵 $A$，计算参考值 $r = A v$；
4. **量化与编码**：对参考值做标量量化并按帧分配，同时计算定位载荷 $L = W \oplus R$；
5. **多级 DWT 嵌入**：在细节子带写入恢复参考水印 $W$，在低频近似子带写入同步/检测码与定位信息（`best_recovery` 采用分离存放策略 `split_payload`）；
6. **盲检测与帧级定位**：接收端仅凭音频与配置参数提取水印，通过一致性校验定位篡改帧并统计组内损伤；
7. **组级恢复与重建**：利用完好帧的参考值构建线性方程组，扣除已知分量后反解损坏帧的 DCT 系数，经 IDCT 重建并回填。

> **关于分组映射**：代码通过 `frame_order()` 维护逻辑槽位与时间轴帧的双向映射，所有输出报表与波形/频谱图均按原始时间轴展示。三套正式预设默认采用**置乱分组**（`grouping="permuted"`），使同一恢复组的成员分散在不同时间位置，从而避免连续剪切篡改瞬间摧毁整组；`contiguous`（连续分组）与 `strided`（跨步分组）模式保留用于消融与对比实验。

---

## 2. 论文缺口与工程假设总表（A-01～A-10）

下表列出论文原文给出条件与未公开细节之处所采用的实现规格（详见 `audio_watermark/config.py` 与 `audio_watermark/presets/*.json`）：

| 编号 | 设计项 | 本工程实现规格 | 原文依据与缺口说明 |
|---|---|---|---|
| **论文基准** | 采样率、帧长、组大小 | `sr = 44100 Hz`，20 ms/帧，`m = 10` 帧/组 | 论文 §5.1 明确给出 44,100 Hz、20 ms、10 帧/组 |
| **A-01** | 每组参考值数量 $k$ | `paper_faithful`：100；`best_balanced`：160；`best_recovery`：400（均分至 10 帧） | 原文未给出 $k$ 的具体数值 |
| **A-02** | DCT 保留系数数 $M$ | 按 `round(dct_keep_ratio × frame_len)` 保留前 $M$ 项：`paper_faithful` 88（0.10）、`best_balanced` 44（0.05）、`best_recovery` 110（0.125） | 原文未明确保留系数的比例与具体范围 |
| **A-03** | Eq.(13) 恢复求解器 | 支持 `lstsq` / `omp` / `ridge` / `lasso`（FISTA-L1）/ `irl1` 五种；三套预设均采用 `lasso`（经实测在超定与欠定下综合最优） | 原文 Eq.(13) 未指定数值求解算法 |
| **A-04** | 系数嵌入与提取算子 | 双格点抖动调制 QIM（步长 $\alpha = 0.01$：bit 0 量化至 $k\alpha$，bit 1 至 $k\alpha + \alpha/2$） | 原文 Fig.3 仅示意在强度 $\alpha$ 下以 $\alpha w$ 替换系数，未给出可盲逆的数学公式；QIM 属工程实现选择 |
| **A-04b** | 嵌入位置选择规则 | 三套预设默认 `index_mode = "keyed"`（由 `seed / group / slot` 派生固定伪随机位置）；代码保留 `energy` 与 `energy_rank` 供消融对比 | 原文倾向“高频大能量系数”，但 QIM 写入会改变系数值导致收发两端能量排序失配；`keyed` 确保两端选位严格同步 |
| **A-05** | 参考值比特表示 | `paper_faithful` / `best_recovery`：8 bit 有符号二进制补码；`best_balanced`：10 bit 补码 | 原文未给出比特编码与打包格式 |
| **A-06** | 标量量化与反量化 | `paper_faithful`：$q=2.5, R_{\max}=128$；`best_balanced`：$q=3.5, R_{\max}=512$；`best_recovery`：$q=3.5, R_{\max}=128$；向下取整并饱和截断，统一采用中点重建 $(t+0.5)\cdot q / R_{\max}$ | 原文 Eq.(5)(6)(9)(10) 未给参数数值，且原文 Eq.(10) 负半轴公式与 Eq.(9) 区间定义存在笔误，本实现修正为统一中点重建 |
| **A-07** | 小波基与边界模式 | `db4` 正交小波、`periodization` 边界延拓；代码同时支持 `symmetric` 模式用于对照 | 原文未指定小波基函数及边界处理方式 |
| **A-08** | 帧头与定位载荷布局 | 标准模式：7 bit 同步码 `0011011` + 16 bit 组号 + 等长 XOR 载荷 $L$；`best_recovery`（`split_payload=true`）：24 bit PRNG 动态检测码独存 `cA3`，$W$ 与 $L$ 共用细节子带 | 7 bit 同步码来自原文；组号位宽、载荷拼接布局及动态检测码为工程扩展 |
| **A-09** | 有效帧网格对齐 | `paper_faithful` / `best_balanced` 为 **884 点**（≈20.045 ms）；`best_recovery` 为 **880 点**（≈19.955 ms） | 20 ms @ 44.1 kHz 对应 882 点；因本实现要求帧长整除 $2^{\text{dwt\_level}}$ 以简化多级 DWT 系数与样本长度对齐，故采用 884（整除 4）与 880（整除 8） |
| **A-10** | 分组与伪随机流 | 填充后总帧数经固定种子排列后分组；矩阵、选位、XOR 流均按用途分域加盐（salt）派生 | 原文提及随机帧序列，未指定 PRNG 算法与域隔离方式 |
| **策略选择** | 语音恢复触发阈值 $\delta$ | 组内被标记帧数严格大于 `tamper_threshold` 时触发恢复（`paper_faithful` 为 `> 3`；`best_balanced` / `best_recovery` 设为 `0`，即只要有损坏帧即尝试恢复） | 原文提及语音阈值 $\delta=3$，但边界语义（`>` 与 `>=`）未严格界定 |

### 容量约束与预设白名单

- **容量校验**：`Config.__post_init__` 在初始化时即强制检查子带容量。例如在 2 级 DWT（884 点/帧）下，LL 子带容量为 221 系数，细节子带合计 663 系数；`paper_faithful` 下 LL 需写入 $7 + 16 + 80 = 103\text{ bit}$，细节子带写入 $80\text{ bit}$。若强行设置 $k=440$、8 bit，载荷将超出子带容量并立即抛出 `payload exceeds capacity`。
- **可用预设**：`pipeline.preset()` 仅开放 3 个经过完整测试与验证的预设：`paper_faithful`、`best_balanced`、`best_recovery`。传入其他名称将抛出 `ValueError: unknown preset`。

---

## 3. 恢复求解的数学边界

设每组 $m$ 帧中有 $z$ 帧被判为损坏，则可用有效观测方程数为 $(m - z)\cdot k / m$，待求解的 DCT 未知变量数为 $z \cdot M$：
- 在 `paper_faithful`（$m=10, k=100, M=88$）下：损坏 1 帧时为 $90$ 个方程解 $88$ 个未知量（超定）；损坏 2 帧起即变为 $80$ 个方程解 $176$ 个未知量（欠定）；损坏 5 帧时为 $50$ 个方程解 $440$ 个未知量（严重欠定）。
- **核心发现（详见 [PROJECT_REPORT.md](PROJECT_REPORT.md) §4.2）**：实验溯源证明，恢复精度偏低的首要原因**并非方程欠定**，而是 **8 bit 量化误差（约 8.47%）在接近方阵的病态子矩阵 $A_T$（条件数 $\kappa_2 \approx 134$、伪逆范数 $\approx 201.5$）下被放大约 200 倍**——即便在超定条件下，使用 8 bit 量化值也会导致 119%–158% 的解相对误差，而换用无量化真值则可实现 0.0000% 的完美重建；将位宽提升至 16 bit 可使超定误差降至 2%。

---

## 4. 盲接收边界与元数据说明

1. **严格的盲接收隔离**：接收端入口（`detect` / `recover` / `receive_file`）仅接收**待测音频**与 **`metadata.json`**。`metadata.json` 仅包含算法参数配置、版本指纹、原始/编码样本点数及嵌入前转换记录，**绝不包含原始录音、DCT 系数、参考值或攻击真值掩码**。原始信号与攻击掩码仅在离线评测函数 `evaluate_case()` 中用于计算对照指标。
2. **非完全自描述单文件**：接收端需要 `metadata.json` 中的配置与长度信息才能重建随机分组与伪随机流，因此属于“无需原始音频的盲接收端”，而非脱离任何边信息的单文件盲检测。
3. **长度变化与对齐处理**：针对 AAC/M4A 等编码器常见尾部填充，系统会自动裁剪 **$\le 2048$ 采样点**的尾部冗余以恢复帧网格对齐；对于真实删除、插入或更大长度偏差，系统将明确返回 `unsupported_alignment`，绝不伪造点对点指标或强制恢复。
4. **非密码学安全定位**：内部 PRNG 基于 `numpy.random.default_rng`，XOR 一致性校验仅用于学术算法复现与信号级定位，不构成密码学完整性认证或防对抗伪造保证。

---

## 5. 关键技术概念辨析

- **DCT 与 DWT 在发送端是并行双分支，而非串联**：同一原始音频帧同时进入 DCT 分支（生成参考值 $r$ 并量化为水印 $W$）和 DWT 分支（用 QIM 将 $W, L$ 写入小波系数）。加水印后的音频做 DCT 会有约 0.3% 的系数微变，仅轻微影响恢复阶段已知帧的 $v_R$ 代入精度，不影响检测阶段。
- **DCT 系数 vs DWT 系数的本质差异**：DCT 系数对应固定的全局频率槽位（如 $M=88$ 固定对应 0–2.17 kHz）；而 DWT 近似子带（如 `cA2`）是带有时间位置信息的局部低频采样，每个系数仍包含较宽的通带成分。因此滤除高频会让 `cA2` 各位置系数普遍偏移（实测 71.5% 超出 QIM 判决余量），无法像 DCT 那样单纯通过剔除高频索引来免疫重采样；改用 3 级 DWT 的 `cA3`（0–2.76 kHz）可将 8 kHz 重采样下的超余量系数比例大幅降至 1.8%。
- **帧级检测 vs 组级恢复的语义区分**：帧级检测只要某帧一致校验失败即标记该帧；组级阈值 $\delta$ 仅控制“该组损坏程度是否值得触发恢复”。因此组未触发恢复不代表帧级未检出篡改，评测套件（如 `threshold`）均将帧级与组级指标分别报告。
- **单帧参考恢复 vs 整段音频全局 SNR**：不能将合成信号单帧恢复 SNR 与论文针对整段音频（含 80% 未篡改区域）报告的 40.45 dB 全局 SNR 直接混比。本工程报告同时分列“全局恢复 SNR（`recovered_snr_db`）”与“损坏区局部增益（`region_gain_db`）”。

---

## 6. 代码模块映射与两层配置体系

### 模块职责（`audio_watermark/`，共 21 个模块）

| 层级 | 模块文件 | 核心函数 / 类 | 职责说明 |
|---|---|---|---|
| **配置与 I/O** | `config.py` | `Config`、`from_dict`、`fingerprint` | 参数真源、边界校验、容量校验与 SHA-256 指纹 |
| | `io.py` | `read_audio`、`write_audio`、`save_json` | libsndfile 解码（WAV/FLAC/MP3/OGG/AIFF 等）、头空间保护、WAV（PCM16/24/FLOAT）导出 |
| **信号原语** | `framing.py` | `pad_signal`、`frame_order`、`split_groups` | 补零对齐、置乱/跨步分组、时间轴与逻辑槽位映射 |
| | `transform.py` | `dct_group`、`dwt_forward`、`qim_embed` | DCT-II、多级 DWT、QIM 嵌入/提取、keyed/能量选位 |
| | `quantize.py` | `quantize`、`dequantize`、`adaptive_q` | 标量均匀量化、饱和截断与中点反量化 |
| | `cs.py` | `measurement_matrix`、`solve_unknowns` | 行归一化/QR 正交高斯矩阵、5 种稀疏/正则求解器 |
| | `watermark.py` | `prng_bits`、`location_payload`、`dynamic_detect_code` | 补码编码、XOR 定位载荷、动态检测码 |
| **算法核心** | `embed.py` | `embed_group`、`embed_signal` | 分组参考值计算与双通道 DWT 嵌入 |
| | `detect.py` | `detect_frame`、`detect_group`、`detect_signal` | 帧级校验（XOR/同步码/组号/容差）与组级阈值判定 |
| | `recover.py` | `recover_group`、`detect_and_recover` | 构建消元线性系统、求解缺失 DCT 系数与 IDCT 重建 |
| **流程与评测** | `pipeline.py` | `preset`、`embed_file`、`receive_file`、`run_case` | 单案例编排、盲接收、AAC 裁剪与盲编码增益搜索 |
| | `attacks.py` | `apply_attack`、`codec_roundtrip` | 置零、替换、随机帧、增益、噪声、重采样与 FFmpeg 编码 |
| | `metrics.py` | `snr`、`confusion`、`speech_scores`、`log_spectral_distance` | 帧/组混淆矩阵、SNR、通道 BER、LSD 与可选 STOI/PESQ |
| | `datasets.py` | `prepare_dataset` | 语料扫描、重采样、定长切段与 `manifest` 生成 |
| | `experiments.py` | `run_experiments`、`summarize`、`code_hash` | 批量调度、参数网格展开、严格断点续跑与统计汇总 |
| | `plotting.py` | `plot_case`、`plot_summary` | 波形四联图、STFT 频谱图及实验汇总曲线导出 |
| **交互入口** | `cli.py` | `main` | 10 个 CLI 子命令入口，强制 BLAS 单线程 |
| | `web.py` | `create_app`、`Operation` | FastAPI 服务、Basic 认证、单任务锁与防路径穿越下载 |
| | `platform_adapter.py` | `parse_parameters`、`run_platform_job` | 课程算法研究平台适配：`/platform/*` 参数校验、受控模拟篡改、结果文件与 `report.json` 封装 |

> **说明**：`__init__.py` 与 `__main__.py` 为包入口文件；`metrics.py` 中的 `pesq_score`/`stoi_score`、`attacks.py` 中的 `shear_segment`/`random_segment_tamper` 为保留的辅助接口，主流程内部统一调用 `speech_scores` 与 `apply_attack`。

### 两层配置架构

| 配置层 | 存放位置 | 管理内容 | 调用入口 |
|---|---|---|---|
| **算法预设层** | `audio_watermark/presets/*.json`（3 个文件） | 采样率、帧长、DWT 级数、$k/M/q/\text{bit}$ 宽、求解器、容差与增强开关 | CLI `--preset`、Web 下拉菜单、实验套件 `preset` 字段 |
| **实验套件层** | `configs/*.json`（11 个文件） | `purpose`（`tuning`/`evaluation`）、种子、线程数、变体覆盖/参数网格、攻击列表与绘图开关 | `python -m audio_watermark experiment --suite ...` |

> **可追溯性保障**：每次批量实验均会在输出目录生成 `run.json`，完整内嵌当时运行的模型配置、攻击定义、`code_hash` 与样本清单 SHA-256，确保实验参数可永久复原与独立复核。
