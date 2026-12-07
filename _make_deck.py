# -*- coding: utf-8 -*-
"""生成 9 分钟汇报 PPT（16:9，简洁版式，无模板装饰）。"""
from pathlib import Path
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.ns import qn, nsdecls
from pptx.oxml import parse_xml

FONT = "微软雅黑"
INK = RGBColor(0x1A, 0x1A, 0x1A)
BODY = RGBColor(0x33, 0x3B, 0x43)
MUTED = RGBColor(0x76, 0x80, 0x8A)
ACCENT = RGBColor(0x1F, 0x4E, 0x79)
WARN = RGBColor(0xA6, 0x37, 0x2C)
SOFT = RGBColor(0xF4, 0xF6, 0xF8)
LINE = RGBColor(0xD8, 0xDE, 0xE4)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

W, H = 13.333, 7.5
LM, CW = 0.85, 11.63          # 左边距 / 内容宽度


def set_font(run, size, bold=False, color=INK, italic=False):
    f = run.font
    f.size = Pt(size)
    f.bold = bold
    f.italic = italic
    f.name = FONT
    f.color.rgb = color
    rPr = run._r.get_or_add_rPr()
    for tag in ("a:ea", "a:cs"):
        el = rPr.find(qn(tag))
        if el is None:
            el = parse_xml('<%s %s typeface="%s"/>' % (tag, nsdecls("a"), FONT))
            rPr.append(el)
        else:
            el.set("typeface", FONT)


def tb(slide, x, y, w, h):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.TOP
    tf.margin_left = 0
    tf.margin_right = 0
    tf.margin_top = 0
    tf.margin_bottom = 0
    return tf


def para(tf, parts, size=14.5, color=BODY, line=1.25, before=0, after=0,
         first=False, align=PP_ALIGN.LEFT):
    p = tf.paragraphs[0] if first else tf.add_paragraph()
    p.alignment = align
    p.line_spacing = line
    p.space_before = Pt(before)
    p.space_after = Pt(after)
    if isinstance(parts, str):
        parts = [(parts, False, color)]
    for text, bold, col in parts:
        r = p.add_run()
        r.text = text
        set_font(r, size, bold=bold, color=col)
    return p


def no_shadow(shp):
    el = shp._element
    style = el.find(qn("p:style"))
    if style is not None:
        el.remove(style)
    spPr = el.spPr
    if spPr.find(qn("a:effectLst")) is None:
        spPr.append(parse_xml('<a:effectLst %s/>' % nsdecls("a")))


def rule(slide, y, w=CW, x=LM, color=LINE, h=0.012):
    shp = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.fill.solid()
    shp.fill.fore_color.rgb = color
    shp.line.fill.background()
    no_shadow(shp)
    return shp


def head(slide, kicker, title, page, total=13):
    tf = tb(slide, LM, 0.46, CW, 0.3)
    para(tf, kicker, size=10.5, color=MUTED, first=True)
    tf2 = tb(slide, LM, 0.76, CW, 1.0)
    para(tf2, title, size=24.5, color=INK, line=1.18, first=True)
    rule(slide, 1.86)
    footer(slide, page, total)


def footer(slide, page, total=13, label="N036 · 基于压缩感知的音频半脆弱水印复现"):
    tf = tb(slide, LM, 6.98, 7.0, 0.25)
    para(tf, label, size=9, color=MUTED, first=True)
    tf2 = tb(slide, LM + CW - 0.9, 6.98, 0.9, 0.25)
    para(tf2, "%02d / %02d" % (page, total), size=9, color=MUTED, first=True,
         align=PP_ALIGN.RIGHT)


def notes(slide, text):
    slide.notes_slide.notes_text_frame.text = text


