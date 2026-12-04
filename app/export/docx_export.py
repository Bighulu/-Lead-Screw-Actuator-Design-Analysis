# -*- coding: utf-8 -*-
"""导出 docx 计算说明书：
标题 → 设计选型参数（三列分组表）→ 设计计算（分节公式）。
公式使用 Word 原生 OMML 数学对象（与 MathType 显示效果相近，可在 Word 中继续编辑）。
"""
from __future__ import annotations

import base64
import json
import time

from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn, nsdecls
from docx.oxml import parse_xml

from ..core.formula import omml, linear, fmt_val, Row, Op
from ..core.formulas import type_name
from ..core import bearings, GITHUB_URL


def _set_font(style_or_run, name_cn="宋体", name_en="Times New Roman", size=10.5,
              bold=False, color=None):
    font = style_or_run.font
    font.name = name_en
    font.size = Pt(size)
    font.bold = bold
    if color:
        font.color.rgb = RGBColor(*color)
    rpr = style_or_run.element.get_or_add_rPr() if hasattr(style_or_run, "element") else None
    if rpr is None and hasattr(style_or_run, "_element"):
        rpr = style_or_run._element.get_or_add_rPr()
    if rpr is not None:
        rfonts = rpr.find(qn("w:rFonts"))
        if rfonts is None:
            rfonts = parse_xml(f'<w:rFonts {nsdecls("w")}/>')
            rpr.append(rfonts)
        rfonts.set(qn("w:eastAsia"), name_cn)


def _add_equation(par, node):
    xml = f'<m:oMath {nsdecls("m", "w")}>{omml(node)}</m:oMath>'
    par._p.append(parse_xml(xml))


def _add_hyperlink(par, url: str, text: str | None = None):
    """在段落中插入可点击的外部超链接（Word 原生 hyperlink）。

    用 python-docx 的 run 构造 rPr，避免手写 XML 时元素顺序/命名空间不符合
    OOXML schema 导致 Word 无法打开。
    """
    from docx.opc.constants import RELATIONSHIP_TYPE as RT

    rid = par.part.relate_to(url, RT.HYPERLINK, is_external=True)
    text = text or url
    hyperlink = parse_xml(
        f'<w:hyperlink {nsdecls("w", "r")} r:id="{rid}"/>')
    run = par.add_run()
    run.text = text
    _set_font(run, size=9, color=(0x05, 0x63, 0xC1))
    run.font.underline = True
    hyperlink.append(run._r)
    par._p.append(hyperlink)


def _param_display(pdef, project, engine):
    if pdef.computed:
        val = engine.computed.get(pdef.key)
        return "—" if val is None else f"{fmt_val(val)}{pdef.unit}"
    val = project.params.get(pdef.key, pdef.default)
    if pdef.kind == "choice":
        if pdef.key in ("brg_category", "brg_free_category"):
            return bearings.category_name(val)
        if pdef.key in ("brg_model", "brg_free_model"):
            return str(val)
        for label, v in (pdef.choices or []):
            if v == val:
                return label
        return str(val)
    if pdef.kind == "text":
        return str(val)
    if isinstance(val, (int, float)):
        if pdef.unit.startswith("10⁶"):
            return f"{fmt_val(val)}×{pdef.unit}"
        return f"{fmt_val(val)}{pdef.unit}"
    return str(val)


