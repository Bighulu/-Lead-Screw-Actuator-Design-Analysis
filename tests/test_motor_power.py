# -*- coding: utf-8 -*-
"""电机额定电流 → 额定功率（单相/三相/视在）与来源切换验证。"""
import math
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.engine import Engine
from app.core.formulas import SCREW_TYPES
from app.core.project import import_project_docx
from app.export.docx_export import export_document
from tests.test_formulas import make_project


def power(**overrides):
    p = make_project(**overrides)
    return Engine(p).computed.get("Pmotor_calc")


def test_three_power_formulas():
    assert abs(power(P_mode="calc", P_formula="single", U="AC220V",
                     I_rated=2.0, PF=0.85) - 220 * 2 * 0.85) < 1e-6
    assert abs(power(P_mode="calc", P_formula="three", U="AC380V",
                     I_rated=2.0, PF=0.85) - math.sqrt(3) * 380 * 2 * 0.85) < 1e-6
    # 视在功率忽略功率因数
    assert abs(power(P_mode="calc", P_formula="apparent", U="AC220V",
                     I_rated=2.0, PF=0.1) - 440.0) < 1e-6


def test_manual_mode_keeps_old_values():
    p = make_project()
    eng = Engine(p)
    assert p.params["P_mode"] == "manual"
    assert p.params["Pmotor"] == 400.0
    assert eng.computed.get("Pmotor_calc") is None


def test_all_screw_types_have_power_computed():
    for st in SCREW_TYPES:
        p = make_project(st, P_mode="calc", I_rated=2.0)
        eng = Engine(p)
        assert eng.computed.get("Pmotor_calc") is not None, st


def test_visibility_rules():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from app.ui.project_page import ProjectPage
    app = QApplication.instance() or QApplication([])
    p = make_project()
    page = ProjectPage(p)
    page.show()
    app.processEvents()
    rows = page.selection_page.rows
    assert not rows["P_mode"].isHidden()
    # 默认手动模式：显示 Pmotor，隐藏计算相关字段
    assert not rows["Pmotor"].isHidden()
    assert rows["I_rated"].isHidden()
    # 切到计算模式
    rows["P_mode"].editor.setCurrentIndex(rows["P_mode"].editor.findData("calc"))
    app.processEvents(); app.processEvents()
    assert rows["Pmotor"].isHidden()
    assert not rows["I_rated"].isHidden()
    assert not rows["P_formula"].isHidden()
    assert not rows["Pmotor_calc"].isHidden()
    assert not rows["PF"].isHidden()
    # 视在功率模式隐藏功率因数
    rows["P_formula"].editor.setCurrentIndex(
        rows["P_formula"].editor.findData("apparent"))
    app.processEvents(); app.processEvents()
    assert rows["PF"].isHidden()
    assert not rows["Pmotor_calc"].isHidden()


def test_docx_roundtrip_in_calc_mode():
    p = make_project(P_mode="calc", P_formula="three", U="AC380V",
                     I_rated=4.0, PF=0.88)
    eng = Engine(p)
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "t.docx")
        export_document(p, eng, path)
        import app.core.project as pm
        old = pm.projects_dir
        pm.projects_dir = lambda: td
        try:
            q = import_project_docx(path)
        finally:
            pm.projects_dir = old
        for key in ("P_mode", "P_formula", "U", "I_rated", "PF"):
            assert q.params[key] == p.params[key], key
        qeng = Engine(q)
        assert abs(qeng.computed["Pmotor_calc"] - eng.computed["Pmotor_calc"]) < 1e-6