def clean_table(slide, x, y, widths, rows, row_h=0.44, head_h=0.46,
                head_size=12.5, body_size=12.5, align_center=True):
    nrows, ncols = len(rows), len(rows[0])
    gf = slide.shapes.add_table(nrows, ncols, Inches(x), Inches(y),
                                Inches(sum(widths)), Inches(head_h + row_h * (nrows - 1)))
    tbl = gf.table
    tbl.first_row = False
    tbl.horz_banding = False
    tblEl = gf._element.graphic.graphicData.tbl
    tblPr = tblEl.tblPr
    tblPr.set("firstRow", "0")
    tblPr.set("bandRow", "0")
    old = tblPr.find(qn("a:tableStyleId"))
    if old is not None:
        tblPr.remove(old)
    tblPr.append(parse_xml(
        '<a:tableStyleId %s>{2D5ABB26-0587-4C30-8999-92F81FD0307C}</a:tableStyleId>' % nsdecls("a")))
    for i, wd in enumerate(widths):
        tbl.columns[i].width = Inches(wd)
    for r, row in enumerate(rows):
        tbl.rows[r].height = Inches(head_h if r == 0 else row_h)
        for c, val in enumerate(row):
            cell = tbl.cell(r, c)
            cell.fill.solid()
            cell.fill.fore_color.rgb = ACCENT if r == 0 else (WHITE if r % 2 == 1 else SOFT)
            cell.margin_left = Inches(0.12)
            cell.margin_right = Inches(0.12)
            cell.margin_top = Inches(0.05)
            cell.margin_bottom = Inches(0.05)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf = cell.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER if (align_center and c > 0) else PP_ALIGN.LEFT
            if isinstance(val, tuple):
                text, col = val
            else:
                text, col = str(val), (WHITE if r == 0 else INK)
            run = p.add_run()
            run.text = text
            set_font(run, head_size if r == 0 else body_size,
                     bold=(r == 0), color=col)
    return gf


def stat(slide, x, y, w, number, label, sub=None):
    tf = tb(slide, x, y, w, 0.75)
    para(tf, number, size=40, color=ACCENT, line=1.0, first=True)
    tf2 = tb(slide, x, y + 0.72, w, 0.3)
    para(tf2, label, size=13, color=BODY, first=True)
    if sub:
        tf3 = tb(slide, x, y + 1.05, w, 0.5)
        para(tf3, sub, size=10.5, color=MUTED, line=1.2, first=True)


def card(slide, x, y, w, h, title, body, title_size=14, body_size=13, title_color=ACCENT):
    shp = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.fill.solid()
    shp.fill.fore_color.rgb = SOFT
    shp.line.fill.background()
    no_shadow(shp)
    tf = tb(slide, x + 0.24, y + 0.22, w - 0.48, h - 0.44)
    para(tf, title, size=title_size, color=title_color, line=1.25, first=True)
    para(tf, body, size=body_size, color=BODY, line=1.4, before=8)


prs = Presentation()
prs.slide_width = Inches(W)
prs.slide_height = Inches(H)
BLANK = prs.slide_layouts[6]


def new_slide():
    return prs.slides.add_slide(BLANK)


# ---------------------------------------------------------------- 1 封面
s = new_slide()
rule(s, 0.0, w=W, x=0, color=ACCENT, h=0.09)
tf = tb(s, LM, 1.55, CW, 0.4)
para(tf, "课程大作业 · 论文复现与工程化实践", size=13, color=MUTED, first=True)
tf = tb(s, LM, 2.05, CW, 1.5)
para(tf, "基于压缩感知的音频半脆弱水印", size=40, color=INK, line=1.15, first=True)
para(tf, "篡改检测与恢复：算法复现、根因溯源与系统交付", size=21.5, color=BODY, line=1.3, before=10)
rule(s, 4.15, w=2.2, x=LM, color=ACCENT, h=0.035)
tf = tb(s, LM, 4.45, CW, 1.2)
para(tf, [("王俊贤 · 何雨晨", True, INK)], size=15, first=True)
para(tf, "2026 年 12 月", size=13, color=MUTED, before=6)
tf = tb(s, LM, 5.95, CW, 1.0)
para(tf, "Hu et al., A semi fragile watermarking algorithm based on compressed sensing applied for "
         "audio tampering detection and recovery, Multimedia Tools and Applications, 2022, 81: 17729–17746",
     size=9.5, color=MUTED, line=1.3, first=True)
para(tf, [("代码仓库  ", False, MUTED), ("github.com/yuluo-xc/N036_audio_lab", False, ACCENT),
          ("      在线演示  ", False, MUTED), ("http://124.70.92.208:8000", False, ACCENT)],
     size=10, line=1.5, before=6)
notes(s, "20 秒开场：大家好，我们复现的是 2022 年发表在 MTAP 的一篇音频半脆弱水印论文。"
         "它的目标很直接——在接收端没有原音频的情况下，同时回答三个问题：音频被改了吗、改在哪几帧、能不能把内容恢复出来。\n"
         "讲者建议：何雨晨（开场与演示），王俊贤（原理、实验与分析），按实际分工调整。")

