# -*- coding: utf-8 -*-
"""Helper layer for the rewritten agentflow capability deck (python-pptx)."""
from __future__ import annotations

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

# ---------------------------------------------------------------- palette
INK = "0E2430"
INK2 = "1D3940"
PAPER = "F7F4EC"
PAPER2 = "FFFDF8"
MINT = "E8F2EE"
MINT2 = "D5E9E2"
MINT3 = "B9DCD2"
EMERALD = "0E6B5C"
EMERALD2 = "0F8A77"
GOLD = "C48A2C"
GOLD2 = "D9A441"
SAND = "F4EAD7"
RUST = "A8523B"
RUST2 = "B96B52"
MUTED = "5E6E72"
MUTED2 = "87979A"
LINE = "DCD7CB"
LINE2 = "C9C4B8"
WHITE = "FFFFFF"
DARK_MUTED = "9FBAB4"

FONT = "Microsoft YaHei"
FONT_L = "Microsoft YaHei Light"
SERIF = "Georgia"
MONO = "Consolas"


def C(hexstr: str) -> RGBColor:
    return RGBColor.from_string(hexstr.replace("#", "").upper())


def set_font(run, size=12, color=INK, bold=False, italic=False,
             font=FONT, spc=None):
    run.font.size = Pt(size)
    run.font.bold = bool(bold)
    run.font.italic = bool(italic)
    run.font.color.rgb = C(color)
    run.font.name = font
    rPr = run._r.get_or_add_rPr()
    ea = rPr.find(qn("a:ea"))
    if ea is None:
        ea = etree.SubElement(rPr, qn("a:ea"))
    ea.set("typeface", font)
    if spc is not None:
        rPr.set("spc", str(int(round(spc * 100))))


def new_prs():
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    return prs


def blank(prs, bg=PAPER):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = C(bg)
    return slide


def textbox(slide, x, y, w, h, paras, anchor="top", margins=(0, 0, 0, 0),
            wrap=True, name=None):
    """paras: list of str or dict(text=..., runs=[(text, opts)], ...)."""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        tb.name = name
    tf = tb.text_frame
    tf.word_wrap = wrap
    tf.margin_left = tf.margin_right = Inches(margins[0])
    tf.margin_top = tf.margin_bottom = Inches(margins[1])
    tf.vertical_anchor = {"top": MSO_ANCHOR.TOP, "middle": MSO_ANCHOR.MIDDLE,
                          "bottom": MSO_ANCHOR.BOTTOM}[anchor]
    fill_paras(tf, paras)
    return tb


def fill_paras(tf, paras):
    for i, spec in enumerate(paras):
        if isinstance(spec, str):
            spec = {"text": spec}
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        align = spec.get("align", "left")
        para.alignment = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER,
                          "right": PP_ALIGN.RIGHT, "justify": PP_ALIGN.JUSTIFY}[align]
        para.line_spacing = float(spec.get("line", 1.12))
        if spec.get("before"):
            para.space_before = Pt(float(spec["before"]))
        if spec.get("after") is not None:
            para.space_after = Pt(float(spec.get("after", 0)))
        runs = spec.get("runs")
        if runs is None:
            runs = [(spec.get("text", ""), {})]
        for item in runs:
            if isinstance(item, str):
                txt, opt = item, {}
            else:
                txt, opt = item
            r = para.add_run()
            r.text = txt
            set_font(
                r,
                size=float(opt.get("size", spec.get("size", 12))),
                color=opt.get("color", spec.get("color", INK)),
                bold=bool(opt.get("bold", spec.get("bold", False))),
                italic=bool(opt.get("italic", spec.get("italic", False))),
                font=opt.get("font", spec.get("font", FONT)),
                spc=opt.get("spc", spec.get("spc")),
            )
    return tf


def shape(slide, kind, x, y, w, h, fill=None, line=None, lw=0.75,
          radius=None, dash=None, name=None):
    sh = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        sh.name = name
    if fill is None:
        sh.fill.background()
    else:
        sh.fill.solid()
        sh.fill.fore_color.rgb = C(fill)
    if line is None:
        sh.line.fill.background()
    else:
        sh.line.color.rgb = C(line)
        sh.line.width = Pt(lw)
        if dash is not None:
            sh.line.dash_style = dash
    try:
        sh.shadow.inherit = False
    except Exception:
        pass
    if radius is not None and kind == MSO_SHAPE.ROUNDED_RECTANGLE:
        try:
            sh.adjustments[0] = min(0.5, radius / max(0.01, min(w, h)))
        except Exception:
            pass
    if sh.has_text_frame:
        tf = sh.text_frame
        tf.margin_left = tf.margin_right = Inches(0.06)
        tf.margin_top = tf.margin_bottom = Inches(0.03)
        tf.word_wrap = True
    return sh


