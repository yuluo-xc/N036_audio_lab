# -*- coding: utf-8 -*-
"""生成 9 分钟汇报 PPT（16:9，简洁版式，无模板装饰）。"""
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


def footer(slide, page, total=13, label="N036 音频半脆弱水印复现"):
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


def card(slide, x, y, w, h, title, body, title_size=14, body_size=13):
    shp = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shp.fill.solid()
    shp.fill.fore_color.rgb = SOFT
    shp.line.fill.background()
    no_shadow(shp)
    tf = tb(slide, x + 0.22, y + 0.2, w - 0.44, h - 0.4)
    para(tf, title, size=title_size, color=ACCENT, line=1.25, first=True)
    para(tf, body, size=body_size, color=BODY, line=1.35, before=6)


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
para(tf, "课程大作业 · 论文复现", size=13, color=MUTED, first=True)
tf = tb(s, LM, 2.05, CW, 1.5)
para(tf, "基于压缩感知的音频半脆弱水印", size=40, color=INK, line=1.15, first=True)
para(tf, "篡改检测与恢复：复现、再评估与工程化", size=22, color=BODY, line=1.3, before=10)
rule(s, 4.15, w=2.2, x=LM, color=ACCENT, h=0.035)
tf = tb(s, LM, 4.45, CW, 1.2)
para(tf, [("王俊贤 · 何雨晨", True, INK)], size=15, first=True)
para(tf, "2026 年 12 月 6 日", size=13, color=MUTED, before=6)
tf = tb(s, LM, 5.95, CW, 1.0)
para(tf, "Hu et al., A semi fragile watermarking algorithm based on compressed sensing applied for "
         "audio tampering detection and recovery, Multimedia Tools and Applications, 2022",
     size=9.5, color=MUTED, line=1.3, first=True)
para(tf, [("代码  ", False, MUTED), ("github.com/yuluo-xc/N036_audio_lab", False, ACCENT),
          ("      在线演示  ", False, MUTED), ("124.70.92.208:8000", False, ACCENT)],
     size=10, line=1.5, before=6)
notes(s, "20 秒。开场一句：我们复现的是 2022 年发表在 MTAP 上的一篇音频半脆弱水印论文，"
         "目标是同时做三件事——发现篡改、定位到帧、估计被改内容。\n"
         "讲者建议：何雨晨（按实际分工调整）。")