# ---------------------------------------------------------------- 2 核心结论
s = new_slide()
head(s, "核心结论", "系统完整跑通并落地，且把“为何与论文不同”彻底讲透", 2)
items = [
    ("可运行的完整系统",
     "从零实现 7 步核心链路，封装 3 套预设、CLI 与 Web 交互前端，完成华为云 ECS 实测部署，41 项自动测试全部通过。",
     ACCENT),
    ("检测与定位：全面达成",
     "190 个正式篡改案例下，帧级召回率达 1.000、干净音频误报率为 0.000，20 ms 精度内实现“零漏检、零虚警”。",
     ACCENT),
    ("内容恢复：定量查明瓶颈",
     "20% 破坏实测全局 SNR 7.25 dB（论文报 40.45 dB）。根因不是方程欠定，而是 8 bit 量化误差被病态子矩阵放大约 200 倍。",
     WARN),
    ("半脆弱性：揭示论文盲区",
     "论文只报 BER 不报误报率，掩盖了“BER = 0.12 仍会在逐位校验下几乎帧帧报警”的问题；我们据此提出了分离载荷等改进方案。",
     WARN),
]
x0, y0, wide, gap = LM, 2.15, 5.62, 0.42
for i, (t, b, col) in enumerate(items):
    cx = x0 + (i % 2) * (wide + gap)
    cy = y0 + (i // 2) * 2.25
    card(s, cx, cy, wide, 2.02, t, b, title_size=15, body_size=12.8, title_color=col)
notes(s, "40 秒。先亮结论：我们交出的不是几段跑不通的脚本，而是一个可测试、可网页演示、已上云的完整系统。\n"
         "更关键的是，我们没有盲目美化实验数字：检测做到了 1.000 召回、0 误报；恢复与半脆弱性没达到论文水平，"
         "但我们用对照实验找到了精确的数学根因，并给出了针对性改进。")

# ---------------------------------------------------------------- 3 研究背景
s = new_slide()
head(s, "研究背景", "一张音频水印要同时回答：被改了吗、改在哪里、改前是什么", 3)
cols = [
    ("难点一 · 半脆弱两难",
     "既要对裁剪、替换等恶意编辑高度敏感，又要容忍 MP3 压缩、重采样等日常处理——比单纯的“脆弱”或“鲁棒”水印都更难平衡。"),
    ("难点二 · 组内共享指纹",
     "把每 10 帧划为一组，用压缩感知测量生成全组共享的参考值并均分嵌入；哪怕局部几帧被毁，其余完好帧依然留着“全组线索”。"),
    ("难点三 · 盲反解恢复",
     "接收端不需要原录音：发现损坏帧后，直接收集完好帧提取出的参考值，减去已知分量、解线性方程组，反推出缺失帧的频谱系数。"),
]
wcol = 3.62
for i, (t, b) in enumerate(cols):
    cx = LM + i * (wcol + 0.38)
    tf = tb(s, cx, 2.15, wcol, 0.35)
    para(tf, "%02d" % (i + 1), size=11, color=ACCENT, first=True)
    tf = tb(s, cx, 2.45, wcol, 0.4)
    para(tf, t, size=16.5, color=INK, first=True)
    rule(s, 2.95, w=wcol, x=cx, color=ACCENT, h=0.02)
    tf = tb(s, cx, 3.10, wcol, 2.25)
    para(tf, b, size=13, color=BODY, line=1.48, first=True)
tf = tb(s, LM, 5.75, CW, 0.95)
para(tf, [("论文汇报的基准条件（引用值，非本工程实测）：", True, INK),
          ("6 类私有音频共 6000 条（44.1 kHz / 5 s），报告嵌入 SNR 45.55 dB、PESQ > 4.48，20% 破坏下恢复 SNR 40.45 dB。",
           False, BODY)], size=12.5, line=1.5, first=True)
notes(s, "45 秒。先解释为什么音频内容保护这么难：普通水印要么一碰就碎、要么怎么剪都不报警，"
         "而半脆弱自恢复水印既要精确定位，又要靠压缩感知把整组信息冗余到每一帧里。\n"
         "最后提一句论文的基准数据，并强调作者未开源代码和 6000 条私有语料。")

# ---------------------------------------------------------------- 4 算法原理
s = new_slide()
head(s, "方法与实现", "并行双支路与七步链路：生成紧凑指纹、盲校验定位、线性反解恢复", 4)
steps = [
    ("1  分帧与置乱", "约 20 ms 切帧、10 帧成组；按共享种子随机打乱分组，防止连续剪切一次性打穿整组"),
    ("2  DCT 压缩", "对每帧做正交 DCT 取前 M 个低频系数，拼成组特征向量 v（仅提取特征，不串行改写信号）"),
    ("3  高斯测量", "共享种子生成行归一化矩阵 A，计算 r = A·v 得到整组 k 个压缩测量值，均分到各帧"),
    ("4  标量量化", "将参考值量化为 8/10 bit 整数作为恢复水印 W；再与伪随机流异或生成定位水印 L = W ⊕ R"),
    ("5  双通道嵌入", "2/3 级 DWT 下，高频细节子带写入 W（易碎敏感），低频近似子带写入同步码、组号与 L"),
    ("6  盲检测定位", "接收端重建同款分组与 PRNG 流，逐帧检验 W' ⊕ L' ⊕ R == 0 及帧头完整性，精准标出坏帧"),
    ("7  组级反解", "收集完好帧参考值建立消元方程组，通过 LASSO 求解缺失帧的 DCT 系数并 IDCT 重建波形"),
]
y = 2.04
for i, (t, b) in enumerate(steps):
    yy = y + i * 0.64
    tf = tb(s, LM, yy, 1.85, 0.3)
    para(tf, t, size=13, color=ACCENT, first=True)
    tf = tb(s, LM + 1.95, yy - 0.02, 7.35, 0.56)
    para(tf, b, size=12.2, color=BODY, line=1.35, first=True)
box = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(9.82), Inches(2.05), Inches(2.68), Inches(4.45))
box.fill.solid()
box.fill.fore_color.rgb = SOFT
box.line.fill.background()
no_shadow(box)
tf = tb(s, 10.02, 2.25, 2.28, 4.1)
para(tf, "论文留白与工程假设", size=13, color=ACCENT, line=1.3, first=True)
para(tf, "原文未公开观测数 k、截断数 M、量化步长 q/Rmax、可逆嵌入算子、选位同步机制及求解器。",
     size=11.2, color=BODY, line=1.48, before=8)