def export_document(project, engine, path: str):
    doc = Document()

    # 页面：A4，上下左右 1.27cm
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    sec.top_margin = sec.bottom_margin = sec.left_margin = sec.right_margin = Cm(1.27)

    # 样式
    normal = doc.styles["Normal"]
    _set_font(normal, size=10.5)
    normal.paragraph_format.space_after = Pt(3)
    normal.paragraph_format.line_spacing = 1.15
    for name, size in (("Heading 1", 16), ("Heading 2", 14), ("Heading 3", 12)):
        st = doc.styles[name]
        _set_font(st, name_cn="黑体", name_en="Arial", size=size, bold=True,
                  color=(0x1F, 0x29, 0x37))
        st.paragraph_format.space_before = Pt(8)
        st.paragraph_format.space_after = Pt(5)

    # 标题
    h1 = doc.add_heading(f"{project.code or project.name}设计计算说明书", level=1)
    h1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p = doc.add_paragraph()
    r = p.add_run(f"电缸类型：{type_name(project.screw_type)}    "
                  f"生成日期：{time.strftime('%Y-%m-%d')}")
    _set_font(r, size=9, color=(0x6B, 0x72, 0x80))

    # ---------------- 设计选型参数 ----------------
    doc.add_heading("设计选型参数", level=2)
    rows = []
    for gname, pdefs in engine.flow.param_groups:
        for p in pdefs:
            rows.append((gname, p.label + (f"（{p.unit}）" if p.unit and not p.computed else ""),
                         _param_display(p, project, engine)))
    table = doc.add_table(rows=len(rows), cols=3)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    widths = (Cm(3.6), Cm(7.6), Cm(7.2))
    for i, (g, label, value) in enumerate(rows):
        cells = table.rows[i].cells
        for j, text in enumerate((g if i == 0 or rows[i - 1][0] != g else "", label, value)):
            cells[j].text = text
            for par in cells[j].paragraphs:
                par.paragraph_format.space_after = Pt(1)
                for run in par.runs:
                    _set_font(run, size=10.5)
        for j in range(3):
            cells[j].width = widths[j]
    # 合并分组列
    start = 0
    for i in range(1, len(rows) + 1):
        if i == len(rows) or rows[i][0] != rows[start][0]:
            if i - 1 > start:
                table.cell(start, 0).merge(table.cell(i - 1, 0))
            start = i

    # ---------------- 设计计算 ----------------
    doc.add_heading("设计计算", level=2)
    for section in engine.flow.sections:
        doc.add_heading(section.title, level=3)
        if section.desc:
            doc.add_paragraph(section.desc)
        for step in section.steps:
            r = engine.results.get(step.id)
            if step.desc:
                doc.add_paragraph(step.desc)
            # 公式行：符号公式 = 代入数值 = 结果
            par = doc.add_paragraph()
            par.paragraph_format.left_indent = Cm(0.74)
            _add_equation(par, Row([step.out_sym, Op("="), step.formula]))
            if r is not None and r.value is not None:
                vals = {k: d.raw * d.conv for k, d in r.details.items()
                        if isinstance(d.raw, (int, float))}
                subst = linear(step.formula, values=vals)
                run = par.add_run(f" = {subst} = {fmt_val(r.value)} {step.out_unit}".rstrip())
                _set_font(run, size=10.5)
            elif r is not None:
                # 不受载等"本步不适用"情形有说明文字（error 为 None），按提示展示；
                # 真正的计算异常才标红为失败。
                if r.error:
                    run = par.add_run(f"（计算失败：{r.error}）")
                    _set_font(run, size=10.5, color=(0xB9, 0x1C, 0x1C))
                else:
                    run = par.add_run(f"（{r.process or '本步不适用'}）")
                    _set_font(run, size=10.5, color=(0x6B, 0x72, 0x80))
            if r is not None and r.check_text:
                cp = doc.add_paragraph()
                mark = "√ " if r.check_status is True else ("× " if r.check_status is False else "")
                cr = cp.add_run(mark + r.check_text)
                color = (0x15, 0x80, 0x3D) if r.check_status is True else (
                    (0xB9, 0x1C, 0x1C) if r.check_status is False else (0x6B, 0x72, 0x80))
                _set_font(cr, size=10.5, color=color)
            if step.note:
                np = doc.add_paragraph()
                nr = np.add_run("注：" + step.note)
                _set_font(nr, size=9, color=(0x6B, 0x72, 0x80))

    # 尾注
    doc.add_paragraph()
    fp = doc.add_paragraph()
    fr = fp.add_run("本说明书由“电缸设计计算”软件自动生成。轴承额定载荷为国标尺寸系列样册参考值，"
                    "正式选型请以所选厂家样册为准；重力加速度、惯量等参数以项目填写值为准。")
    _set_font(fr, size=9, color=(0x9C, 0xA3, 0xAF))
    gp = doc.add_paragraph()
    gr = gp.add_run("开源地址：")
    _set_font(gr, size=9, color=(0x9C, 0xA3, 0xAF))
    _add_hyperlink(gp, GITHUB_URL)

    # 机器可读项目数据：写入正文末尾的隐藏段落（Word 文档属性有 255 字符限制）。
    # 正文选型参数表可直接修改，重新导入时表内数值优先覆盖这里的数据。
    payload = base64.b64encode(
        json.dumps(project.to_dict(), ensure_ascii=False).encode("utf-8")).decode("ascii")
    meta_par = doc.add_paragraph()
    meta_run = meta_par.add_run("ACTUATOR_PROJECT_DATA:" + payload)
    _set_font(meta_run, size=1, color=(0xFF, 0xFF, 0xFF))
    doc.core_properties.category = "电缸设计计算项目模板"

    doc.save(path)