# ---------------------------------------------------------------- 2 结论
s = new_slide()
head(s, "结论", "我们复现了一个能跑的系统，也找回了论文没写清的部分", 2)
items = [
    ("完整实现", "7 步算法 + CLI + 网页 + 实验流水线 + 云端部署；41 项自动测试全部通过。"),
    ("检测与定位：达成", "190 个正式案例，帧级检出率 1.000、干净音频误报 0.000。"),
    ("恢复：没有复现", "20% 破坏实测 7.25 dB，论文报 40.45 dB；根因是 8 bit 量化误差被病态子矩阵放大约 200 倍。"),
    ("额外发现", "论文用 BER 报鲁棒性，掩盖了「正常 MP3 64k 转码也会误报 72%」这一判据漏洞。"),
]
x0, y0, wide, gap = LM, 2.15, 5.62, 0.42
for i, (t, b) in enumerate(items):
    cx = x0 + (i % 2) * (wide + gap)
    cy = y0 + (i // 2) * 2.25
    card(s, cx, cy, wide, 2.0, t, b, title_size=15, body_size=13)
notes(s, "40 秒。这一页是全场的结论，后面逐步展开。\n"
         "强调两点：一是我们没有把论文数字当成自己的结果；二是恢复失败不是实现错误，我们做了根因实验。")

# ---------------------------------------------------------------- 3 背景
s = new_slide()
head(s, "论文背景", "要同时回答三个问题：被改了吗、改在哪里、改前是什么", 3)
cols = [
    ("半脆弱", "对压缩、重采样等普通处理应当容忍，对内容篡改必须报警。比「鲁棒」和「脆弱」都难做。"),
    ("压缩感知", "每帧只嵌 k/m 个参考值，但一组 10 帧共享同一个测量矩阵 A，因此每帧水印都携带整组信息。"),
    ("恢复", "一组中坏了 z 帧，就用剩下 10−z 帧重算参考值，反解缺失帧的 DCT 系数，再做逆变换。"),
]
wcol = 3.62
for i, (t, b) in enumerate(cols):
    cx = LM + i * (wcol + 0.38)
    tf = tb(s, cx, 2.15, wcol, 0.35)
    para(tf, "%02d" % (i + 1), size=11, color=ACCENT, first=True)
    tf = tb(s, cx, 2.45, wcol, 0.4)
    para(tf, t, size=17, color=INK, first=True)
    rule(s, 2.95, w=wcol, x=cx, color=ACCENT, h=0.02)
    tf = tb(s, cx, 3.08, wcol, 2.2)
    para(tf, b, size=13, color=BODY, line=1.5, first=True)
tf = tb(s, LM, 5.75, CW, 1.0)
para(tf, [("论文给出的条件与结果：", True, INK),
          ("6 类音频各 1000 条、44.1 kHz；嵌入失真 45.55 dB、PESQ 4.48；20% 破坏下恢复 40.45 dB。",
           False, BODY)], size=12.5, line=1.5, first=True)
notes(s, "45 秒。先讲问题：为什么需要「半脆弱」而不是普通水印。\n"
         "再讲关键设计：压缩感知让每帧水印冗余到整组，这是恢复能力的前提，也是我们后来分析恢复失败的关键。")

# ---------------------------------------------------------------- 4 方法
s = new_slide()
head(s, "方法", "七步链路：分帧 → 测量 → 量化 → 嵌入 → 定位 → 恢复", 4)
steps = [
    ("1  分帧", "20 ms 一帧，10 帧一组，末尾补零；分组顺序由共享随机种子决定"),
    ("2  DCT", "逐帧 DCT，组内 10 帧系数拼成向量 v"),
    ("3  测量", "共享种子生成零均值高斯矩阵 A（按行归一化），r = A·v，得每组 k 个参考值"),
    ("4  量化", "f(t) = (q / R_max)·t，饱和到 R_max−1；反量化取量化区间中点"),
    ("5  嵌入", "每帧 2 级 DWT，QIM 把参考值写进高频细节（α = 0.01），前置同步码 0011011"),
    ("6  定位", "定位数据 = 伪随机序列 ⊕ 水印，写入近似分量；检测靠逐位比对判组、数帧"),
    ("7  恢复", "删去不可用行：S = r′ − A^(E,R)v_R ≈ A^(E,T)v_T，解出受损帧系数后逆 DCT"),
]
y = 2.05
for i, (t, b) in enumerate(steps):
    yy = y + i * 0.62
    tf = tb(s, LM, yy, 1.75, 0.3)
    para(tf, t, size=13, color=ACCENT, first=True)
    tf = tb(s, LM + 1.85, yy - 0.02, 7.55, 0.55)
    para(tf, b, size=12.5, color=BODY, line=1.35, first=True)
box = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(9.95), Inches(2.05), Inches(2.55), Inches(4.35))
box.fill.solid()
box.fill.fore_color.rgb = SOFT
box.line.fill.background()
no_shadow(box)
tf = tb(s, 10.15, 2.25, 2.15, 4.0)
para(tf, "论文没有公开的细节", size=12.5, color=ACCENT, line=1.3, first=True)
para(tf, "帧内点数、观测数 k、量化参数 q 与 R_max、能量选位规则、式 (13) 的求解器、"
         "受损帧参考值重算方式。", size=11, color=BODY, line=1.5, before=8)
para(tf, "我们以 A-01～A-10 逐条声明假设，并在报告中标注哪些指标因此不可直接对比。",
     size=11, color=MUTED, line=1.5, before=8)
notes(s, "60 秒。这是技术核心页，语速可以稍慢。\n"
         "重点强调第 3 步和第 7 步：参考值冗余在组上，恢复是解一个线性方程组，不是「猜」。\n"
         "右边框说明：论文细节缺失，我们只能假设补全，这决定了复现的边界。")

