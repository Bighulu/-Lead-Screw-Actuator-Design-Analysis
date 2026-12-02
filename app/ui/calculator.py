# -*- coding: utf-8 -*-
"""科学计算器：独立窗口，可随时打开验算；支持键盘直接输入与按钮点击联动。"""
from __future__ import annotations

import math
import re

from PySide6.QtCore import Qt, QStringListModel
from PySide6.QtGui import QKeyEvent, QFont
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton,
    QLineEdit, QListView,
)


class CalculatorDialog(QDialog):
    """非模态科学计算器：数字/函数按钮 + 键盘直接输入，实时显示结果。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("科学计算器 · 随时验算")
        self.setMinimumSize(420, 520)
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(8)

        tip = QLabel("可直接用键盘输入表达式（支持 × ÷ √ π sin cos tan log ln x² 等），回车或 = 计算")
        tip.setProperty("muted", True)
        tip.setWordWrap(True)
        lay.addWidget(tip)

        # 表达式输入 + 结果显示（键盘直接联动）
        self.expr = QLineEdit()
        self.expr.setPlaceholderText("例如：(1.27-0.25)*2*3.14159*0.8/0.003")
        self.expr.setAlignment(Qt.AlignRight)
        f = QFont("Cambria Math")
        f.setPointSizeF(15)
        self.expr.setFont(f)
        self.expr.textChanged.connect(self._preview)
        self.expr.returnPressed.connect(self._calculate)
        self.expr.installEventFilter(self)
        lay.addWidget(self.expr)

        self.preview = QLabel("结果：—")
        self.preview.setProperty("result", True)
        self.preview.setAlignment(Qt.AlignRight)
        lay.addWidget(self.preview)

        # 按钮布局：[文字(显示), 插入文本]
        buttons = [
            ("sin(", "sin("), ("cos(", "cos("), ("tan(", "tan("), ("ln(", "ln("),
            ("log(", "log("), ("√(", "sqrt("), ("x²", "^2"), ("π", "pi"),
            ("(", "("), (")", ")"), ("%", "/100"), ("C", "__clear__"),
            ("7", "7"), ("8", "8"), ("9", "9"), ("÷", "/"),
            ("4", "4"), ("5", "5"), ("6", "6"), ("×", "*"),
            ("1", "1"), ("2", "2"), ("3", "3"), ("−", "-"),
            ("0", "0"), (".", "."), ("⌫", "__back__"), ("=", "__eq__"),
        ]
        grid = QGridLayout()
        grid.setSpacing(6)
        cols = 4
        for i, (label, ins) in enumerate(buttons):
            b = QPushButton(label)
            if label == "=":
                b.setProperty("primary", True)
            if ins == "__clear__":
                b.setProperty("danger", True)
            b.clicked.connect(lambda _=False, t=ins: self._press(t))
            grid.addWidget(b, i // cols, i % cols)
        lay.addLayout(grid)

        # 历史记录
        lay.addWidget(QLabel("历史记录："))
        self.history_model = QStringListModel()
        self.history_view = QListView()
        self.history_view.setModel(self.history_model)
        self.history_view.setMaximumHeight(110)
        self.history_view.doubleClicked.connect(self._reuse_history)
        lay.addWidget(self.history_view)

        self._history: list[str] = []

    # ---------------------------------------------------------------- 事件
    def eventFilter(self, obj, ev):
        """把表达式框里的按键 "=" 也当成计算，其余交给 QLineEdit 原生处理。"""
        if obj is self.expr and isinstance(ev, QKeyEvent):
            if ev.text() == "=":
                self._calculate()
                return True
        return super().eventFilter(obj, ev)

    def _press(self, token: str):
        if token == "__clear__":
            self.expr.clear()
            self.preview.setText("结果：—")
            self.expr.setFocus()
            return
        if token == "__back__":
            self.expr.backspace()
            self.expr.setFocus()
            return
        if token == "__eq__":
            self._calculate()
            return
        # ^2 幂：在光标处追加 ^2；函数/常量直接插入
        cursor = self.expr.cursorPosition()
        text = self.expr.text()
        self.expr.setText(text[:cursor] + token + text[cursor:])
        self.expr.setCursorPosition(cursor + len(token))
        self.expr.setFocus()

    def _reuse_history(self, index):
        row = index.row()
        if 0 <= row < len(self._history):
            self.expr.setText(self._history[row].split(" = ")[0])

    # ---------------------------------------------------------------- 计算
    @staticmethod
    def _normalize(expr: str) -> str:
        """把界面写法转成 Python 表达式。"""
        s = expr.strip()
        s = s.replace("×", "*").replace("÷", "/").replace("−", "-")
        s = s.replace("π", "pi").replace("x²", "^2")
        # 隐式乘：)pi / )数字 前补乘号（如 2(3+4) → 2*(3+4)）
        s = re.sub(r"(\d|\))\s*(pi|sqrt|sin|cos|tan|ln|log|\()", r"\1*\2", s)
        s = s.replace("^", "**")
        return s

    def evaluate(self, expr: str):
        """安全求值；返回 (结果, 错误信息)。供外部复用做验算。"""
        s = self._normalize(expr)
        if not s:
            return None, "表达式为空"
        env = {
            "pi": math.pi, "e": math.e,
            "sqrt": math.sqrt, "sin": math.sin, "cos": math.cos,
            "tan": math.tan, "asin": math.asin, "acos": math.acos,
            "atan": math.atan, "log": math.log10, "ln": math.log,
            "log10": math.log10, "exp": math.exp, "abs": abs,
            "degrees": math.degrees, "radians": math.radians,
            "__builtins__": {},
        }
        try:
            # 仅允许数字、运算符、函数名与括号，拦截其它字符
            if not re.fullmatch(r"[0-9+\-*/(). \tA-Za-z]+", s):
                return None, "表达式含非法字符"
            val = eval(s, env, {})  # noqa: S307 - 受限命名空间 + 字符白名单
            return float(val), None
        except ZeroDivisionError:
            return None, "除数为零"
        except Exception as exc:
            return None, f"{type(exc).__name__}: {exc}"

    def _preview(self):
        val, err = self.evaluate(self.expr.text())
        if err:
            self.preview.setText("结果：—")
            self.preview.setStyleSheet("color:#6b7280;")
        else:
            from .widgets import plain_str
            self.preview.setText(f"结果：{plain_str(val)}")
            self.preview.setStyleSheet("color:#1d4ed8;")

    def _calculate(self):
        expr = self.expr.text().strip()
        val, err = self.evaluate(expr)
        if err:
            self.preview.setText(f"错误：{err}")
            self.preview.setStyleSheet("color:#b91c1c;")
            return
        from .widgets import plain_str
        record = f"{expr} = {plain_str(val)}"
        self.preview.setText(record)
        self.preview.setStyleSheet("color:#15803d;")
        self._history.insert(0, record)
        self._history = self._history[:50]
        self.history_model.setStringList(self._history)
