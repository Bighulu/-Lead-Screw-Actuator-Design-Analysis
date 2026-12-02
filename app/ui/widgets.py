# -*- coding: utf-8 -*-
"""通用界面组件：参数行、联动输入行、计算步骤卡片、i 帮助弹窗、计数法切换。"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QWidget, QLabel, QDoubleSpinBox, QSpinBox, QLineEdit, QComboBox,
    QPushButton, QFrame, QHBoxLayout, QGridLayout, QVBoxLayout, QSizePolicy,
    QDialog, QScrollArea, QAbstractSpinBox,
)

from ..core.formula import fmt_val
from ..core import bearings


def plain_str(v) -> str:
    """普通（非科学）计数显示。"""
    if v == int(v):
        return str(int(v))
    return f"{v:.10f}".rstrip("0").rstrip(".")


def chip(text: str, kind: str = "info") -> QLabel:
    lb = QLabel(text)
    lb.setProperty("chip", kind)
    lb.setAlignment(Qt.AlignCenter)
    return lb


def muted(text: str) -> QLabel:
    lb = QLabel(text)
    lb.setProperty("muted", True)
    lb.setWordWrap(True)
    return lb


GITHUB_URL = "https://github.com/Bighulu/-Lead-Screw-Actuator-Design-Analysis"


def github_footer() -> QLabel:
    """页面底部 GitHub 链接（可点击打开浏览器）。"""
    lb = QLabel(f'<a href="{GITHUB_URL}" style="text-decoration:none;color:#6b7280;">'
                '源代码与文档：GitHub · Bighulu/-Lead-Screw-Actuator-Design-Analysis</a>')
    lb.setOpenExternalLinks(True)
    lb.setTextFormat(Qt.RichText)
    lb.setAlignment(Qt.AlignCenter)
    lb.setProperty("muted", True)
    lb.setToolTip(GITHUB_URL)
    return lb


def hide_popups(widget):
    """隐藏 widget 内所有下拉弹窗与打开的帮助弹窗（显隐/重建前调用）。"""
    if widget is None:
        return
    for combo in widget.findChildren(QComboBox):
        combo.hidePopup()
    for dlg in widget.findChildren(QDialog):
        if dlg.isVisible():
            dlg.hide()


def help_button(on_click) -> QPushButton:
    """圆形 i 帮助徽标（避免特殊字符缺字形显示为方块）。"""
    b = QPushButton("i")
    b.setFixedSize(20, 20)
    b.setCursor(Qt.PointingHandCursor)
    b.setToolTip("点击查看大白话解释与相关公式")
    b.setStyleSheet(
        "QPushButton { border: 1px solid #93c5fd; border-radius: 10px; background: #eff6ff;"
        " color: #2563eb; font-weight: bold; font-size: 9pt; padding: 0; }"
        "QPushButton:hover { background: #dbeafe; border-color: #2563eb; }")
    b.clicked.connect(on_click)
    return b


class ValueLabel(QLabel):
    """可点击切换计数法的结果标签。"""
    clicked = Signal()

    def mouseReleaseEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(ev)


class CleanSpin(QDoubleSpinBox):
    """去尾零数值输入框；双击在 科学计数 / 普通数字 间切换。滚轮不改变数值。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._plain = False
        self.setToolTip("双击切换 科学计数 / 普通数字")

    def wheelEvent(self, ev):
        # 鼠标滚轮不改动输入框数值（避免误触）
        ev.ignore()

    def _fmt(self, v):
        return plain_str(v) if self._plain else fmt_val(v)

    def textFromValue(self, v):
        return self._fmt(v)

    def valueFromText(self, text):
        t = text.strip()
        if "×10" in t:
            m, e = t.split("×10", 1)
            e = "".join(_SUP_REV.get(c, c) for c in e)
            return float(m) * 10 ** float(e)
        return float(t)

    def mouseDoubleClickEvent(self, ev):
        self._plain = not self._plain
        self.lineEdit().setText(self._fmt(self.value()))
        self.lineEdit().selectAll()