# ---------------------------------------------------------------- 5 工程
s = new_slide()
head(s, "复现范围", "不只是跑通算法：可复核的实验、可演示的网页、可复现的部署", 5)
rows = [
    ("算法实现", "20 个模块、约 2,670 行；三种预设：贴近论文 / 强恢复 / 平衡"),
    ("实验系统", "11 套配置、190 个正式案例 + 777 个三预设全量案例，支持断点续跑"),
    ("测试", "41 项自动测试覆盖算法原语、流水线、网页接口、数据准备与打包"),
    ("交付形态", "CLI + FastAPI 网页 + Docker + systemd 一键脚本；4 份文档"),
    ("在线演示", "华为云 ECS（Ubuntu 24.04 / 1 核 2G），公网可访问"),
]
y = 2.1
for i, (t, b) in enumerate(rows):
    yy = y + i * 0.78
    tf = tb(s, LM, yy, 2.1, 0.35)
    para(tf, t, size=13.5, color=INK, first=True)
    tf = tb(s, LM + 2.2, yy, 8.3, 0.5)
    para(tf, b, size=12.5, color=BODY, line=1.35, first=True)
    if i < len(rows) - 1:
        rule(s, yy + 0.62, w=10.6, x=LM, color=LINE, h=0.008)
tf = tb(s, LM, 6.15, CW, 0.5)
para(tf, [("在线演示  ", False, MUTED), ("http://124.70.92.208:8000", False, ACCENT),
          ("（用户名 n036）  ·  代码  ", False, MUTED),
          ("github.com/yuluo-xc/N036_audio_lab", False, ACCENT)], size=11.5, first=True)
notes(s, "40 秒。讲「不是只写脚本」：预设、断点续跑、网页、部署脚本都是为了让结果可被别人复核。\n"
         "讲者建议：王俊贤（按实际分工调整）。")

# ---------------------------------------------------------------- 6 设计
s = new_slide()
head(s, "实验设计", "用公开替代语料复现，每个数字都能追到具体文件", 6)
clean_table(
    s, LM, 2.05, [2.35, 9.28],
    [["项目", "本次设置"],
     ["语料", "LibriSpeech 65 段（dev）、24 段（test）；CET4 听力 13 段。统一 44.1 kHz 单声道 PCM16"],
     ["攻击", "区间置零、帧替换、随机帧损坏、删除/插入、低通、重采样、MP3 / AAC / Opus 压缩"],
     ["规模", "检测 190 例；消融 48；鲁棒性 15；阈值 10；三预设全量 777 例"],
     ["指标", "帧级召回 / 误报、恢复 SNR、损坏区增益、信道 BER、LSD、边界跳变"],
     ["环境", "Windows 11 + Python 3.12，全 CPU，BLAS 单线程，随机种子固定"]],
    row_h=0.78, head_h=0.46, align_center=False)
tf = tb(s, LM, 6.35, CW, 0.5)
para(tf, "与论文的差异：语料不是作者的私有 6000 条，删除/插入因帧网格重新对齐而报 unsupported_alignment，"
         "不做伪造恢复。", size=11.5, color=MUTED, line=1.4, first=True)
notes(s, "45 秒。讲设计原则：可控变量、两个独立语料、固定种子、所有数字有输出目录可查。\n"
         "主动交代差异，避免被问「为什么和论文不一样」时被动。")

# ---------------------------------------------------------------- 7 检测结果
s = new_slide()
head(s, "结果 · 检测与定位", "检测达成预期：190 个案例零漏检、干净音频零误报", 7)
stat(s, LM, 2.25, 3.0, "1.000", "帧级检出率（10–60% 破坏）")
stat(s, LM + 3.4, 2.25, 3.0, "0.000", "干净音频误报率")
clean_table(
    s, LM, 4.55, [2.4, 1.35, 1.35, 1.35, 1.35],
    [["破坏比例", "10%", "20%", "50%", "60%"],
     ["帧级召回", "1.000", "1.000", "1.000", "1.000"],
     ["干净误报", "0.000", "0.000", "0.000", "0.000"]],
    row_h=0.46, head_h=0.44, head_size=12, body_size=12)
