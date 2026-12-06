# 实现假设与论文对应

更新：2026-12-06（工程版本 0.2.0）。作者邮件已发送、未回复，下表是**自主补全，不是作者确认的参数**。论文印刷页码 17729–17746。

阅读建议：想知道"哪些是论文写明的、哪些是本实现补全的"，只看 §1–§3；想知道代码到底怎么实现的，看 §6 as-built；想复跑实验，看 [EXPERIMENTS.md](EXPERIMENTS.md)。

---

## 1. 保留的主结构

论文第 3–4 节：分帧、种子控制的帧分组 → DCT 压缩表示 → 行归一化高斯测量 `r = A·v` → 量化参考值分布到各帧 → 两级 DWT 嵌入恢复/定位信息 → 提取 + XOR 一致性检查 → 用未损帧参考值建立线性系统 → IDCT 重建损坏帧并合并。

这七步在本工程中是一一实现的，没有跳过任何一步。`frame_order` 负责逻辑槽位到时间帧的映射，所有图表按时间轴显示；默认分组是**置乱分组**（`grouping=permuted`），同一恢复组的成员可来自原时间轴的不同位置。连续分组（`grouping=contiguous`）只用于消融和兼容旧单元测试。

---

## 2. 参数规格与缺口

| ID | 项目 | 本实现 | 原文依据 / 缺口 |
|---|---|---|---|
| 论文设置 | 采样率、帧长、组大小 | 44100 Hz，20 ms/帧，10 帧/组 | §5.1 明确 44,100 Hz、20 ms、10 帧/组 |
| A-09 | 有效帧网格 | `paper_faithful` 884 点（≈20.045 ms）；`best_balanced` 用 880 点 | 20 ms 对应 882 点；884/880 是实现偏差，需被 4 整除以配合 QIM |
| A-07 | 小波/边界 | db4、periodization；支持 symmetric 对照 | 原文未给基/边界规则 |
| A-02 | DCT 压缩 | DCT-II 正交归一化，保留前 `round(dct_keep_ratio·n)` 项（`paper_faithful` 0.1→88） | 原文未明确保留哪些/多少系数 |
| A-01 | 参考值数量 k | 每组 100（`paper_faithful`）、160（`best_recovery`）、400（`best_balanced`），均分到 10 帧 | 原文未给 k 数值 |
| A-06 | 量化 | `paper_faithful` q=2.5、R_max=128；`best_recovery` q=3.5、R_max=512；floor + 饱和，重建 `(t+0.5)·q/R_max` | Eq.(5)(6)(9)(10) 需完整补全，数值未给 |
| A-05 | 参考值表示 | 8 bit / 10 bit 二进制补码 | 原文未给比特串布局 |
| A-04 | 嵌入/提取规则 | 双格 QIM，步长 α=0.01 | α 原文给出；**QIM 不是原文确认算子** |
| A-04b | 索引 | 默认由 seed/group/slot 派生固定位置（`index_mode=keyed`）；`energy` 模式按能量排序 | 正文倾向"高频大能量"、摘要表述有差异；keyed 是工程替代 |
| A-08 | 头 / 定位载荷 | 每帧 7 bit 同步码 `0011011` + 16 bit 组号 + 与参考位串等长的 XOR 载荷；`best_balanced` 另有 24 bit 动态检测码独存 cA3（`split_payload`） | 同步码来自原文；组号位数与布局是假设 |
| A-10 | 分组 / 随机流 | 全部填充帧经固定种子排列后分组；各功能随机流分域 | 原文提随机帧序列，未指定 PRNG 与重排方式 |
| A-03 | 恢复求解器 | `lstsq` / `omp` / `ridge` / `lasso` / `irl1` 五种可选（`config.py` 校验），`paper_faithful`/`best_balanced` 默认 lasso | Eq.(13) 未指定求解器；LASSO 属本工程选择 |
| 策略 | 组阈值 | 组内被标记帧数 > `tamper_threshold` 才恢复（默认 3，`best_recovery`/`best_balanced` 为 0） | 原文语音阈值语义不够清楚，`>` 与 `>=` 是本实现的明确选择 |