class CleanIntSpin(QSpinBox):
    """整数输入框；滚轮不改变数值。"""

    def wheelEvent(self, ev):
        ev.ignore()


_SUP_REV = {v: k for k, v in zip("0123456789+-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻")}


def _num_spin(value=0.0) -> CleanSpin:
    sp = CleanSpin()
    sp.setRange(-1e12, 1e12)
    sp.setDecimals(6)
    sp.setKeyboardTracking(False)
    sp.setGroupSeparatorShown(False)
    sp.setValue(float(value) if isinstance(value, (int, float)) else 0.0)
    sp.setFixedWidth(130)
    return sp


class HelpDialog(QDialog):
    """ⓘ 弹窗：大白话解释 + 该参数参与的全部公式。"""

    def __init__(self, title, meaning, unit, formulas, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"说明 · {title}")
        self.setMinimumSize(560, 420)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(10)
        h = QLabel(title)
        h.setProperty("h2", True)
        lay.addWidget(h)
        if unit:
            lay.addWidget(chip(f"单位：{unit}", "info"))
        m = QLabel(meaning or "（暂无说明）")
        m.setWordWrap(True)
        m.setStyleSheet("font-size:10.5pt; color:#374151; background:#f8fafc;"
                        "border:1px solid #eef2f7; border-radius:8px; padding:10px 12px;")
        lay.addWidget(m)
        if formulas:
            lay.addWidget(muted("该参数参与以下计算（符号表达式）："))
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            inner = QWidget()
            il = QVBoxLayout(inner)
            il.setSpacing(8)
            for sec_title, step_title, expr in formulas:
                card = QFrame()
                card.setProperty("card", True)
                cl = QVBoxLayout(card)
                cl.setContentsMargins(12, 8, 12, 8)
                cl.setSpacing(4)
                t = QLabel(f"{sec_title} · {step_title}")
                t.setProperty("muted", True)
                cl.addWidget(t)
                e = QLabel(expr)
                e.setTextFormat(Qt.RichText)
                e.setWordWrap(True)
                e.setProperty("formula", True)
                cl.addWidget(e)
                il.addWidget(card)
            il.addStretch(1)
            scroll.setWidget(inner)
            lay.addWidget(scroll, 1)
        else:
            lay.addWidget(muted("该参数为选型输入，不直接出现在公式符号中（或仅作为默认引用来源）。"))
        btn = QPushButton("知道了")
        btn.setProperty("primary", True)
        btn.clicked.connect(self.accept)
        lay.addWidget(btn, 0, Qt.AlignRight)


def param_formulas(engine, key):
    out = []
    for sec in engine.flow.sections:
        for st in sec.steps:
            if any(inp.ref == f"p:{key}" for inp in st.inputs):
                out.append((sec.title, st.title, engine.expr_html(st)))
    return out