tf = tb(s, 8.95, 4.55, 3.5, 2.0)
para(tf, "怎么读这张表", size=13, color=INK, first=True)
para(tf, "定位粒度是 20 ms，所以「检出」等于「定位到帧」。", size=11, color=BODY, line=1.45, before=6)
para(tf, "组级恢复阈值（一组坏帧 ≥ 3 才触发恢复）会压住短片段的恢复，这是设计选择，不是漏检。",
     size=11, color=BODY, line=1.45, before=6)
notes(s, "40 秒。检测部分比较干脆：所有攻击、所有破坏比例都 1.000，干净音频 0。\n"
         "提醒一句：帧级 recall 不等于组级恢复率，报告里我们分开报，避免夸大。")

# ---------------------------------------------------------------- 8 恢复结果
s = new_slide()
head(s, "结果 · 恢复", "恢复没有复现论文数值：20% 破坏 7.25 dB，论文是 40.45 dB", 8)
clean_table(
    s, LM, 2.05, [1.9, 2.4, 2.4, 2.55, 2.35],
    [["破坏比例", "论文 SNR (dB)", "本次 SNR (dB)", "损坏区增益 (dB)", "偏差"],
     ["10%", "42.40", "10.19", "+0.03", "−32.2"],
     ["20%", "40.45", "7.25", "+0.05", "−33.2"],
     ["50%", "29.95", "3.27", "+0.12", "−26.7"],
     ["60%", "17.98", "2.58", "+0.12", "−15.4"]],
    row_h=0.6, head_h=0.6, head_size=12, body_size=12.5)
tf = tb(s, LM, 5.3, CW, 0.8)
para(tf, [("怎么读：", True, INK),
          ("恢复 SNR 只算在损坏区局部，全局 SNR 提升会被未损坏部分稀释，所以主要看「损坏区增益」；"
           "主观上恢复段仍是噪声，听得出「填过」，但没有还原出原内容。", False, BODY)],
     size=11.5, line=1.45, first=True)
tf = tb(s, LM, 6.35, CW, 0.6)
para(tf, [("结论：", True, WARN),
          ("在同一套假设下，恢复能力由「参考值精度」决定，不是由求解器决定。下一页是证据。",
           False, BODY)], size=12.5, line=1.4, first=True)
notes(s, "45 秒。诚实报差距：这不是调参能补的，我们做了三组实验找原因。\n"
         "注意口径：论文的 40.45 dB 是它们的语料和实现；我们只能在自己的假设下比较。")

# ---------------------------------------------------------------- 9 根因
s = new_slide()
head(s, "分析 · 根因", "根因是 8 bit 量化误差被病态子矩阵放大，而不是实现错误", 9)
rows = [
    ("量化误差的量级", "8 bit 的量化步长是 1/256 ≈ 3.9×10⁻³；参考值本身就在这个精度上。"),
    ("误差为什么被放大", "恢复方程组 A^(E) 接近方阵、条件数极高，3.9×10⁻³ 的参考值误差解出后放大约 200 倍。"),
    ("超定实验（k=400，m=10）", "用真实未损帧的参考值：可完美恢复；用量化后的参考值：误差 158%。"),
    ("位深实验", "同一条件下量化到 16 bit，恢复误差降到 2%——瓶颈在量化精度，不在求解器。"),
]
y = 2.1
for i, (t, b) in enumerate(rows):
    yy = y + i * 0.98
    tf = tb(s, LM, yy, 3.15, 0.35)
    para(tf, t, size=12.5, color=ACCENT, first=True)
    tf = tb(s, LM + 3.3, yy - 0.03, 8.2, 0.7)
    para(tf, b, size=12.5, color=BODY, line=1.4, first=True)
    if i < len(rows) - 1:
        rule(s, yy + 0.8, w=11.2, x=LM, color=LINE, h=0.008)