para(tf, "我们采用双格 QIM、密钥化选位、FISTA-L1（LASSO）等假设 A-01～A-10 补齐链路，并在文档中逐条声明。",
     size=11.2, color=MUTED, line=1.48, before=10)
notes(s, "60 秒。这是核心技术页：重点提醒评委两个关键设计——第一，DCT 取指纹和 DWT 写水印是发送端的两条并行分支；"
         "第二，恢复本质上是用完好帧的参考值去解一个线性方程组。\n"
         "右边框坦诚交代论文没有写清的参数细节，我们全部显式化为 A-01 到 A-10。")

# ---------------------------------------------------------------- 5 工程化体系
s = new_slide()
head(s, "工程落地", "不止于实验脚本：高内聚模块、严格隔离评测与云端可演示服务", 5)
rows = [
    ("算法与预设层", "20 个模块（2,669 行）；内置 paper_faithful（贴近论文）/ best_recovery（强恢复）/ best_balanced（综合推荐）三套预设"),
    ("严格盲接收设计", "检测与恢复入口仅接收音频与配置元数据，绝不接触原录音与攻击掩码；遇到删插越界主动拒识，不伪造结果"),
    ("可追溯实验引擎", "11 套实验套件覆盖 190 例主评测与 777 例全量验证；支持指纹校验断点续跑、code_hash 与样本哈希留痕"),
    ("自动化测试守卫", "41 项 pytest 测试覆盖核心算法原语、独立子进程盲检测、dev/test 划分防泄漏守卫与 Web API 安全校验"),
    ("交互与云端部署", "提供 CLI、FastAPI 网页演示界面（含波形/频谱四联图）及 Ubuntu 一键部署脚本，已部署于华为云 ECS"),
]
y = 2.08
for i, (t, b) in enumerate(rows):
    yy = y + i * 0.80
    tf = tb(s, LM, yy, 2.25, 0.35)
    para(tf, t, size=13.5, color=INK, first=True)
    tf = tb(s, LM + 2.35, yy, 8.95, 0.56)
    para(tf, b, size=12.4, color=BODY, line=1.35, first=True)
    if i < len(rows) - 1:
        rule(s, yy + 0.64, w=11.4, x=LM, color=LINE, h=0.008)
tf = tb(s, LM, 6.22, CW, 0.45)
para(tf, [("华为云在线演示  ", False, MUTED), ("http://124.70.92.208:8000", False, ACCENT),
          ("（用户名 n036）  ·  开源仓库  ", False, MUTED),
          ("github.com/yuluo-xc/N036_audio_lab", False, ACCENT)], size=11.5, first=True)
