# -*- coding: utf-8 -*-
"""主页：多项目列表与新建项目；主窗口页面调度。"""
from __future__ import annotations

import os

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QWidget, QMainWindow, QStackedWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QScrollArea, QFrame, QDialog, QLineEdit, QComboBox,
    QFormLayout, QMessageBox, QDialogButtonBox, QFileDialog,
)

from ..core.project import Project, list_projects, import_project
from ..core.formulas import SCREW_TYPES, type_name
from ..core import bearings, settings
from .widgets import chip, muted, hide_popups, github_footer
from .project_page import ProjectPage


def _icon_path() -> str:
    base = os.path.dirname(os.path.dirname(bearings.data_dir()))
    return os.path.join(base, "assets", "icon.png")


class NewProjectDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("新建电缸项目")
        self.setMinimumWidth(440)
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("例如：立式电缸 1000N 项目")
        self.code_edit = QLineEdit()
        self.code_edit.setPlaceholderText("例如：DG-1000-100（用于导出文档标题）")
        self.type_combo = QComboBox()
        for k, v in SCREW_TYPES.items():
            self.type_combo.addItem(v["name"], k)
        # 创建阶段只展示类型简介，不展示任何计算公式（公式在建成后按类型展示）
        self.type_desc = QLabel()
        self.type_desc.setProperty("muted", True)
        self.type_desc.setWordWrap(True)
        self.type_combo.currentIndexChanged.connect(self._update_desc)
        form.addRow("项目名称", self.name_edit)
        form.addRow("产品型号", self.code_edit)
        form.addRow("丝杆电缸类型", self.type_combo)
        lay.addLayout(form)
        lay.addWidget(self.type_desc)
        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.button(QDialogButtonBox.Ok).setText("创建")
        btns.button(QDialogButtonBox.Cancel).setText("取消")
        btns.accepted.connect(self._validate)
        btns.rejected.connect(self.reject)
        lay.addWidget(btns)
        self._update_desc()

    def _update_desc(self):
        k = self.type_combo.currentData()
        self.type_desc.setText(SCREW_TYPES.get(k, {}).get("desc", ""))

    def _validate(self):
        if not self.name_edit.text().strip():
            QMessageBox.warning(self, "提示", "请填写项目名称。")
            return
        self.accept()

    def values(self):
        return (self.name_edit.text().strip(),
                self.code_edit.text().strip() or self.name_edit.text().strip(),
                self.type_combo.currentData())


class ProjectCard(QFrame):
    open_requested = Signal(object)
    duplicate_requested = Signal(object)
    delete_requested = Signal(object)
    export_requested = Signal(object)

    def __init__(self, project, parent=None):
        super().__init__(parent)
        self.project = project
        self.setProperty("card", True)
        self.setCursor(Qt.PointingHandCursor)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        left = QVBoxLayout()
        name = QLabel(project.name)
        name.setProperty("h2", True)
        left.addWidget(name)
        meta = QLabel(f"{project.code}    ·    修改于 {project.meta.get('modified', '')}")
        meta.setProperty("muted", True)
        left.addWidget(meta)
        lay.addLayout(left, 1)
        lay.addWidget(chip(type_name(project.screw_type), "info"))
        open_btn = QPushButton("打开")
        open_btn.setProperty("primary", True)
        open_btn.clicked.connect(lambda: self.open_requested.emit(self.project))
        lay.addWidget(open_btn)
        dup_btn = QPushButton("复制")
        dup_btn.clicked.connect(lambda: self.duplicate_requested.emit(self.project))
        lay.addWidget(dup_btn)
        exp_btn = QPushButton("导出")
        exp_btn.setToolTip("导出 docx 项目模板（含公式与计算过程），修改参数表后可再导入")
        exp_btn.clicked.connect(lambda: self.export_requested.emit(self.project))
        lay.addWidget(exp_btn)
        del_btn = QPushButton("删除")
        del_btn.setProperty("danger", True)
        del_btn.clicked.connect(lambda: self.delete_requested.emit(self.project))
        lay.addWidget(del_btn)

    def mouseDoubleClickEvent(self, ev):
        self.open_requested.emit(self.project)


