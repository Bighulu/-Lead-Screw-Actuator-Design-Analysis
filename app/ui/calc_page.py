# -*- coding: utf-8 -*-
"""设计计算区页：按章节展示计算步骤卡片。"""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget, QScrollArea, QVBoxLayout, QLabel

from .widgets import StepCard, muted


class CalcPage(QScrollArea):
    input_changed = Signal(str, str, str, object)

    def __init__(self, section, engine, parent=None):
        super().__init__(parent)
        self.section = section
        self.setWidgetResizable(True)
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(18, 14, 18, 18)
        lay.setSpacing(12)

        title = QLabel(section.title)
        title.setProperty("h1", True)
        lay.addWidget(title)
        if section.desc:
            lay.addWidget(muted(section.desc))

        self.cards = []
        for step in section.steps:
            card = StepCard(step, engine)
            card.input_changed.connect(self.input_changed)
            lay.addWidget(card)
            self.cards.append(card)
        lay.addStretch(1)
        self.setWidget(inner)

    def refresh(self, engine):
        for card in self.cards:
            card.refresh(engine)
            key = card.step.hide_when_zero
            if not key:
                continue
            value = engine.project.params.get(key, 0)
            try:
                visible = float(value or 0) != 0
            except (TypeError, ValueError):
                visible = False
            card.setVisible(visible)