notes(s, "40 秒。讲工程质量：很多人复现论文只写一个跑一次的脚本，而我们搭了一整套可复核的工程系统：\n"
         "盲接收隔离保证评测公平，断点续跑与哈希指纹保证每个实验数字都能追根溯源，最后还上线了网页和云服务。")

# ---------------------------------------------------------------- 6 实验设计
s = new_slide()
head(s, "实验设计", "在公开替代语料上建立对照，保证每项指标都可复核", 6)
clean_table(
    s, LM, 2.05, [2.35, 9.28],
    [["评测维度", "本次实验配置与规范"],
     ["替代语料与隔离", "LibriSpeech 公开语音子集（dev 65 段 / test 24 段，按说话人严格隔离）+ CET4 听力 13 段，统一 44.1 kHz PCM16"],
     ["攻击与处理套件", "恶意篡改（区间置零、噪声替换、随机帧损坏）+ 良性处理（增益、加噪、低通、重采样、MP3/AAC/Opus）+ 删插"],
     ["实验规模", "主篡改评估 190 例；消融 48 例；鲁棒性 15 例；阈值对比 10 例；三预设跨语料全量验证 777 例"],
     ["多维指标体系", "帧级召回 / 误报率、全局恢复 SNR、损坏区局部增益、通道 BER、对数谱距离 LSD、STOI 试测"],
     ["复现与运行环境", "Windows 11 + Python 3.12（纯 CPU、BLAS 单线程），固定随机种子，所有失败与跳过案例均如实记入统计"]],
    row_h=0.78, head_h=0.46, align_center=False)
tf = tb(s, LM, 6.32, CW, 0.55)
para(tf, "客观偏差声明：替代语料样本量与频宽（16 kHz 上采样）不同于作者 6000 条私有语料；真实删插导致长度变化超过裁剪限度时返回 unsupported_alignment。",
     size=11.2, color=MUTED, line=1.4, first=True)
notes(s, "45 秒。讲实验严谨性：首先我们用说话人隔离避免了数据泄漏；其次同时使用两个独立语料（LibriSpeech 和 CET4）；"
         "最后我们把所有局限摆在台面上，比如 16 kHz 上采样的限制和删插不盲重同步的边界。")

# ---------------------------------------------------------------- 7 检测结果
s = new_slide()
head(s, "基准结果 · 检测与定位", "篡改检测全面达标：190 个正式案例实现零漏检、零误报", 7)
stat(s, LM, 2.25, 3.2, "1.000", "帧级召回率（10%–60% 破坏）")
stat(s, LM + 3.55, 2.25, 3.2, "0.000", "干净音频误报率（FPR）")
clean_table(
    s, LM, 4.55, [2.35, 1.35, 1.35, 1.35, 1.35],
    [["破坏比例", "10%", "20%", "50%", "60%"],
     ["帧级召回率", "1.000", "1.000", "1.000", "1.000"],
     ["帧级误报率", "0.000", "0.000", "0.000", "0.000"]],
    row_h=0.46, head_h=0.44, head_size=12, body_size=12)
tf = tb(s, 8.85, 4.50, 3.6, 2.15)
para(tf, "结果解读", size=13.5, color=INK, first=True)
para(tf, "• 覆盖随机帧、置零、替换三类攻击共 180 个受袭案例与 10 个干净对照，全部精确命中 20 ms 帧边界。",
     size=11.2, color=BODY, line=1.45, before=6)
para(tf, "• 注意区分：帧级全部检出不等于组级都会恢复——当一组内坏帧数未超过恢复阈值 δ=3 时，系统会按策略跳过恢复。",
     size=11.2, color=BODY, line=1.45, before=6)
notes(s, "40 秒。检测部分的结果非常漂亮：在 190 个正式案例里，无论破坏 10% 还是 60%，召回率都是 1.000，误报率都是 0.000。\n"
         "这里顺便区分一下“帧级定位”和“组级恢复阈值”，避免把按策略跳过恢复误以为是漏检。")