class HomePage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(14)

        head = QHBoxLayout()
        head.setSpacing(14)
        icon = QLabel()
        pm = QPixmap(_icon_path())
        if not pm.isNull():
            icon.setPixmap(pm.scaled(52, 52, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        head.addWidget(icon, 0, Qt.AlignTop)
        title_box = QVBoxLayout()
        title = QLabel("电缸设计计算")
        title.setProperty("h1", True)
        title_box.addWidget(title)
        title_box.addWidget(muted("行星滚柱丝杠 / 滚珠丝杠 / 梯形丝杠电缸 · 设计选型与校核计算 · docx 说明书导出"))
        head.addLayout(title_box, 1)
        dec_lb = QLabel("保留小数位")
        dec_lb.setProperty("muted", True)
        head.addWidget(dec_lb, 0, Qt.AlignTop)
        self.dec_combo = QComboBox()
        for d in range(7):
            self.dec_combo.addItem(f"{d} 位", d)
        self.dec_combo.setCurrentIndex(settings.decimals())
        self.dec_combo.setToolTip("全局设置：所有数值显示保留的小数位数")
        self.dec_combo.currentIndexChanged.connect(self._on_decimals)
        head.addWidget(self.dec_combo, 0, Qt.AlignTop)
        imp_btn = QPushButton("导入项目")
        imp_btn.setToolTip("按 docx 说明书模板或旧版 JSON 导入，自动创建新项目并带入全部数值")
        imp_btn.clicked.connect(self.import_project)
        head.addWidget(imp_btn, 0, Qt.AlignTop)
        new_btn = QPushButton("＋ 新建项目")
        new_btn.setProperty("primary", True)
        new_btn.clicked.connect(self.new_project)
        head.addWidget(new_btn, 0, Qt.AlignTop)
        lay.addLayout(head)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.list_widget = QWidget()
        self.list_lay = QVBoxLayout(self.list_widget)
        self.list_lay.setSpacing(10)
        self.list_lay.setContentsMargins(0, 0, 6, 0)
        self.scroll.setWidget(self.list_widget)
        lay.addWidget(self.scroll, 1)
        lay.addWidget(github_footer())

        self.open_project = None  # 由主窗口注入回调
        self.refresh()

    def refresh(self):
        while self.list_lay.count():
            item = self.list_lay.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        projects = list_projects()
        if not projects:
            empty = muted("还没有项目。点击右上角“新建项目”，选择丝杆电缸类型开始设计计算。")
            empty.setAlignment(Qt.AlignCenter)
            self.list_lay.addWidget(empty)
        for p in projects:
            card = ProjectCard(p)
            card.open_requested.connect(self._open)
            card.duplicate_requested.connect(self._duplicate)
            card.delete_requested.connect(self._delete)
            card.export_requested.connect(self._export)
            self.list_lay.addWidget(card)
        self.list_lay.addStretch(1)

    def _on_decimals(self, idx):
        settings.set_decimals(self.dec_combo.itemData(idx))
        self.refresh()

    def _export(self, project):
        default_name = f"{project.code or project.name}设计计算说明书.docx"
        desktop = os.path.join(os.path.expanduser("~"), "Desktop")
        path, selected = QFileDialog.getSaveFileName(
            self, "导出项目模板", os.path.join(desktop, default_name),
            "Word 项目模板 (*.docx);;旧版 JSON 模板 (*.json)")
        if not path:
            return
        try:
            if path.lower().endswith(".docx") or selected.startswith("Word"):
                from ..core.engine import Engine
                from ..export.docx_export import export_document
                export_document(project, Engine(project), path)
                msg = "docx 项目模板（含公式与计算过程）已导出"
            else:
                import json
                if not path.lower().endswith(".json"):
                    path += ".json"
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(project.to_dict(), f, ensure_ascii=False, indent=2)
                msg = "项目模板已导出"
        except PermissionError:
            QMessageBox.warning(self, "导出失败", "文件被占用，请先关闭已打开的同名 Word 文档后重试。")
            return
        except Exception as exc:
            QMessageBox.warning(self, "导出失败", str(exc))
            return
        QMessageBox.information(self, "导出成功",
                                f"{msg}：\n{path}\n修改参数表后可用“导入项目”恢复。")

    def import_project(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "导入项目模板", os.path.expanduser("~"), "项目模板 (*.docx *.json)")
        if not path:
            return
        try:
            proj = import_project(path)
        except Exception as exc:
            QMessageBox.warning(self, "导入失败", str(exc))
            return
        self.refresh()
        QMessageBox.information(self, "导入成功",
                                f"已创建项目“{proj.name}”（{type_name(proj.screw_type)}），数值已带入。")
        self._open(proj)

    def _open(self, project):
        if self.open_project:
            self.open_project(project)

    def _duplicate(self, project):
        project.duplicate()
        self.refresh()

    def _delete(self, project):
        ret = QMessageBox.question(
            self, "删除项目", f"确定删除项目“{project.name}”？\n项目文件将被移除，此操作不可恢复。",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if ret == QMessageBox.Yes:
            project.delete_file()
            self.refresh()

    def new_project(self):
        hide_popups(self)
        dlg = NewProjectDialog(self)
        if dlg.exec() == QDialog.Accepted:
            name, code, st = dlg.values()
            proj = Project.create(name, code, st)
            self.refresh()
            hide_popups(self)
            self._open(proj)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("电缸设计计算")
        self.resize(1240, 840)
        self.setMinimumSize(1080, 720)
        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)
        self.home = HomePage()
        self.home.open_project = self.open_project
        self.stack.addWidget(self.home)
        self.project_page = None

    def open_project(self, project):
        hide_popups(self)
        if self.project_page:
            self.stack.removeWidget(self.project_page)
            self.project_page.deleteLater()
        self.project_page = ProjectPage(project)
        self.project_page.back_requested.connect(self.go_home)
        self.stack.addWidget(self.project_page)
        self.stack.setCurrentWidget(self.project_page)

    def go_home(self):
        hide_popups(self)
        self.stack.setCurrentWidget(self.home)
        self.home.refresh()
        if self.project_page:
            self.stack.removeWidget(self.project_page)
            self.project_page.deleteLater()
            self.project_page = None