class ParamRow(QWidget):
    """选型参数行：名称(左) + 对应公式 + 输入框 + 单位(右) + ⓘ。

    名称左对齐、单位右对齐，输入框位于单位之前；名称与输入框之间显示该参数
    参与的计算公式。支持按获取方式(mode_group)/条件(visible_when)动态显隐。
    """
    changed = Signal(str, object)

    def __init__(self, pdef, project, engine, parent=None):
        super().__init__(parent)
        self.pdef = pdef
        self.project = project
        self.engine = engine
        self._plain = False
        self._raw = None
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 3, 8, 3)
        lay.setSpacing(8)

        # 名称：左对齐，文字后以公式字体显示对应符号
        label_text = pdef.label
        if pdef.symbol and pdef.symbol != "—":
            label_text = (f"{pdef.label}  "
                          f'<span style="font-family:\'Cambria Math\',\'Times New Roman\',serif;'
                          f'font-size:12pt;color:#1d4ed8;">{pdef.symbol}</span>')
        self.label = QLabel(label_text)
        self.label.setFixedWidth(210)
        self.label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.label.setTextFormat(Qt.RichText)
        self.label.setToolTip(pdef.meaning)
        lay.addWidget(self.label)

        # 名称与输入框之间：对应计算公式（符号表达式）
        self.formula_label = QLabel()
        self.formula_label.setProperty("formula", True)
        self.formula_label.setTextFormat(Qt.RichText)
        self.formula_label.setWordWrap(True)
        self.formula_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.formula_label.setMinimumWidth(180)
        lay.addWidget(self.formula_label, 1)

        self.editor = None
        self.value_label = None
        editor_wrap = QHBoxLayout()
        editor_wrap.setSpacing(6)
        if pdef.computed:
            self.value_label = ValueLabel("—")
            self.value_label.setProperty("result", True)
            self.value_label.setCursor(Qt.PointingHandCursor)
            self.value_label.setToolTip("点击切换 科学计数 / 普通数字")
            self.value_label.clicked.connect(self._toggle)
            editor_wrap.addWidget(self.value_label, 1)
            editor_wrap.addWidget(chip("自动计算", "auto"))
        elif pdef.kind == "choice":
            self.editor = QComboBox()
            self._fill_choices()
            self.editor.currentIndexChanged.connect(self._on_choice)
            editor_wrap.addWidget(self.editor, 1)
        elif pdef.kind == "text":
            self.editor = QLineEdit(str(project.params.get(pdef.key, pdef.default)))
            self.editor.editingFinished.connect(self._on_text)
            editor_wrap.addWidget(self.editor, 1)
        elif pdef.kind == "int":
            self.editor = CleanIntSpin()
            self.editor.setRange(0, 1000000)
            self.editor.setKeyboardTracking(False)
            self.editor.setFixedWidth(130)
            self.editor.setValue(int(project.params.get(pdef.key, pdef.default)))
            self.editor.valueChanged.connect(lambda v: self.changed.emit(pdef.key, v))
            editor_wrap.addWidget(self.editor)
        else:
            self.editor = _num_spin(project.params.get(pdef.key, pdef.default))
            self.editor.valueChanged.connect(lambda v: self.changed.emit(pdef.key, float(v)))
            editor_wrap.addWidget(self.editor)
        lay.addLayout(editor_wrap)

        # 单位：右对齐，位于输入框之后
        self.unit = QLabel(pdef.unit)
        self.unit.setProperty("muted", True)
        self.unit.setFixedWidth(64)
        self.unit.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        lay.addWidget(self.unit)
        lay.addWidget(help_button(self._help))
        self.apply_visibility()

    def _help(self):
        HelpDialog(self.pdef.label, self.pdef.meaning, self.pdef.unit,
                   param_formulas(self.engine, self.pdef.key), self).exec()

    def _render_formula(self):
        """在名称与输入框之间显示该参数对应的计算公式（仅创建后展示）。"""
        forms = param_formulas(self.engine, self.pdef.key)
        if forms:
            # 展示首个相关公式，完整列表通过 i 徽标查看
            self.formula_label.setText(forms[0][2])
            self.formula_label.setToolTip("该参数参与的全部公式见右侧 i 徽标")
        else:
            self.formula_label.setText("")
            self.formula_label.setToolTip("选型输入参数，不直接出现在公式符号中")

    def apply_visibility(self):
        """按获取方式与条件规则显示/隐藏本行。"""
        if isinstance(self.editor, QComboBox):
            self.editor.hidePopup()
        self.setVisible(self.pdef.is_visible(self.project.params))

    def _toggle(self):
        self._plain = not self._plain
        self._render_computed()

    def _render_computed(self):
        if self._raw is None:
            self.value_label.setText("—")
        else:
            s = plain_str(self._raw) if self._plain else fmt_val(self._raw)
            self.value_label.setText(f"{s} {self.pdef.unit}".strip())

    def _fill_choices(self):
        self.editor.clear()
        pdef = self.pdef
        if pdef.key in ("brg_model", "brg_free_model"):
            cat = (self.project.params.get("brg_free_category", "deep_groove")
                   if pdef.key == "brg_free_model"
                   else self.project.params.get("brg_category", "deep_groove"))
            for m in bearings.models(cat):
                self.editor.addItem(
                    f"{m['model']}  ({m['d']:g}×{m['D']:g}×{m['B']:g}, Cr={m['Cr']/1000:g}kN)",
                    m["model"])
        else:
            for label, val in (pdef.choices or []):
                self.editor.addItem(label, val)
        cur = self.project.params.get(pdef.key, pdef.default)
        idx = self.editor.findData(cur)
        if idx < 0 and cur:
            self.editor.addItem(str(cur), cur)
            idx = self.editor.count() - 1
        if idx >= 0:
            self.editor.blockSignals(True)
            self.editor.setCurrentIndex(idx)
            self.editor.blockSignals(False)

    def _on_choice(self, idx):
        self.changed.emit(self.pdef.key, self.editor.itemData(idx))

    def _on_text(self):
        self.changed.emit(self.pdef.key, self.editor.text())

    def refresh(self, engine):
        self.engine = engine
        self.apply_visibility()
        self._render_formula()
        if self.pdef.computed:
            self._raw = engine.computed.get(self.pdef.key)
            self._render_computed()
            return
        if self.pdef.key in ("brg_model", "brg_free_model"):
            self.editor.blockSignals(True)
            self._fill_choices()
            self.editor.blockSignals(False)
            return
        if self.editor is None:
            return
        self.editor.blockSignals(True)
        cur = self.project.params.get(self.pdef.key)
        if isinstance(self.editor, QComboBox):
            idx = self.editor.findData(cur)
            if idx >= 0:
                self.editor.setCurrentIndex(idx)
        elif isinstance(self.editor, QLineEdit):
            self.editor.setText(str(cur))
        elif isinstance(self.editor, QSpinBox):
            self.editor.setValue(int(cur or 0))
        else:
            self.editor.setValue(float(cur or 0))
        self.editor.blockSignals(False)