# ---------------------------------------------------------------- 8 恢复结果
s = new_slide()
head(s, "基准结果 · 内容恢复", "恢复效果显著低于论文：20% 破坏下全局 SNR 为 7.25 dB（论文 40.45 dB）", 8)
clean_table(
    s, LM, 2.05, [2.0, 2.35, 2.35, 2.55, 2.35],
    [["破坏比例（随机帧）", "论文表 3 SNR", "实测全局 SNR", "损坏区局部增益", "与论文偏差"],
     ["10%", "42.40 dB", "10.19 dB", "+0.030 dB", "−32.2 dB"],
     ["20%", "40.45 dB", "7.25 dB", "+0.050 dB", "−33.2 dB"],
     ["50%", "29.95 dB", "3.27 dB", "+0.123 dB", "−26.7 dB"],
     ["60%", "17.98 dB", "2.58 dB", "+0.115 dB", "−15.4 dB"]],
    row_h=0.60, head_h=0.58, head_size=12, body_size=12.5)
tf = tb(s, LM, 5.25, CW, 0.85)
para(tf, [("口径说明：", True, INK),
          ("表中“实测全局 SNR”与论文表 3 同为整段音频口径（包含未损坏区域）；而剥离未损部分后，“损坏区局部增益”仅 +0.03～+0.12 dB，"
           "说明基线恢复段虽已填充，但听感上仍接近噪声，未能真正还原原始语音。", False, BODY)],
     size=11.5, line=1.45, first=True)
tf = tb(s, LM, 6.28, CW, 0.55)
para(tf, [("核心问题：", True, WARN),
          ("常规网格调参与切换求解器最多仅改善约 1 dB，无法解释 30 dB 以上的巨大差距——真正的病根是什么？",
           False, BODY)], size=12.5, line=1.4, first=True)
notes(s, "45 秒。我们坦诚展示恢复结果与论文的巨大落差：20% 破坏下实测全局 7.25 dB，局部损坏区几乎没有净增益。\n"
         "为什么消融实验调了各种参数也只提升 1 dB？下一页我们用定量实验揭晓真正的根因。")

# ---------------------------------------------------------------- 9 根因溯源
s = new_slide()
head(s, "深入分析 · 恢复根因", "主因不是方程欠定，而是 8 bit 量化误差被病态子矩阵放大约 200 倍", 9)
rows = [
    ("打破“欠定”直觉", "损坏 1 帧时是 90 个方程解 88 个未知量（超定系统），按理应有精确解，但实测解误差仍高达 119%–158%。"),
    ("病态子矩阵放大", "完整测量矩阵 A 很健康（条件数 1.95）；但抽出受损帧对应列后，90×88 子矩阵接近方阵，条件数飙至 134、伪逆范数达 201.5。"),
    ("真值 vs 量化决定性对照", "同一组超定方程：改用无量化真值参考值可实现 0.0000% 完美重建（~55 dB）；换成 8 bit 量化值误差瞬间炸到 158%。"),
    ("位宽缩放规律", "固定其他条件只提高参考值位宽（6→16 bit），每增加 2 bit 解误差约降 5 倍——12 bit 降至 21%，16 bit 降至 2%。"),
]
y = 2.08
for i, (t, b) in enumerate(rows):
    yy = y + i * 0.98
    tf = tb(s, LM, yy, 3.15, 0.35)
    para(tf, t, size=12.8, color=ACCENT, first=True)
    tf = tb(s, LM + 3.3, yy - 0.03, 8.2, 0.72)
    para(tf, b, size=12.4, color=BODY, line=1.4, first=True)
    if i < len(rows) - 1:
        rule(s, yy + 0.80, w=11.3, x=LM, color=LINE, h=0.008)
tf = tb(s, LM, 6.20, CW, 0.6)
para(tf, "结论：8 bit 量化带来了 8.47% 的基底误差，经病态子矩阵放大 200 倍后摧毁了恢复质量；这揭示了论文 40 dB 结论隐含的高精度前提。",
     size=12.2, color=INK, line=1.4, first=True)
notes(s, "50 秒。这是我们整份报告最有含金量的一页。过去大家直观觉得恢复差是因为“欠定”，\n"
         "但我们做了一个坏 1 帧的超定对照：用真实浮点参考值能做到 0% 误差完美恢复，一换成 8 bit 量化就炸到 158%。\n"
         "原因在于 90×88 的子矩阵接近方阵，最小奇异值塌到 0.0045，把 8% 的量化误差放大了 200 倍。")