tf = tb(s, LM, 6.2, CW, 0.6)
para(tf, "推论：论文的 40 dB 隐含「参考值精度足够高」这一条件；在 8 bit、半脆弱的约束下它不成立。",
     size=12.5, color=INK, line=1.4, first=True)
notes(s, "50 秒。这一页是我们最有价值的分析：把「复现失败」变成「可解释的边界」。\n"
         "讲清逻辑链：量化误差 → 病态矩阵放大 → 恢复不可用 → 位深提高即可修复。")

# ---------------------------------------------------------------- 10 判据漏洞
s = new_slide()
head(s, "分析 · 论文判据", "论文用 BER 报鲁棒性，掩盖了「正常转码也会误报」", 10)
rows = [
    ("论文表 4", "MP3 64 kbps 下 BER = 0.12，作者据此称本方法「比对比方法更鲁棒」。"),
    ("但检测是逐位比对", "单帧 80 bit 全部正确的概率只有 (1−0.12)⁸⁰ ≈ 3.6×10⁻⁵，几乎每帧都会触发不一致。"),
    ("实测误报", "未做任何篡改、只做 MP3 64k 转码：误报 72.2%（test）/ 70.4%（CET4）。"),
    ("我们改报什么", "所有实验同时报「干净误报」与「篡改召回」；半脆弱水印不报误报率就没有意义。"),
]
y = 2.1
for i, (t, b) in enumerate(rows):
    yy = y + i * 0.98
    tf = tb(s, LM, yy, 2.85, 0.35)
    para(tf, t, size=12.5, color=ACCENT, first=True)
    tf = tb(s, LM + 3.05, yy - 0.03, 8.45, 0.7)
    para(tf, b, size=12.5, color=BODY, line=1.4, first=True)
    if i < len(rows) - 1:
        rule(s, yy + 0.8, w=11.3, x=LM, color=LINE, h=0.008)
tf = tb(s, LM, 6.2, CW, 0.6)
para(tf, "这是我们给论文提的「真实场景问题」：鲁棒性指标必须与误报率一起报，否则结论会误导工程选型。",
     size=12.5, color=INK, line=1.4, first=True)
notes(s, "45 秒。这一页是加分项的核心：发现论文没暴露的工程问题，并用实验证明它。\n"
         "算错时可以说：0.88 的 80 次方约等于 3.6×10⁻⁵，也就是每 2.8 万帧才有一帧「全对」。")

# ---------------------------------------------------------------- 11 改进
s = new_slide()
head(s, "加分项", "四项改进在受控实验中验证；失败的尝试也保留记录", 11)
clean_table(
    s, LM, 2.05, [3.1, 5.0, 3.5],
    [["改进", "效果（相对基线）", "代价 / 边界"],
     ["分离载荷 + 大 M", "损坏区增益 +1.94 / +1.65 dB（test），+10.21 / +8.62 dB（CET4）", "嵌入 SNR 降到 22–26 dB"],
     ["测量矩阵行正交化", "+0.04 / +0.21 dB", "几乎零额外开销"],
     ["盲编码增益补偿", "MP3 128k 误报 49.1%→11.4%，60.9%→17.5%", "仅 128k 有效，64k 与 AAC 无效"],
     ["8k 重采样误报", "全量实测 27.4% / 10.0%", "未解决，只做了如实量化"]],
    row_h=0.82, head_h=0.46, head_size=12, body_size=11.5, align_center=False)
tf = tb(s, LM, 6.05, CW, 0.8)
para(tf, [("保留的失败项：", True, INK),
          ("VAD 门控 召回 1.00→0.28；邻帧先验增益 −2.04 dB；IRL1 求解 −4.23 dB；"
           "1024 点帧长 −6.38 dB。都写进报告，说明改进有明确边界。", False, BODY)],
     size=11.5, line=1.45, first=True)
notes(s, "50 秒。讲两个最有效果的：分离载荷把检测码放到第三级近似分量、测量覆盖 0–2.7 kHz；"
         "盲增益只在 MP3 128k 起作用，64k 不行——这个边界要说清楚。")