**容量约束（先验证再扫参）**：`paper_faithful` 下 LL 共 221 个系数，每帧需 7+16+10×8=103 bit；detail 共 663 个系数，每帧需 80 bit。k=440 + 8 bit 会超出 LL 容量，直接抛 `payload exceeds capacity`，不能硬跑。

**预设数量**：工程只有 3 个预设（`paper_faithful`、`best_recovery`、`best_balanced`），`pipeline.py` 里硬编码白名单，传其它名字会抛 `ValueError: unknown preset`。历史上的 `quick_16k`、`stable_baseline` 等 12 个诊断预设已删除，备份在 `outputs/_archive/2026-12-02/removed_presets/`，**不要**在文档里把它们写成可用预设。

---

## 3. 恢复为什么可能差（先验分析）

当 m 帧中 z 帧失效，剩余测量数 (m−z)k/m，待估 DCT 变量 zM。默认 m=10、k=100、M=88：损坏 5 帧时只有 50 个测量约束 440 个未知量。最小范数解通常不是原信号，稀疏先验也不保证高质量。

同时存在 DCT 截断、量化噪声/饱和、未损帧已嵌水印造成的估计偏差、矩阵条件数、误定位和音频格式影响。代码输出残差、欠定标记、饱和比例供分析。**不能凭方程数推断某个 SNR 是理论上限，也不能预先断言低分一定是代码错误。**

> 本工程的实测结论（报告 §4.6）：欠定性不是主因。超定时用真值参考值可完美恢复（≈+55 dB），用 8 bit 量化值则误差放大到 ~158%——量化误差被接近方阵的病态子矩阵放大了约 200 倍；提到 16 bit 时解误差降到 2%。这是定量溯源，不是猜测。

---

## 4. 盲恢复边界与元数据

`metadata.json` 只包含参数、版本、长度、存储格式与嵌入前转换记录，**不含原始录音、参考值、DCT 系数或攻击真值**。检测/恢复入口只收音频 + 这些元数据，所以是"无需原始音频的接收端"，但**不是完全自描述的单文件水印**：需要配套配置与长度才能重建随机分组。

- 长度变化：AAC/M4A 封装带来的 **≤2048 采样点尾部填充会自动裁剪**（收发两端一致），因此可以评估；更大的长度变化仍报 `unsupported_alignment`，不生成点对点 SNR。长度未变也不保证已重同步。
- 本实验用 NumPy PRNG，**不是密码学安全密钥生成器**；XOR 自洽不构成内容完整性的安全证明。不要用于法律鉴定或真实对抗环境。
- `recovered=True` 只说明估计已产生；整个组没有有效参考值时明确跳过，不会从原音频恢复。
- 原音频只用于 `evaluate_case` 计算指标，攻击 mask 只在评价层使用。

---

## 5. 对早期说法的更正（保留历史，不篡改）

- §5.1 原文清楚写 `44,100 Hz`；此前"44.1 Hz 笔误"的判断不正确。
- **882 点可以做 DWT**。要求被 4 整除是本工程简化 QIM 系数往返的选择，不是 DWT 的普遍限制；symmetric 同样能正确重建未修改信号。
- "能量排序 + QIM 失稳"是本实现组合的观察，不足以证明作者算法有同样问题。
- 默认不是"每帧 1 个定位比特"，而是每帧携带与参考水印等长的位串。
- 语音组阈值是恢复策略与组级判断的选择，不能把"组未触发恢复"当成"帧级毫无检测证据"；threshold 套件同时报告两层。
- 原文表 4 的 BER 表值，在未确认定义/单位前不能直接用来断言真实平台失败。
- "合成单帧恢复约 12 dB"不能与作者"整体音频 20% 破坏后约 40 dB"直接比较；报告分开提供整体与损坏区域指标。

---

## 6. as-built：代码到底在哪