# ---------------------------------------------------------------- 10 判据漏洞
s = new_slide()
head(s, "深入分析 · 判据盲区", "论文只报 BER 不报误报率，掩盖了“正常转码也会几乎帧帧报警”", 10)
rows = [
    ("论文表 4 的盲区", "论文报告 MP3 64 kbps 下 BER = 0.12，并据此宣称鲁棒性优异，但全文从未报告转码后的误报率（FPR）。"),
    ("逐位判据的数学必然", "检测要求每帧 80 bit 全部满足 W' ⊕ L' ⊕ R = 0：即使按 BER = 0.12，单帧全对概率仅 (1−0.12)⁸⁰ ≈ 3.6×10⁻⁵（99.996% 误报）。"),
    ("真实语音实测结果", "对未篡改音频做 MP3 64 kbps 转码或 8 kHz 重采样，基线方案误报率均为 100%；调强或调弱步长 α 都无法挽救。"),
    ("物理机理与阈值死结", "MP3 全频带噪声将 80 bit 毁为近随机（平均错 37.7 位，与真篡改 39.1 位重叠），无法靠放宽 XOR 容差区分，必须换锚点。"),
]
y = 2.08
for i, (t, b) in enumerate(rows):
    yy = y + i * 0.98
    tf = tb(s, LM, yy, 2.95, 0.35)
    para(tf, t, size=12.8, color=ACCENT, first=True)
    tf = tb(s, LM + 3.10, yy - 0.03, 8.40, 0.72)
    para(tf, b, size=12.4, color=BODY, line=1.4, first=True)
    if i < len(rows) - 1:
        rule(s, yy + 0.80, w=11.3, x=LM, color=LINE, h=0.008)
tf = tb(s, LM, 6.20, CW, 0.6)
para(tf, "工程启示：评价半脆弱水印不能只看 BER，必须同时公布“良性处理下的误报率”与“恶意篡改下的召回率”。",
     size=12.2, color=INK, line=1.4, first=True)
notes(s, "45 秒。这一页讲我们发现的另一个真实工程问题：论文说 MP3 64k 误码率只有 0.12，听起来不错，\n"
         "但算一下 0.88 的 80 次方，等于 2.8 万帧里才有一帧不报警！而且真篡改和 MP3 都会把参考位打成随机噪声，简单放宽阈值也区分不开。")

# ---------------------------------------------------------------- 11 改进与取舍
s = new_slide()
head(s, "改进与取舍", "提出四项结构性改进并全量验证，同时如实记录已证伪探索", 11)
clean_table(
    s, LM, 2.02, [3.15, 4.95, 3.53],
    [["改进方案（固化于 best_balanced）", "全量对照效果（test / CET4）", "代价与适用边界"],
     ["3 级 DWT 分离载荷 + 大 M (110)", "20% 破坏增益提至 +1.94 / +10.21 dB；8k 重采样误报降至 27.4% / 10.0%；16k 降至 0% / 3.3%", "嵌入 SNR 降至 22.33 / 26.40 dB；方程规模扩至 400×1100"],
     ["测量矩阵 QR 行正交化", "全量稳定正收益：test +0.04 dB，CET4 +0.21 dB，召回与误报保持不变", "几乎零额外计算开销"],
     ["盲编码增益搜索 blind_codec_gain", "MP3 128 kbps 误报大幅压低：49.1% → 11.4%（test）、60.9% → 17.5%（CET4）", "仅针对 128 kbps 有效；64 kbps 仍约 72%，AAC 无效"],
     ["AAC 尾填充自动裁剪 & 电平归因", "AAC 100% 拒识变为可对齐；查明 RMS 差异（0.036 vs 0.068）决定增益与 45 dB SNR 差异", "裁剪 ≤2048 点仅解决对齐，不消除低码率高误报"]],
    row_h=0.84, head_h=0.46, head_size=11.8, body_size=11.3, align_center=False)
tf = tb(s, LM, 6.08, CW, 0.78)
para(tf, [("已证伪并放弃的探索（6 样本以上对照）：", True, INK),
          ("论文式大能量选位在干净音频上 100% 误报（必须用 keyed）；VAD 门控导致召回跌至 0.28；"
           "邻帧高频插值引入尖锐伪影（−2.04 dB）；IRL1（−4.23 dB）与 1024 长帧（−6.38 dB）均退化。", False, BODY)],
     size=11.3, line=1.45, first=True)
notes(s, "50 秒。针对前面找到的两大病根，我们提出了四项切实有效的改进并整合成 best_balanced 预设：\n"
         "一是用 3 级 DWT 的 cA3 单独保护 24 bit 检测码，同时把 DCT 测量覆盖到 0–2.7 kHz 人声辨词核心区；\n"
         "二是加上 QR 正交化和针对 MP3 的盲增益搜索，把 128k 误报压到 11%~17%。失败的尝试我们也全部保留记录，边界清清楚楚。")