class InputRow(QWidget):
    """计算区输入行：默认联动引用，可切换手动输入；i 徽标查看解释与公式。"""
    changed = Signal(str, str, str, object)

    def __init__(self, step, inp, engine, parent=None):
        super().__init__(parent)
        self.step_id = step.id
        self.inp = inp
        self.engine = engine
        self.step = step
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(8)

        lb = QLabel(inp.label)
        lb.setFixedWidth(150)
        lb.setToolTip(inp.meaning)
        lay.addWidget(lb)

        self.spin = _num_spin()
        self.spin.valueChanged.connect(self._on_manual)
        self._apply_linked_style(True)
        lay.addWidget(self.spin)

        unit = QLabel(inp.unit)
        unit.setProperty("muted", True)
        unit.setFixedWidth(56)
        lay.addWidget(unit)

        self.source = QComboBox()
        self.source.setMinimumWidth(200)
        self.source.addItem(f"引用：{engine.ref_label(inp.ref)}", "ref")
        self.source.addItem("手动输入", "manual")
        self.source.currentIndexChanged.connect(self._on_source)
        self.source.setToolTip("默认联动引用；直接在左侧数值框修改即自动转为手动输入；"
                               "选回“引用”即恢复联动。")
        lay.addWidget(self.source, 1)

        if inp.conv_note:
            note = QLabel(f"({inp.conv_note})")
            note.setProperty("muted", True)
            note.setFixedWidth(86)
            lay.addWidget(note)
        lay.addWidget(help_button(self._help))

    def _help(self):
        formulas = [(self.engine.flow_section_of(self.step_id), self.step.title,
                     self.engine.expr_html(self.step))]
        meaning = (f"{self.inp.meaning}\n\n默认来源：{self.engine.ref_label(self.inp.ref)}。"
                   f"直接在数值框修改即自动转为手动输入；来源选回“引用”即恢复联动。")
        HelpDialog(self.inp.label, meaning, self.inp.unit, formulas, self).exec()

    def _apply_linked_style(self, linked: bool):
        """联动态浅色底提示；始终可直接编辑（编辑即自动转手动输入）。"""
        if linked:
            self.spin.setStyleSheet(
                "QDoubleSpinBox, QDoubleSpinBox QLineEdit {"
                " background:#f8fafc; color:#1f2937; }")
        else:
            self.spin.setStyleSheet("")

    def _on_manual(self, v):
        self.changed.emit(self.step_id, self.inp.key, "manual", float(v))

    def _on_source(self, idx):
        mode = self.source.itemData(idx)
        if mode == "manual":
            self.changed.emit(self.step_id, self.inp.key, "manual", self.spin.value())
        else:
            self.changed.emit(self.step_id, self.inp.key, "ref", None)

    def refresh(self, engine, step):
        self.engine = engine
        detail = engine.results[step.id].details.get(self.inp.key)
        if detail is None:
            return
        self.spin.blockSignals(True)
        self.source.blockSignals(True)
        raw = detail.raw
        self.spin.setValue(float(raw) if isinstance(raw, (int, float)) else 0.0)
        self._apply_linked_style(detail.mode != "manual")
        self.source.setCurrentIndex(0 if detail.mode == "ref" else 1)
        self.source.setToolTip(f"当前来源：{detail.ref_label}\n含义：{self.inp.meaning}")
        self.spin.blockSignals(False)
        self.source.blockSignals(False)


