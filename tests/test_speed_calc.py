# -*- coding: utf-8 -*-
"""运行速度来源切换与 v=Ps×n/60 计算验证。"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.engine import Engine
from app.core.formulas import SCREW_TYPES
from app.core.project import import_project_docx
from app.export.docx_export import export_document
from tests.test_formulas import make_project


def calc(**overrides):
    return Engine(make_project(**overrides)).computed.get("v_calc")


def test_speed_formula():
    assert abs(calc(v_mode="calc", Ps=3.0, n_rated=3000.0) - 150.0) < 1e-9
    assert abs(calc(v_mode="calc", Ps=5.0, n_rated=1200.0) - 100.0) < 1e-9
    # 改导程或转速后结果同步变化
    assert abs(calc(v_mode="calc", Ps=4.0, n_rated=3000.0) - 200.0) < 1e-9


def test_manual_mode_keeps_old_value():
    p = make_project()
    eng = Engine(p)
    assert p.params["v_mode"] == "manual"
    assert p.params["v"] == 150.0
    assert eng.computed.get("v_calc") is None


def test_all_screw_types():
    for st in SCREW_TYPES:
        eng = Engine(make_project(st, v_mode="calc"))
        assert eng.computed.get("v_calc") is not None, st


def test_visibility():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from app.ui.project_page import ProjectPage
    app = QApplication.instance() or QApplication([])
    page = ProjectPage(make_project())
    page.show()
    app.processEvents()
    rows = page.selection_page.rows
    assert not rows["v"].isHidden() and rows["v_calc"].isHidden()
    rows["v_mode"].editor.setCurrentIndex(rows["v_mode"].editor.findData("calc"))
    app.processEvents(); app.processEvents()
    assert rows["v"].isHidden() and not rows["v_calc"].isHidden()


def test_docx_roundtrip():
    p = make_project(v_mode="calc", Ps=4.0, n_rated=2400.0)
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
        for key in ("v_mode", "Ps", "n_rated"):
            assert q.params[key] == p.params[key], key
        assert abs(Engine(q).computed["v_calc"] - eng.computed["v_calc"]) < 1e-9
