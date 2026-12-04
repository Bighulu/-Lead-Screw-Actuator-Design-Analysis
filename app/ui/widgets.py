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
from ..core.engine import unit_group_for, convert_unit, UNIT_GROUPS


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


from ..core import GITHUB_URL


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
    """隐藏所有下拉弹窗与打开的帮助弹窗（显隐/重建/切换前调用）。

    下拉弹窗是独立的顶层窗口，可能已脱离原 widget 树，因此同时遍历
    QApplication 的顶层窗口关闭 ComboBox 弹窗容器。
    """
    if widget is None:
        return
    for combo in widget.findChildren(QComboBox):
        combo.hidePopup()
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    if app:
        for top in app.topLevelWidgets():
            if top.isVisible() and "ComboBoxPrivateContainer" in type(top).__name__:
                top.hide()
    for dlg in widget.findChildren(QDialog):
        if dlg.isVisible():
            dlg.hide()


class CollapsibleBox(QFrame):
    """可折叠分组：点击标题展开/收起内容，默认收起。

    构造阶段只隐藏内容（setVisible(False) 安全）；绝不在此处 setVisible(True)，
    避免未挂父控件时被 Qt 当成顶层窗口弹出。
    """

    def __init__(self, title, parent=None):
        super().__init__(parent)
        self.setProperty("card", True)
        self._title = title
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.toggle = QPushButton("▸  " + title)
        self.toggle.setCheckable(True)
        self.toggle.setChecked(False)
        self.toggle.setProperty("flat", True)
        self.toggle.setCursor(Qt.PointingHandCursor)
        self.toggle.setStyleSheet(
            "QPushButton { text-align:left; font-weight:bold; color:#374151;"
            " padding:8px 12px; border-radius:8px; }"
            "QPushButton:hover { background:#eff6ff; }"
            "QPushButton:checked { color:#1d4ed8; }")
        self.toggle.toggled.connect(self._on_toggled)
        outer.addWidget(self.toggle)
        self.content = QWidget()
        self.content_layout = QVBoxLayout(self.content)
        self.content_layout.setContentsMargins(14, 2, 14, 12)
        self.content_layout.setSpacing(6)
        outer.addWidget(self.content)
        self.content.hide()

    def _on_toggled(self, checked):
        self.toggle.setText(("▾  " if checked else "▸  ") + self._title)
        self.content.setVisible(checked)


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

    def __init__(self, pdef, project, engine, parent=None, custom_rows=None):
        super().__init__(parent)
        self.pdef = pdef
        self.project = project
        self.engine = engine
        self._plain = False
        self._raw = None
        # 国标轴承型号行：下方挂一个可折叠的只读数据核对区。
        # 非标型号行：下方挂一个可折叠的可编辑数据区（内含全部非标字段）。
        # 仅这两类行改用外层纵向布局，其它参数行保持原来的单行横向布局不变。
        self.is_bearing_model = pdef.key in ("brg_model", "brg_free_model")
        self.is_custom_entry = pdef.key in ("brg_custom_model", "brg_free_custom_model")
        self.custom_rows = custom_rows if custom_rows is not None else []
        self.summary_label = None
        self.detail_panel = None
        self.detail_toggle = None
        self.detail_state_key = None
        self.detail_end = None
        self._detail_labels = {}
        if self.is_bearing_model or self.is_custom_entry:
            outer = QVBoxLayout(self)
            outer.setContentsMargins(0, 0, 0, 0)
            outer.setSpacing(0)
            row_host = QWidget()
            lay = QHBoxLayout(row_host)
            outer.addWidget(row_host)
        else:
            lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 3, 8, 3)
        lay.setSpacing(8)

        # 名称：左对齐；符号用独立 QLabel + QFont 保证公式字体真正生效
        name_wrap = QHBoxLayout()
        name_wrap.setSpacing(4)
        self.label = QLabel(pdef.label)
        self.label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        from ..core.engine import shared_param_key
        shared_hint = ("\n\n【全局共享字段】此参数被多个计算栏位共同引用，"
                       "在此修改会自动同步到所有相关计算步骤。"
                       if shared_param_key(f"p:{pdef.key}") else "")
        self.label.setToolTip(pdef.meaning + shared_hint)
        name_wrap.addWidget(self.label)
        sym = pdef.symbol if pdef.symbol and pdef.symbol != "—" else ""
        # 与公式完全相同的字体机制：用 QSS property selector（symbol=true），
        # 优先级高于全局 * 字体，确保 Cambria Math 斜体真正生效（内联字体被全局样式覆盖）
        self.symbol_label = QLabel(sym)
        self.symbol_label.setProperty("symbol", True)
        if sym:
            self.symbol_label.setToolTip("参数符号（与公式中一致）")
        name_wrap.addWidget(self.symbol_label)
        name_wrap.addStretch(1)
        name_container = QWidget()
        name_container.setLayout(name_wrap)
        name_container.setFixedWidth(210)
        lay.addWidget(name_container)

        # 名称与输入框之间：对应计算公式（符号表达式）
        self.formula_label = QLabel()
        self.formula_label.setProperty("formula", True)
        self.formula_label.setTextFormat(Qt.RichText)
        self.formula_label.setWordWrap(True)
        self.formula_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.formula_label.setMinimumWidth(180)
        lay.addWidget(self.formula_label, 1)

        # 单位切换支持：内部始终用基准单位存储，界面按所选单位显示
        self.unit_group = unit_group_for(pdef.key)
        self.unit_key = f"_unit_{pdef.key}"
        self.current_unit = project.params.get(self.unit_key)
        if self.unit_group:
            valid = [u for u, _ in UNIT_GROUPS[self.unit_group]["units"]]
            if self.current_unit not in valid:
                self.current_unit = UNIT_GROUPS[self.unit_group].get(
                    "default_display", UNIT_GROUPS[self.unit_group]["base"])
        else:
            self.current_unit = None

        self.editor = None
        self.value_label = None
        self.unit_combo = None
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
            base_val = float(project.params.get(pdef.key, pdef.default) or 0.0)
            shown = self._to_current(base_val)
            self.editor = _num_spin(shown)
            self.editor.valueChanged.connect(self._on_value)
            editor_wrap.addWidget(self.editor)
            if self.unit_group:
                self.unit_combo = QComboBox()
                for u, _ in UNIT_GROUPS[self.unit_group]["units"]:
                    self.unit_combo.addItem(u, u)
                idx = self.unit_combo.findData(self.current_unit)
                if idx >= 0:
                    self.unit_combo.setCurrentIndex(idx)
                self.unit_combo.setToolTip("切换显示单位；内部计算自动换算，不影响公式")
                self.unit_combo.currentIndexChanged.connect(self._on_unit_change)
                editor_wrap.addWidget(self.unit_combo)
        if self.is_custom_entry:
            # 收起时用只读摘要替代型号输入框；展开时恢复输入框
            self.summary_label = QLabel("型号：—")
            self.summary_label.setProperty("muted", True)
            editor_wrap.addWidget(self.summary_label)
            self.summary_label.setVisible(False)
        lay.addLayout(editor_wrap)

        # 单位：右对齐，位于输入框之后（支持切换时显示当前单位）
        self.unit = QLabel(self.current_unit or pdef.unit)
        self.unit.setProperty("muted", True)
        self.unit.setFixedWidth(64)
        self.unit.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        # 可切换单位的参数：单位下拉已显示当前单位，右侧默认单位标签隐藏
        if self.unit_group:
            self.unit.hide()
        lay.addWidget(self.unit)
        lay.addWidget(help_button(self._help))
        if self.is_bearing_model:
            self.detail_end = "brg_free" if pdef.key == "brg_free_model" else "brg"
            self.detail_state_key = f"_show_{self.detail_end}_detail"
            self.detail_toggle = QPushButton("展开数据")
            self.detail_toggle.setCheckable(True)
            self.detail_toggle.setProperty("flat", True)
            self.detail_toggle.setCursor(Qt.PointingHandCursor)
            self.detail_toggle.setToolTip(
                "展开/收起国标轴承库的只读参数，便于核对所选型号数据是否正确")
            self.detail_toggle.toggled.connect(self._on_detail_toggled)
            lay.addWidget(self.detail_toggle)
            self.detail_panel = self._build_detail_panel()
            outer.addWidget(self.detail_panel)
            # 构造阶段只隐藏（安全）；显示状态由 refresh() 在挂到布局后统一应用，
            # 避免未挂父控件时 setVisible(True) 弹出顶层窗口。
            self.detail_panel.setVisible(False)
        if self.is_custom_entry:
            self.detail_end = "brg_free" if pdef.key == "brg_free_custom_model" else "brg"
            self.detail_state_key = f"_show_{self.detail_end}_custom_detail"
            self.detail_toggle = QPushButton("收起数据")
            self.detail_toggle.setCheckable(True)
            self.detail_toggle.setProperty("flat", True)
            self.detail_toggle.setCursor(Qt.PointingHandCursor)
            self.detail_toggle.setToolTip(
                "展开/收起非标轴承的可编辑参数；收起后仅显示型号摘要")
            self.detail_toggle.toggled.connect(self._on_detail_toggled)
            lay.addWidget(self.detail_toggle)
            self.detail_panel = QFrame()
            self.detail_panel.setProperty("card", True)
            pl = QVBoxLayout(self.detail_panel)
            pl.setContentsMargins(12, 10, 12, 10)
            pl.setSpacing(2)
            head = QLabel("非标轴承参数（可编辑，修改后自动参与计算）")
            head.setProperty("muted", True)
            pl.addWidget(head)
            # 子行由 SelectionPage 构造完所有参数后统一挂入（入口字段排在子字段之前）
            outer.addWidget(self.detail_panel)
            self.detail_panel.setVisible(False)
        # 关键：构造阶段不调用 setVisible——此时本控件尚未加入父布局，
        # setVisible(True) 会让 Qt 把它当成独立顶层窗口弹出（打开项目时疯狂弹窗的根因）。
        # 显隐统一由 SelectionPage.refresh() 在控件挂到布局后调用 apply_visibility() 应用。

    def _help(self):
        HelpDialog(self.pdef.label, self.pdef.meaning, self.pdef.unit,
                   param_formulas(self.engine, self.pdef.key), self).exec()

    def attach_custom_rows(self):
        """把非标字段子行挂入面板（构造结束后调用，入口字段排在子字段之前）。"""
        if not self.is_custom_entry or self.detail_panel is None:
            return
        pl = self.detail_panel.layout()
        for child in self.custom_rows:
            pl.addWidget(child)

    def _build_detail_panel(self):
        """国标轴承库只读明细面板（固定在型号行下方，可折叠）。"""
        panel = QFrame()
        panel.setProperty("card", True)
        vl = QVBoxLayout(panel)
        vl.setContentsMargins(12, 10, 12, 10)
        vl.setSpacing(6)
        head = QLabel("国标轴承库数据 · 只读（切换型号/类别后自动更新）")
        head.setProperty("muted", True)
        vl.addWidget(head)
        grid = QGridLayout()
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(4)
        fields = [
            ("类别", "", "category", ""),
            ("型号", "", "model", ""),
            ("内径", "d", "d", "mm"),
            ("外径", "D", "D", "mm"),
            ("宽度", "B", "B", "mm"),
            ("额定动载荷", "Cr", "Cr", "N"),
            ("额定静载荷", "C0r", "C0r", "N"),
            ("判断系数", "e", "e", ""),
            ("动载荷系数", "X", "X", ""),
            ("动载荷系数", "Y", "Y", ""),
            ("静载荷系数", "X0", "X0", ""),
            ("静载荷系数", "Y0", "Y0", ""),
            ("接触角", "α", "angle", "°"),
            ("寿命指数", "ε", "life_exp", ""),
            ("多联指数", "", "row_exp", ""),
        ]
        self._detail_labels = {}
        for idx, (name, sym, key, unit) in enumerate(fields):
            cell = QWidget()
            h = QHBoxLayout(cell)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(4)
            nlb = QLabel(name)
            nlb.setProperty("muted", True)
            slab = QLabel(sym)
            slab.setProperty("symbol", True)
            vlb = QLabel("—")
            vlb.setTextInteractionFlags(Qt.TextSelectableByMouse)
            h.addWidget(nlb)
            h.addWidget(slab)
            h.addWidget(vlb, 1)
            grid.addWidget(cell, idx // 3, idx % 3)
            self._detail_labels[key] = (vlb, unit)
        vl.addLayout(grid)
        note = QLabel("数据直接取自国标轴承库，不可手动修改；如需自定义请切换为“非标型号”。")
        note.setProperty("muted", True)
        note.setWordWrap(True)
        vl.addWidget(note)
        return panel

    def _fill_bearing_detail(self):
        """从轴承库读取当前国标型号的生效字段，刷新只读明细。"""
        if not self._detail_labels or not self.detail_end:
            return
        end = self.detail_end
        fields = bearings.bearing_fields_for(self.project.params, end)
        cat_key = self.project.params.get(f"{end}_category", "deep_groove")
        cat = bearings.categories().get(cat_key, {})
        cat_name = cat.get("name", cat_key)
        if cat.get("standard"):
            cat_name += f"（{cat['standard']}）"
        fields["category"] = cat_name
        fields["model"] = self.project.params.get(f"{end}_model", "") or "—"

        def _num(v):
            if isinstance(v, (int, float)):
                return f"{v:g}"
            return str(v) if v not in (None, "") else "—"

        for key, (lb, unit) in self._detail_labels.items():
            v = fields.get(key)
            if key in ("Cr", "C0r") and isinstance(v, (int, float)):
                text = f"{v / 1000:g} kN（{v:g} N）"
            elif key == "life_exp" and isinstance(v, (int, float)):
                text = ("3（球）" if abs(v - 3) < 1e-6 else
                        "10/3（滚子）" if abs(v - 10 / 3) < 1e-3 else _num(v))
            elif key == "row_exp" and isinstance(v, (int, float)):
                text = ("0.7（球）" if abs(v - 0.7) < 1e-6 else
                        "7/9（滚子）" if abs(v - 7 / 9) < 1e-3 else _num(v))
            else:
                text = _num(v)
                if unit and text != "—":
                    text += f" {unit}"
            lb.setText(text)

    def _on_detail_toggled(self, checked):
        if self.detail_panel is not None:
            self.detail_panel.setVisible(checked)
            self.detail_toggle.setText("收起数据" if checked else "展开数据")
            if checked and self.is_bearing_model:
                self._fill_bearing_detail()
            if self.is_custom_entry and self.editor is not None and self.summary_label is not None:
                self.editor.setVisible(checked)
                self.summary_label.setVisible(not checked)
                if not checked:
                    self.summary_label.setText(
                        f"型号：{self.project.params.get(self.pdef.key, '') or '—'}")
        if self.detail_state_key:
            # 走统一的选型参数变更通道：状态写入项目文件，切换/重建后仍保持
            self.changed.emit(self.detail_state_key, bool(checked))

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

    def _to_current(self, base_value: float) -> float:
        """基准单位值 → 当前显示单位值。"""
        if not self.unit_group:
            return base_value
        base = UNIT_GROUPS[self.unit_group]["base"]
        return convert_unit(base_value, self.unit_group, base, self.current_unit)

    def _to_base(self, shown_value: float) -> float:
        """当前显示单位值 → 基准单位值。"""
        if not self.unit_group:
            return shown_value
        base = UNIT_GROUPS[self.unit_group]["base"]
        return convert_unit(shown_value, self.unit_group, self.current_unit, base)

    def _on_value(self, v):
        self.changed.emit(self.pdef.key, float(self._to_base(float(v))))

    def _on_unit_change(self, idx):
        """切换单位：保持基准值不变，仅重算显示值。"""
        new_unit = self.unit_combo.itemData(idx)
        if not new_unit or new_unit == self.current_unit:
            return
        old_unit = self.current_unit
        self.current_unit = new_unit
        base = UNIT_GROUPS[self.unit_group]["base"]
        shown = self.editor.value()
        base_val = convert_unit(shown, self.unit_group, old_unit, base)
        self.editor.blockSignals(True)
        self.editor.setValue(self._to_current(base_val))
        self.editor.blockSignals(False)
        self.unit.setText(new_unit)
        # 单位选择持久化到项目参数（键 _unit_<key>）
        self.changed.emit(self.unit_key, new_unit)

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
        # 选择瞬间立即收起下拉弹窗，避免切换/重建时残留浮动窗口
        self.editor.hidePopup()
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
            if self.detail_panel is not None:
                show = bool(self.project.params.get(self.detail_state_key, False))
                self.detail_toggle.blockSignals(True)
                self.detail_toggle.setChecked(show)
                self.detail_toggle.setText("收起数据" if show else "展开数据")
                self.detail_toggle.blockSignals(False)
                self._fill_bearing_detail()
                self.detail_panel.setVisible(show)
            return
        if self.editor is None:
            return
        # 单位选择同步（可能被导入项目改变）
        if self.unit_group and self.unit_combo:
            saved_unit = self.project.params.get(
                self.unit_key,
                UNIT_GROUPS[self.unit_group].get("default_display", UNIT_GROUPS[self.unit_group]["base"]))
            if saved_unit != self.current_unit:
                self.current_unit = saved_unit
                idx = self.unit_combo.findData(saved_unit)
                if idx >= 0:
                    self.unit_combo.blockSignals(True)
                    self.unit_combo.setCurrentIndex(idx)
                    self.unit_combo.blockSignals(False)
                self.unit.setText(saved_unit)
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
            self.editor.setValue(self._to_current(float(cur or 0)))
        self.editor.blockSignals(False)
        if self.is_custom_entry and self.detail_panel is not None:
            # 默认展开便于填写；收起状态随项目保存，重开后保持一致
            show = bool(self.project.params.get(self.detail_state_key, True))
            self.detail_toggle.blockSignals(True)
            self.detail_toggle.setChecked(show)
            self.detail_toggle.setText("收起数据" if show else "展开数据")
            self.detail_toggle.blockSignals(False)
            self.detail_panel.setVisible(show)
            self.editor.setVisible(show)
            self.summary_label.setVisible(not show)
            self.summary_label.setText(
                f"型号：{self.project.params.get(self.pdef.key, '') or '—'}")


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

        # 名称 + 公式符号（Cambria Math 斜体，与公式一致）
        name_wrap = QHBoxLayout()
        name_wrap.setSpacing(4)
        lb = QLabel(inp.label)
        lb.setToolTip(inp.meaning)
        name_wrap.addWidget(lb)
        sym = inp.symbol if inp.symbol and inp.symbol != "—" else ""
        if sym:
            sym_lb = QLabel(sym)
            sym_lb.setProperty("symbol", True)
            sym_lb.setToolTip("输入项符号（与公式中一致）")
            name_wrap.addWidget(sym_lb)
        name_wrap.addStretch(1)
        name_box = QWidget()
        name_box.setLayout(name_wrap)
        name_box.setFixedWidth(150)
        lay.addWidget(name_box)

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
        if inp.shared:
            # 共享字段：数值框修改即回写全局参数，所有栏位同步
            self.source.addItem("手动输入（同步全部栏位）", "manual")
            self.source.setToolTip("此为全局共享字段（导程/效率/设计力等）。"
                                   "在此修改会同步到设计选型参数栏及所有引用位置；"
                                   "选回“引用”恢复默认值来源。")
        else:
            self.source.addItem("手动输入", "manual")
            self.source.setToolTip("默认联动引用；直接在左侧数值框修改即自动转为手动输入；"
                                   "选回“引用”即恢复联动。")
        self.source.currentIndexChanged.connect(self._on_source)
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
        # 按获取方式/条件显示或隐藏本输入行（结构恒定，仅刷新显隐）
        self.setVisible(self.inp.is_visible(engine.project.params))
        if isinstance(self.source, QComboBox):
            self.source.hidePopup()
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
        title = QLabel(engine.step_title(step))
        title.setProperty("h2", True)
        self.title_label = title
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

        check_head = QHBoxLayout()
        check_head.setSpacing(6)
        self.check_label = QLabel()
        self.check_label.setWordWrap(True)
        check_head.addWidget(self.check_label, 1)
        self.check_toggle = QPushButton("查看依据 ▸")
        self.check_toggle.setStyleSheet(
            "QPushButton { border:none; background:transparent; color:#2563eb;"
            " font-size:9pt; padding:2px 6px; text-align:left; }"
            "QPushButton:hover { background:#eff6ff; border-radius:6px; }")
        self.check_toggle.setCheckable(True)
        self.check_toggle.setCursor(Qt.PointingHandCursor)
        self.check_toggle.setToolTip("展开查看判定来源、阈值依据、公式与代入过程")
        self.check_toggle.toggled.connect(self._on_check_toggled)
        check_head.addWidget(self.check_toggle)
        lay.addLayout(check_head)

        # 判定依据详情：默认收起。构造阶段只隐藏，避免在未挂布局时触发顶层窗口。
        self.check_detail = QFrame()
        self.check_detail.setProperty("card", True)
        vl = QVBoxLayout(self.check_detail)
        vl.setContentsMargins(12, 8, 12, 8)
        vl.setSpacing(5)
        self.check_detail_label = QLabel()
        self.check_detail_label.setTextFormat(Qt.RichText)
        self.check_detail_label.setWordWrap(True)
        self.check_detail_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        vl.addWidget(self.check_detail_label)
        lay.addWidget(self.check_detail)
        self.check_detail.hide()

        if step.note:
            lay.addWidget(muted("说明：" + step.note))

    def refresh(self, engine):
        r = engine.results.get(self.step.id)
        if r is None:
            return
        self.title_label.setText(engine.step_title(self.step))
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
        self._render_check_detail(engine, r)
        for row in self.rows.values():
            row.refresh(engine, self.step)

    def _on_check_toggled(self, checked):
        self.check_detail.setVisible(checked)
        self.check_toggle.setText("收起依据 ▾" if checked else "查看依据 ▸")

    def _render_check_detail(self, engine, r):
        """自动生成判定详情：来源 / 阈值依据 / 公式 / 代入过程 / 输入来源。"""
        step = self.step
        sec = engine.flow_section_of(step.id)
        parts = [f"<b>判定来源</b>：{sec} → {engine.step_title(step)}"]
        if step.check_source:
            parts.append(f"<b>判定标准来源</b>：{step.check_source}")
        elif step.desc:
            parts.append(f"<b>步骤说明</b>：{step.desc}")
        if r.check_text:
            color = "#15803d" if r.check_status is True else (
                "#b91c1c" if r.check_status is False else "#6b7280")
            parts.append(f'<b>判定结论与阈值依据</b>：<span style="color:{color}">{r.check_text}</span>')
        parts.append(f"<b>计算依据（公式）</b>：{engine.expr_html(step)}")
        parts.append(f"<b>形成过程</b>：{r.process}")
        if r.details:
            lines = []
            for inp in step.inputs:
                d = r.details.get(inp.key)
                if d is None:
                    continue
                raw = d.raw
                val = f"{raw:g}" if isinstance(raw, (int, float)) else str(raw)
                conv = f"（{d.conv_note}）" if d.conv_note else ""
                lines.append(f"· {inp.label}：{val} {inp.unit}{conv} ← {d.ref_label}")
            if lines:
                parts.append("<b>输入来源与数值</b>：<br>" + "<br>".join(lines))
        # 轴承联动数据源：本步直接或经上游一步（s:）引用轴承样册字段时展示。
        # 轴承数据变化后 refresh 会重算并自动刷新这些显示。
        bearing_details = [
            d for d in r.details.values()
            if d.ref.startswith(("b:", "bf:"))
        ]
        if not bearing_details:
            # 沿 s: 引用链向上递归追溯，直到找到取自轴承样册的字段
            seen = {step.id}
            queue = [d.ref[2:] for d in r.details.values() if d.ref.startswith("s:")]
            while queue and not bearing_details:
                sid = queue.pop(0)
                if sid in seen:
                    continue
                seen.add(sid)
                upstream = engine.results.get(sid)
                if upstream is None:
                    continue
                for d in upstream.details.values():
                    if d.ref.startswith(("b:", "bf:")):
                        bearing_details.append(d)
                    elif d.ref.startswith("s:"):
                        queue.append(d.ref[2:])
        if bearing_details:
            end = "brg_free" if any(d.ref.startswith("bf:") for d in bearing_details) else "brg"
            params = engine.project.params
            model = params.get(f"{end}_model", "") or "—"
            cat = params.get(f"{end}_category", "")
            fields = bearings.bearing_fields_for(params, end)
            cr = fields.get("Cr")
            c0r = fields.get("C0r")
            parts.append(
                "<b>轴承联动数据源</b>："
                f"{'游动端' if end == 'brg_free' else '固定端'}型号 {model}"
                f"（类别 {cat}，Cr={cr:g} N，C0r={c0r:g} N）；"
                "轴承型号/载荷变化后本步结果自动重算并保持与选型栏一致。"
                if isinstance(cr, (int, float)) and isinstance(c0r, (int, float))
                else "<b>轴承联动数据源</b>：取自所选型号样册，随轴承数据自动重算。")
            # 速度类联动：轴承循环寿命按当前运行速度/行程估算工作小时数
            if step.id.endswith("cycles") and "brg" in step.id:
                hours = engine.hours_from_cycles(r.value) if hasattr(engine, "hours_from_cycles") else None
                if hours:
                    parts.append(
                        f"<b>速度类联动（估算）</b>：按运行速度 v={params.get('v', 0):g} mm/s、"
                        f"行程 S={params.get('S', 0):g} mm 估算，"
                        f"该寿命约 {hours:.1f} 工作小时；轴承数据或运行速度变化后同步重算。")
        if step.note:
            parts.append(f"<b>补充说明</b>：{step.note}")
        self.check_detail_label.setText("<br>".join(parts))