# ---------------------------------------------------------------- 12 局限与总结
s = new_slide()
head(s, "边界与总结", "把“纸面复现”做成“边界清晰、结论可信的工程验证”", 12)
rows = [
    ("当前能力边界", "真实删除/插入会破坏固定帧网格，系统明确返回 unsupported_alignment；MP3/AAC 64 kbps 低码率半脆弱性尚未攻克。"),
    ("评测与部署范围", "基于 LibriSpeech 与 CET4 替代语料（STOI 已试测 9 例，未装 PESQ 且未做人工 ABX/MOS）；云端为单实例 HTTP 演示环境。"),
    ("可解释的差异归因", "不仅解释了恢复失败的数学放大链（~200×），也用实测语料 RMS 电平差异解释了论文 45.55 dB 嵌入 SNR 的来源。"),
    ("最终总结", "篡改检测与帧级定位高度可靠；恢复精度受限于量化位宽与病态矩阵；评价半脆弱算法必须兼顾误报率与有损转码场景。"),
]
y = 2.08
for i, (t, b) in enumerate(rows):
    yy = y + i * 0.96
    tf = tb(s, LM, yy, 2.55, 0.35)
    para(tf, t, size=12.8, color=ACCENT if i < 3 else INK, first=True)
    tf = tb(s, LM + 2.70, yy - 0.03, 8.80, 0.72)
    para(tf, b, size=12.4, color=BODY, line=1.4, first=True)
    if i < len(rows) - 1:
        rule(s, yy + 0.78, w=11.4, x=LM, color=LINE, h=0.008)
tf = tb(s, LM, 6.22, CW, 0.5)
para(tf, "核心价值：不掩盖差距、不伪造指标——每一个有效边界都有控制实验支撑，每一个失败结论都有定量溯源。",
     size=12.5, color=INK, line=1.4, first=True)
notes(s, "40 秒。收尾讲清楚我们的科学态度：哪里能用、哪里不能用、为什么不能用，全部有代码和实验数据兜底。\n"
         "接下来我们花 1 分钟直接看网页现场演示。")

# ---------------------------------------------------------------- 13 现场演示
s = new_slide()
head(s, "现场演示", "在线 Web 实验室：准备音频 → 模拟篡改 → 盲检测与恢复", 13)
steps = [
    ("1  嵌入水印", "点击“使用合成示例”快速生成测试音频，或上传一段 5 秒 WAV/FLAC 选择预设嵌入"),
    ("2  模拟篡改", "选择“指定区间置零（0.3–0.6 s）”或“随机帧损坏 20%”，实时生成被攻击音频"),
    ("3  检测与恢复", "查看 20 ms 帧级定位明细表、在线对比四段试听音频，以及波形与 STFT 频谱四联图"),
]
for i, (t, b) in enumerate(steps):
    yy = 2.2 + i * 0.96
    tf = tb(s, LM, yy, 2.25, 0.35)
    para(tf, t, size=13.8, color=ACCENT, first=True)
    tf = tb(s, LM + 2.35, yy, 4.75, 0.72)
    para(tf, b, size=12.2, color=BODY, line=1.4, first=True)
box = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(8.1), Inches(2.2), Inches(4.38), Inches(3.55))
box.fill.solid()
box.fill.fore_color.rgb = SOFT
box.line.fill.background()
no_shadow(box)
tf = tb(s, 8.35, 2.42, 3.88, 3.15)
para(tf, "演示入口", size=13, color=INK, first=True)
para(tf, "http://124.70.92.208:8000", size=12.5, color=ACCENT, before=10, line=1.4)
para(tf, "华为云 ECS 在线服务（用户名 n036，口令由部署者维护）", size=11, color=MUTED, before=6, line=1.35)
para(tf, "离线备用：本地双击或命令行运行 03_web.cmd（http://127.0.0.1:8000），断网可用", size=11.5, color=BODY, before=16, line=1.4)
tf = tb(s, LM, 6.02, CW, 0.7)
para(tf, "感谢聆听，欢迎各位老师和同学提问交流", size=20, color=INK, first=True)
notes(s, "60 秒现场演示：优先用华为云公网页面走一遍合成示例（30 秒内出图和音频对比）；"
         "如现场网络波动，立刻切到本地 03_web.cmd，同样零外部依赖完成全部演示。")

out_path = Path(__file__).with_name("N036_汇报.pptx")
prs.save(str(out_path))
print("slides:", len(prs.slides))
print("saved:", out_path)
