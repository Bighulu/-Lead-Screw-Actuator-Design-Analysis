# -*- coding: utf-8 -*-
"""设计选型参数页：分组参数表，可计算结果自动回填。丝杆类型创建时确定、不可更改。"""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget, QScrollArea, QVBoxLayout, QHBoxLayout, QGroupBox, QLabel,
)

from PySide6.QtCore import Qt
from .widgets import ParamRow, muted, chip
from ..core.formulas import SCREW_TYPES, type_name, key_steps

# 非标轴承字段归属：入口字段与其子字段收进同一个可折叠面板
_CUSTOM_OWNER = {
    "brg_custom_model": "brg", "brg_Cr": "brg", "brg_C0r": "brg",
    "brg_d": "brg", "brg_D": "brg", "brg_B": "brg",
    "brg_X0": "brg", "brg_Y0": "brg", "brg_e": "brg",
    "brg_X": "brg", "brg_Y": "brg", "brg_angle": "brg",
    "brg_life_exp": "brg", "brg_row_exp": "brg",
    "brg_free_custom_model": "brg_free", "brg_free_Cr": "brg_free",
    "brg_free_C0r": "brg_free", "brg_free_d": "brg_free",
    "brg_free_D": "brg_free", "brg_free_B": "brg_free",
    "brg_free_X0": "brg_free", "brg_free_Y0": "brg_free",
    "brg_free_e": "brg_free", "brg_free_X": "brg_free",
    "brg_free_Y": "brg_free", "brg_free_angle": "brg_free",
    "brg_free_life_exp": "brg_free", "brg_free_row_exp": "brg_free",
}


class SelectionPage(QScrollArea):
    param_changed = Signal(str, object)

    def __init__(self, flow, project, engine, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(20, 16, 20, 20)
        lay.setSpacing(12)

        title = QLabel("设计选型参数")
        title.setProperty("h1", True)
        lay.addWidget(title)

        # 丝杆类型：创建时确定，此处仅展示
        type_box = QGroupBox("丝杆电缸类型（创建时确定，不可更改）")
        tl = QHBoxLayout(type_box)
        tl.setSpacing(10)
        tl.addWidget(chip(type_name(project.screw_type), "info"))
        self.type_desc = QLabel(SCREW_TYPES.get(project.screw_type, {}).get("desc", ""))
        self.type_desc.setProperty("muted", True)
        self.type_desc.setWordWrap(True)
        tl.addWidget(self.type_desc, 1)
        lay.addWidget(type_box)

        # 创建项目后按丝杆类型展示对应计算方式（关键公式）；新建阶段不展示
        self.formula_box = QGroupBox("本类型计算方式（关键公式）")
        fl = QVBoxLayout(self.formula_box)
        fl.setSpacing(6)
        for step in key_steps(project.screw_type, engine.flow):
            row = QHBoxLayout()
            row.setSpacing(8)
            name = QLabel(step.title)
            name.setFixedWidth(150)
            name.setProperty("muted", True)
            row.addWidget(name)
            expr = QLabel(engine.expr_html(step))
            expr.setTextFormat(Qt.RichText)
            expr.setProperty("formula", True)
            expr.setWordWrap(True)
            row.addWidget(expr, 1)
            fl.addLayout(row)
        lay.addWidget(self.formula_box)

        lay.addWidget(muted("填写常规选型参数后，下方各计算区自动联动引用；带“自动计算”标记的结果由计算区回填。"
                            "点击圆形 i 徽标查看大白话解释与相关公式；双击数值框或点击自动结果可切换 科学计数 / 普通数字。"))

        self.rows = {}
        custom_children = {"brg": [], "brg_free": []}
        for gname, pdefs in flow.param_groups:
            box = QGroupBox(gname)
            blay = QVBoxLayout(box)
            blay.setSpacing(2)
            for p in pdefs:
                owner = _CUSTOM_OWNER.get(p.key)
                row = ParamRow(p, project, engine,
                               custom_rows=custom_children.get(owner) if owner else None)
                row.changed.connect(self.param_changed)
                if p.key in ("brg_custom_model", "brg_free_custom_model"):
                    blay.addWidget(row)
                elif owner:
                    custom_children[owner].append(row)
                else:
                    blay.addWidget(row)
                self.rows[p.key] = row
            lay.addWidget(box)
        # 非标入口字段排在子字段之前，构造完成后统一挂入面板
        for key in ("brg_custom_model", "brg_free_custom_model"):
            if key in self.rows:
                self.rows[key].attach_custom_rows()
        lay.addStretch(1)
        self.setWidget(inner)

    def refresh(self, engine):
        for row in self.rows.values():
            row.refresh(engine)