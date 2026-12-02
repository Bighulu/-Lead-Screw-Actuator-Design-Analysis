# -*- coding: utf-8 -*-
"""界面样式：简约浅色风格。"""

QSS = """
* { font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI", sans-serif; }
QWidget { font-size: 10pt; color: #1f2937; }
QMainWindow, QDialog { background: #f5f7fa; }
QScrollArea { background: transparent; border: none; }
QScrollArea > QWidget > QWidget { background: transparent; }
QToolTip { background: #1f2937; color: #f9fafb; border: none; padding: 6px 8px; font-size: 9pt; }

QPushButton {
    background: #ffffff; border: 1px solid #d1d5db; border-radius: 7px;
    padding: 6px 14px; color: #374151;
}
QPushButton:hover { background: #f3f4f6; border-color: #9ca3af; }
QPushButton:pressed { background: #e5e7eb; }
QPushButton[primary="true"] {
    background: #2563eb; border: none; color: white; font-weight: bold; padding: 7px 18px;
}
QPushButton[primary="true"]:hover { background: #1d4ed8; }
QPushButton[primary="true"]:pressed { background: #1e40af; }
QPushButton[danger="true"] { color: #dc2626; }
QPushButton[danger="true"]:hover { background: #fef2f2; border-color: #fca5a5; }
QPushButton[flat="true"] { border: none; background: transparent; color: #2563eb; padding: 4px 8px; }
QPushButton[flat="true"]:hover { background: #eff6ff; border-radius: 6px; }

QFrame[card="true"] {
    background: #ffffff; border: 1px solid #e5e7eb; border-radius: 10px;
}
QFrame[card="true"]:hover { border-color: #c7d2fe; }

QGroupBox {
    background: #ffffff; border: 1px solid #e5e7eb; border-radius: 10px;
    margin-top: 14px; padding: 10px 6px 6px 6px; font-weight: bold;
}
QGroupBox::title { subcontrol-origin: margin; left: 14px; padding: 0 5px; color: #374151; }

QLineEdit, QDoubleSpinBox, QSpinBox, QComboBox {
    border: 1px solid #d1d5db; border-radius: 6px; padding: 4px 8px;
    background: #ffffff; selection-background-color: #2563eb;
}
QLineEdit:focus, QDoubleSpinBox:focus, QSpinBox:focus, QComboBox:focus { border-color: #2563eb; }
/* 隐藏上下箭头小方块：用子控件宽度归零实现（NoButtons 在 QSS 下会导致文字区塌陷） */
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button,
QSpinBox::up-button, QSpinBox::down-button {
    width: 0; height: 0; border: none; background: transparent;
}
QDoubleSpinBox:disabled, QSpinBox:disabled, QLineEdit:disabled {
    background: #f3f4f6; color: #6b7280; border-color: #e5e7eb;
}
QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView {
    background: white; border: 1px solid #d1d5db; selection-background-color: #dbeafe;
    selection-color: #1f2937;
}

QListWidget[nav="true"] { background: transparent; border: none; outline: none; }
QListWidget[nav="true"]::item {
    padding: 10px 12px; border-radius: 8px; margin: 2px 6px; color: #374151;
}
QListWidget[nav="true"]::item:hover { background: #eef2ff; }
QListWidget[nav="true"]::item:selected { background: #dbeafe; color: #1d4ed8; font-weight: bold; }

/* 参数符号：与公式同一字体（Cambria Math 斜体）。用 property selector
   覆盖全局 * 的字体设置，确保希腊字母像公式一样渲染；字号略小于公式。 */
QLabel[symbol="true"] {
    font-family: "Cambria Math", "Times New Roman", serif;
    font-style: italic; font-size: 11.5pt; color: #1d4ed8;
}
QLabel[muted="true"] { color: #6b7280; font-size: 9pt; }
QLabel[h1="true"] { font-size: 18pt; font-weight: bold; color: #111827; }
QLabel[h2="true"] { font-size: 12pt; font-weight: bold; color: #111827; }
QLabel[result="true"] { font-size: 12pt; font-weight: bold; color: #1d4ed8; }
QLabel[formula="true"] {
    font-family: "Cambria Math", "Times New Roman", "Microsoft YaHei UI", serif;
    font-size: 12.5pt; background: #f8fafc; border: 1px solid #eef2f7;
    border-radius: 8px; padding: 9px 13px; color: #111827;
}
QLabel[process="true"] {
    font-size: 9.5pt; background: #fbfdf9; border: 1px solid #eef2e7;
    border-radius: 8px; padding: 6px 10px; color: #374151;
}
QLabel[chip="ok"] { background: #dcfce7; color: #15803d; border-radius: 9px; padding: 2px 10px; font-size: 9pt; }
QLabel[chip="bad"] { background: #fee2e2; color: #b91c1c; border-radius: 9px; padding: 2px 10px; font-size: 9pt; }
QLabel[chip="info"] { background: #dbeafe; color: #1d4ed8; border-radius: 9px; padding: 2px 10px; font-size: 9pt; }
QLabel[chip="auto"] { background: #f3e8ff; color: #7e22ce; border-radius: 9px; padding: 2px 10px; font-size: 9pt; }
QLabel[chip="warn"] { background: #fef9c3; color: #a16207; border-radius: 9px; padding: 2px 10px; font-size: 9pt; }

QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #d1d5db; border-radius: 5px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #9ca3af; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { height: 0; }
"""