class StepCard(QFrame):
    """一个计算步骤：表达式 + 输入 + 计算过程 + 校核结论 + 说明。"""
    input_changed = Signal(str, str, str, object)

    def __init__(self, step, engine, parent=None):
        super().__init__(parent)
        self.step = step
        self.setProperty("card", True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(8)

        head = QHBoxLayout()
        bar = QFrame()
        bar.setFixedWidth(4)
        bar.setStyleSheet("background:#2563eb; border-radius:2px;")
        head.addWidget(bar)
        title = QLabel(step.title)
        title.setProperty("h2", True)
        head.addWidget(title)
        head.addStretch(1)
        self.result_label = QLabel("—")
        self.result_label.setProperty("result", True)
        head.addWidget(self.result_label)
        self.status_chip = chip("—", "info")
        head.addWidget(self.status_chip)
        lay.addLayout(head)

        if step.desc:
            lay.addWidget(muted(step.desc))

        self.formula_label = QLabel(engine.expr_html(step))
        self.formula_label.setProperty("formula", True)
        self.formula_label.setTextFormat(Qt.RichText)
        self.formula_label.setWordWrap(True)
        lay.addWidget(self.formula_label)

        grid = QVBoxLayout()
        grid.setSpacing(2)
        self.rows = {}
        for inp in step.inputs:
            row = InputRow(step, inp, engine)
            row.changed.connect(self.input_changed)
            grid.addWidget(row)
            self.rows[inp.key] = row
        lay.addLayout(grid)

        self.process_label = QLabel()
        self.process_label.setProperty("process", True)
        self.process_label.setWordWrap(True)
        self.process_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(self.process_label)

        self.check_label = QLabel()
        self.check_label.setWordWrap(True)
        lay.addWidget(self.check_label)

        if step.note:
            lay.addWidget(muted("说明：" + step.note))

    def refresh(self, engine):
        r = engine.results.get(self.step.id)
        if r is None:
            return
        self.formula_label.setText(engine.expr_html(self.step))
        self.result_label.setText(engine.result_text(self.step))
        self.process_label.setText("计算过程：" + r.process)
        if r.check_status is True:
            self.status_chip.setText("满足")
            self.status_chip.setProperty("chip", "ok")
            self.check_label.setText("√ " + r.check_text)
            self.check_label.setStyleSheet("color:#15803d;")
            self.check_label.show()
        elif r.check_status is False:
            self.status_chip.setText("不满足")
            self.status_chip.setProperty("chip", "bad")
            self.check_label.setText("× " + r.check_text)
            self.check_label.setStyleSheet("color:#b91c1c;")
            self.check_label.show()
        else:
            self.status_chip.setText("计算值")
            self.status_chip.setProperty("chip", "info")
            if r.check_text:
                self.check_label.setText(r.check_text)
                self.check_label.setStyleSheet("color:#6b7280;")
                self.check_label.show()
            else:
                self.check_label.hide()
        self.status_chip.style().unpolish(self.status_chip)
        self.status_chip.style().polish(self.status_chip)
        for row in self.rows.values():
            row.refresh(engine, self.step)