# ---------------------------------------------------------------- 12 局限
s = new_slide()
head(s, "局限与结论", "边界清楚，结论才可信", 12)
rows = [
    ("未实现盲重同步", "真实删除/插入会让帧网格错位，系统报 unsupported_alignment，不伪造恢复结果。"),
    ("半脆弱性未达成", "MP3 / AAC 64 kbps 下误报仍高，说明当前判据无法承受真实低码率转码。"),
    ("验证范围", "公开替代语料，未做人工 MOS / ABX 听测；云上为单实例演示，不是生产部署。"),
    ("结论", "检测与定位可靠；恢复受量化精度限制；论文的恢复与鲁棒性结论需要更强的前提条件。"),
]
y = 2.1
for i, (t, b) in enumerate(rows):
    yy = y + i * 0.95
    tf = tb(s, LM, yy, 2.6, 0.35)
    para(tf, t, size=12.5, color=ACCENT if i < 3 else INK, first=True)
    tf = tb(s, LM + 2.75, yy - 0.03, 8.75, 0.7)
    para(tf, b, size=12.5, color=BODY, line=1.4, first=True)
    if i < len(rows) - 1:
        rule(s, yy + 0.78, w=11.4, x=LM, color=LINE, h=0.008)
tf = tb(s, LM, 6.25, CW, 0.5)
para(tf, "一句话：把「复现」做成「可解释的复现」——每个差距都有原因，每个原因都有实验。",
     size=12.5, color=INK, line=1.4, first=True)
notes(s, "40 秒。不要念稿，挑两条讲：未实现盲重同步、半脆弱性未达成。\n"
         "收尾一句回到诚信声明：论文数字只作引用，我们的数字都有输出目录可查。")

# ---------------------------------------------------------------- 13 演示
s = new_slide()
head(s, "现场演示", "三段式网页：准备 → 篡改 → 检测与恢复", 13)
steps = [
    ("1  准备音频", "点「使用合成示例」，或上传一段 5 秒 WAV / FLAC"),
    ("2  模拟篡改", "指定 0.3–0.6 s 区间置零，或选随机帧损坏 20%"),
    ("3  检测与恢复", "看帧级定位表，以及原图 / 水印 / 被改 / 恢复四联图"),
]
for i, (t, b) in enumerate(steps):
    yy = 2.2 + i * 0.95
    tf = tb(s, LM, yy, 2.4, 0.35)
    para(tf, t, size=13.5, color=ACCENT, first=True)
    tf = tb(s, LM + 2.5, yy, 4.4, 0.7)
    para(tf, b, size=12, color=BODY, line=1.4, first=True)
box = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(8.0), Inches(2.2), Inches(4.5), Inches(3.55))
box.fill.solid()
box.fill.fore_color.rgb = SOFT
box.line.fill.background()
no_shadow(box)
tf = tb(s, 8.25, 2.4, 4.0, 3.2)
para(tf, "打开方式", size=12.5, color=INK, first=True)
para(tf, "http://124.70.92.208:8000", size=12, color=ACCENT, before=8, line=1.4)
para(tf, "用户名 n036，口令见部署者", size=11, color=MUTED, before=4)
para(tf, "备用：本地运行 03_web.cmd（不依赖网络）", size=11, color=BODY, before=10, line=1.4)
tf = tb(s, LM, 5.95, CW, 0.8)
para(tf, "谢谢，欢迎提问", size=20, color=INK, first=True)
notes(s, "60 秒。演示只走合成示例，保证 1 分钟内出结果；如果网络不稳，直接切本地 03_web.cmd。\n"
         "分工提醒：课程要求每人轮流讲个人工作，建议开场和演示由何雨晨，方法与实验由王俊贤，按实际调整。")

prs.save(r"E:\hyc\study\program\Python\N036_audio_lab\N036_汇报.pptx")
print("slides:", len(prs.slides.__iter__.__self__._sldIdLst))
print("saved")