| 模块 | 关键函数 | 职责 |
|---|---|---|
| `config.py` | `Config`、`to_dict/fingerprint/from_dict/load`、`__post_init__`（手写校验）、`from_dict` 拒未知字段 | 参数唯一真源与合法性检查 |
| `io.py` | `read_audio`、`write_audio` | PCM16/24/FLOAT 读写与元数据 |
| `framing.py` | `pad_signal`、`frame_order`、`split_groups`、`select_indices` | 补零、帧网格、置乱分组、逻辑槽位↔时间帧 |
| `transform.py` | `dct_group`、`select_indices`、`embed_bits_in_bands` | DCT-II、系数选位、DWT 子带嵌入 |
| `quantize.py` | 量化/反量化 | Eq.(5)(6)(9)(10) |
| `cs.py` | `measurement_matrix`、`omp`、`fista_l1`、`irl1`、`solve_unknowns` | 高斯测量矩阵（可 QR 行正交化）与四种求解器 |
| `watermark.py` | `prng_bits`、`location_payload`、`ll_payload`、`dynamic_detect_code` | 随机位、XOR 定位载荷、LL 载荷、24 bit 检测码 |
| `embed.py` | `embed_group`、`embed_signal` | 把参考值/定位信息嵌入 DWT 子带 |
| `detect.py` | `FrameDetection`、`GroupDetection`、`detect_signal` | 帧级判定 + 组级汇总 + 容差/检测码策略 |
| `recover.py` | `recover_group`、`detect_and_recover` | 删行建方程、求解、IDCT、按组回填 |
| `pipeline.py` | `preset`、`packet_config`、`embed_file`、`receive_file`、`attack_file`、`run_case`、`synthetic`、`fresh_directory` | 单案例全流程编排、预设白名单 |
| `experiments.py` | `run_experiments`、`summarize`、`code_hash`、`environment` | 批量实验、断点续跑、汇总与图表 |
| `attacks.py` | `AttackResult`、`apply_attack` | 攻击实现与长度变化检测 |
| `metrics.py` | `confusion`、`speech_scores` | 帧/组指标、PESQ/STOI 可选 |
| `plotting.py` | `plot_case`、`plot_summary` | 波形/频谱/汇总图 |
| `web.py` | `create_app`、`Operation` | FastAPI 应用、单任务队列、路径限制 |
| `cli.py` | `main` | 10 个子命令 |

已知冗余（保留但不再扩展）：`metrics.pesq_score`/`stoi_score`（web/demo 外无调用）、`attacks.shear_segment`/`random_segment_tamper`（仅定义处）、`pipeline.evaluate_case`/`blind_codec_gain`（仅 `run_case` 内部调用）。`examples/demo.py` 与 `02_smoke.cmd` 是 `python -m audio_watermark demo` 的等价快捷方式。

---

## 7. 两层配置：预设 vs 套件

| 层 | 位置 | 内容 | 谁加载 |
|---|---|---|---|
| 算法参数 | `audio_watermark/presets/*.json`（3 个，扁平键 + `schema_version: 2`） | sr、帧长、k/M/q/位宽、DWT 级数、求解器等 | CLI `--preset`、网页下拉、套件里的 `preset` 字段 |
| 实验编排 | `configs/*.json`（12 个） | `purpose / seed / blas_threads / subtype / speech_metrics / variants[{name,preset,overrides|grid}] / attacks[] / plots` | `experiment --suite` |

`purpose=="tuning"` 的套件只允许在 dev 划分跑；`grid` 仅用于调参，最多 64 组合/变体。每个 run 的 `run.json` 内嵌了完整 spec 与 `code_hash`，**即使对应 config 后来被归档，实验记录仍可复原配置**；这也是允许把 18 个一次性搜索 config 归档的依据（现存 5 个历史 run 的 spec 与现行 config 已不一致，重跑会得到新数字，无法逐位复现旧 run）。

---

## 8. 如何写最终报告

使用"依据论文主流程、在公开信息不足处采用假设 A-xx 实现"的表述。列出替代数据来源、采样率、真实生效帧长、k/M/q/位宽、求解器与 force 策略；论文数据单独标注引用，当前实测从 CSV 读取。

加分研究可以比较索引、分组、阈值和求解器；即使未改善，也可以解释失败原因。不能预先承诺加分、达到论文指标或"自适应/鲁棒"性质。
