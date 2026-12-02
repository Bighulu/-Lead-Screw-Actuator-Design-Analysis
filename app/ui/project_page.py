# -*- coding: utf-8 -*-
"""项目工作区：左侧章节导航 + 选型参数页 + 各计算区页 + docx 导出。"""
from __future__ import annotations

import os
import time

from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout, QLabel, QPushButton, QListWidget,
    QStackedWidget, QComboBox, QFileDialog, QMessageBox, QListWidgetItem,
    QScrollArea,
)

from ..core.engine import Engine
from ..core.formulas import SCREW_TYPES, type_name
from ..core.formula import fmt_val
from .selection_page import SelectionPage
from .calc_page import CalcPage
from .widgets import chip, muted, hide_popups, github_footer


class ProjectPage(QWidget):
    back_requested = Signal()

    def __init__(self, project, parent=None):
        super().__init__(parent)
        self.project = project
        self.engine = Engine(project)
        self._sig = None
        self._rebuild_pending = False

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(500)
        self._save_timer.timeout.connect(self._do_save)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---- 顶栏
        bar = QWidget()
        bar.setStyleSheet("background:#ffffff; border-bottom:1px solid #e5e7eb;")
        blay = QHBoxLayout(bar)
        blay.setContentsMargins(14, 10, 14, 10)
        blay.setSpacing(8)
        back = QPushButton("← 项目列表")
        back.setProperty("flat", True)
        back.clicked.connect(self.back_requested)
        blay.addWidget(back)
        self.title_label = QLabel(project.name)
        self.title_label.setProperty("h2", True)
        blay.addWidget(self.title_label)
        type_chip = chip(type_name(project.screw_type), "info")
        type_chip.setToolTip("丝杆类型（创建后不可更改）")
        blay.addWidget(type_chip)
        dec_lb = QLabel("保留小数位")
        dec_lb.setProperty("muted", True)
        blay.addWidget(dec_lb)
        self.dec_combo = QComboBox()
        for d in range(7):
            self.dec_combo.addItem(f"{d} 位", d)
        from ..core import settings
        self.dec_combo.setCurrentIndex(settings.decimals())
        self.dec_combo.setToolTip("全局设置：所有数值显示保留的小数位数")
        self.dec_combo.currentIndexChanged.connect(self._on_decimals)
        blay.addWidget(self.dec_combo)
        blay.addStretch(1)
        imp_btn = QPushButton("导入项目")
        imp_btn.setToolTip("按项目模板 JSON 导入，自动创建新项目并带入全部数值")
        imp_btn.clicked.connect(self.import_project)
        blay.addWidget(imp_btn)
        expj_btn = QPushButton("导出项目")
        expj_btn.setToolTip("导出当前项目模板 JSON（含全部参数与手动覆盖），可再导入恢复")
        expj_btn.clicked.connect(self.export_json)
        blay.addWidget(expj_btn)
        root.addWidget(bar)

        # ---- 主体
        body = QHBoxLayout()
        body.setContentsMargins(8, 8, 8, 8)
        body.setSpacing(8)
        self.nav = QListWidget()
        self.nav.setProperty("nav", True)
        self.nav.setFixedWidth(210)
        self.nav.currentRowChanged.connect(self._on_nav)
        body.addWidget(self.nav)
        self.stack = QStackedWidget()
        body.addWidget(self.stack, 1)
        root.addLayout(body, 1)
        root.addWidget(github_footer())

        self.selection_page = None
        self.calc_pages = []
        self.rebuild_pages()
        self.refresh()

    # ------------------------------------------------------------ 页面构建
    def rebuild_pages(self):
        # 显隐/重建前先收起所有下拉弹窗与帮助弹窗，避免残留浮动窗口
        hide_popups(self)
        # 重建前逐一收起旧页面 combo 的 popup（它们是顶层窗口，deleteLater 后无法再找到）
        for combo in self.findChildren(QComboBox):
            combo.hidePopup()
        # 记录当前滚动位置，重建后恢复，避免页面弹回顶部
        scroll_positions = [p.verticalScrollBar().value() for p in self.stack.findChildren(QScrollArea)]
        row = max(self.nav.currentRow(), 0)
        self.nav.blockSignals(True)
        self.nav.clear()
        while self.stack.count():
            w = self.stack.widget(0)
            self.stack.removeWidget(w)
            w.deleteLater()
        self.calc_pages = []

        self.selection_page = SelectionPage(self.engine.flow, self.project, self.engine)
        self.selection_page.param_changed.connect(self.on_param_changed)
        self.nav.addItem("设计选型参数")
        self.stack.addWidget(self.selection_page)
        for sec in self.engine.flow.sections:
            page = CalcPage(sec, self.engine)
            page.input_changed.connect(self.on_input_changed)
            self.nav.addItem(sec.title)
            self.stack.addWidget(page)
            self.calc_pages.append(page)
        self.nav.setCurrentRow(min(row, self.nav.count() - 1))
        self.nav.blockSignals(False)
        self.stack.setCurrentIndex(self.nav.currentRow())
        # 重建页面后必须刷新，否则按获取方式/条件显隐的规则不会生效
        self.refresh()
        areas = self.stack.findChildren(QScrollArea)
        for area, pos in zip(areas, scroll_positions):
            area.verticalScrollBar().setValue(pos)
        self._sig = self.engine.structure_signature()
        self._rebuild_pending = False

    def _on_nav(self, row):
        if 0 <= row < self.stack.count():
            hide_popups(self)
            self.stack.setCurrentIndex(row)

    # ------------------------------------------------------------ 变更处理
    def _after_change(self):
        from ..core.engine import apply_fr_mode
        hide_popups(self)  # 参数变更即刻收起下拉/帮助弹窗
        apply_fr_mode(self.project.params)  # 径向力需求开关与 Fr 取值保持一致
        self.engine.normalize_shared_overrides()  # 共享字段统一数据源
        self.engine.rebuild()
        self.refresh()
        if self.engine.structure_signature() != self._sig and not self._rebuild_pending:
            self._rebuild_pending = True
            QTimer.singleShot(0, self.rebuild_pages)
        self._save_timer.start()

    def on_param_changed(self, key, value):
        self.project.params[key] = value
        self._after_change()

    def on_input_changed(self, step_id, key, mode, value):
        from ..core.engine import shared_param_key
        okey = f"{step_id}.{key}"
        # 找到该输入项的引用，判断是否为共享选型参数
        ref = None
        for sec in self.engine.flow.sections:
            for st in sec.steps:
                if st.id == step_id:
                    for inp in st.inputs:
                        if inp.key == key:
                            ref = inp.ref
                            break
                    break
            if ref:
                break
        shared = shared_param_key(ref) if ref else None
        if shared:
            if mode in ("ref", "reset"):
                # 恢复联动：清掉该共享参数的手动标记（值仍来自 params）
                self.project.overrides.pop(okey, None)
            else:
                # 共享字段：统一回写单一数据源（project.params），
                # 所有引用该参数的步骤与选型栏自动同步，不产生局部 override。
                self.project.params[shared] = float(value)
                self.project.overrides.pop(okey, None)
        else:
            if mode in ("ref", "reset"):
                self.project.overrides.pop(okey, None)
            else:
                self.project.overrides[okey] = {"mode": "manual", "value": value}
        self._after_change()

    def _on_decimals(self, idx):
        from ..core import settings
        settings.set_decimals(self.dec_combo.itemData(idx))
        self.refresh()

    # ------------------------------------------------------------ 刷新
    def refresh(self):
        self.title_label.setText(self.project.name)
        if self.selection_page:
            self.selection_page.refresh(self.engine)
        for page in self.calc_pages:
            page.refresh(self.engine)
        # 导航校核标记
        for i, sec in enumerate(self.engine.flow.sections, start=1):
            bad = any(self.engine.results[s.id].check_status is False
                      for s in sec.steps if s.id in self.engine.results)
            item = self.nav.item(i)
            if item:
                item.setText(sec.title + ("  ●" if bad else ""))

    # ------------------------------------------------------------ 保存/导出
    def export_json(self):
        """导出项目模板：默认 docx 计算说明书（可回填导入），兼容旧版 JSON。"""
        desktop = os.path.join(os.path.expanduser("~"), "Desktop")
        default_name = f"{self.project.code or self.project.name}设计计算说明书.docx"
        path, selected = QFileDialog.getSaveFileName(
            self, "导出项目模板", os.path.join(desktop, default_name),
            "Word 项目模板 (*.docx);;旧版 JSON 模板 (*.json)")
        if not path:
            return
        try:
            if path.lower().endswith(".docx") or selected.startswith("Word"):
                from ..export.docx_export import export_document
                self.engine.rebuild()
                export_document(self.project, self.engine, path)
                msg = "项目模板（含公式与计算过程的 docx 说明书）已导出"
            else:
                import json
                if not path.lower().endswith(".json"):
                    path += ".json"
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(self.project.to_dict(), f, ensure_ascii=False, indent=2)
                msg = "项目模板已导出"
        except PermissionError:
            QMessageBox.warning(self, "导出失败", "文件被占用，请先关闭已打开的同名 Word 文档后重试。")
            return
        except Exception as exc:
            QMessageBox.warning(self, "导出失败", str(exc))
            return
        QMessageBox.information(
            self, "导出成功",
            f"{msg}：\n{path}\n修改“设计选型参数”表中的数值后，"
            "可用“导入项目”重新创建项目。")

    def import_project(self):
        from ..core.project import import_project as _import
        path, _ = QFileDialog.getOpenFileName(
            self, "导入项目模板", os.path.expanduser("~"), "项目模板 (*.docx *.json)")
        if not path:
            return
        try:
            proj = _import(path)
        except Exception as exc:
            QMessageBox.warning(self, "导入失败", str(exc))
            return
        self.window().open_project(proj)

    def _do_save(self):
        try:
            self.project.save()
            self.setWindowTitle("已保存 " + time.strftime("%H:%M:%S"))
        except Exception as exc:
            self.setWindowTitle(f"保存失败：{exc}")

    def export_docx(self):
        from ..export.docx_export import export_document
        default_name = f"{self.project.code or self.project.name}设计计算说明书.docx"
        desktop = os.path.join(os.path.expanduser("~"), "Desktop")
        path, _ = QFileDialog.getSaveFileName(
            self, "导出计算说明书", os.path.join(desktop, default_name),
            "Word 文档 (*.docx)")
        if not path:
            return
        try:
            self.engine.rebuild()
            export_document(self.project, self.engine, path)
        except PermissionError:
            QMessageBox.warning(self, "导出失败", "文件被占用，请先关闭已打开的同名 Word 文档后重试。")
            return
        except Exception as exc:
            QMessageBox.warning(self, "导出失败", str(exc))
            return
        QMessageBox.information(self, "导出成功", f"计算说明书已导出：\n{path}")