def rrect(slide, x, y, w, h, fill=None, line=None, lw=0.75, r=0.12, name=None):
    return shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h, fill=fill,
                 line=line, lw=lw, radius=r, name=name)


def rect(slide, x, y, w, h, fill=None, line=None, lw=0.75, name=None):
    return shape(slide, MSO_SHAPE.RECTANGLE, x, y, w, h, fill=fill, line=line,
                 lw=lw, name=name)


def oval(slide, x, y, w, h, fill=None, line=None, lw=0.75, name=None):
    return shape(slide, MSO_SHAPE.OVAL, x, y, w, h, fill=fill, line=line,
                 lw=lw, name=name)


def line(slide, x1, y1, x2, y2, color=LINE, width=1.0, arrow=False,
         dash=None):
    conn = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1),
                                      Inches(y1), Inches(x2), Inches(y2))
    conn.line.color.rgb = C(color)
    conn.line.width = Pt(width)
    if dash is not None:
        conn.line.dash_style = dash
    if arrow:
        ln = conn.line._get_or_add_ln()
        tail = etree.SubElement(ln, qn("a:tailEnd"))
        tail.set("type", "triangle")
        tail.set("w", "med")
        tail.set("len", "med")
    return conn


def pill(slide, x, y, w, h, text, fill=INK, color=PAPER, size=10.5,
         bold=True, line_color=None, font=FONT):
    sh = rrect(slide, x, y, w, h, fill=fill, line=line_color, r=h / 2)
    fill_paras(sh.text_frame, [{"text": text, "size": size, "bold": bold,
                                "color": color, "align": "center",
                                "font": font}])
    sh.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    return sh


def chip(slide, x, y, w, h, text, fill=MINT, color=EMERALD, size=9,
         bold=True, line_color=None):
    sh = rrect(slide, x, y, w, h, fill=fill, line=line_color, r=min(0.08, h / 2))
    fill_paras(sh.text_frame, [{"text": text, "size": size, "bold": bold,
                                "color": color, "align": "center"}])
    sh.text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
    return sh


def picture(slide, path, x, y, w=None, h=None):
    kw = {}
    if w is not None:
        kw["width"] = Inches(w)
    if h is not None:
        kw["height"] = Inches(h)
    return slide.shapes.add_picture(str(path), Inches(x), Inches(y), **kw)


TOTAL = 17


def chrome(slide, kicker, title, lede=None, page=2, total=TOTAL,
           title_size=24.5):
    # kicker
    rect(slide, 0.72, 0.405, 0.26, 0.045, fill=GOLD2)
    textbox(slide, 1.06, 0.34, 11.5, 0.28,
            [{"text": kicker, "size": 9.5, "bold": True, "color": EMERALD,
              "spc": 0.6}])
    textbox(slide, 0.72, 0.66, 11.92, 0.62,
            [{"text": title, "size": title_size, "bold": True, "color": INK,
              "line": 1.05}])
    if lede:
        textbox(slide, 0.72, 1.34, 11.75, 0.46,
                [{"text": lede, "size": 11.5, "color": MUTED, "line": 1.25}])
        rule_y = 1.86
    else:
        rule_y = 1.36
    line(slide, 0.72, rule_y, 12.62, rule_y, color=LINE, width=0.8)
    # footer
    textbox(slide, 0.72, 7.10, 6.0, 0.22,
            [{"text": "agentflow  ·  系统功能与核心优势", "size": 8,
              "color": MUTED2}])
    textbox(slide, 11.62, 7.09, 1.0, 0.24,
            [{"text": "%02d / %02d" % (page, total), "size": 8.5,
              "color": MUTED2, "font": SERIF, "align": "right"}])
    return rule_y


def notes(slide, text):
    slide.notes_slide.notes_text_frame.text = text.strip()
