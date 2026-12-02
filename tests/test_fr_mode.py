# -*- coding: utf-8 -*-
"""径向力需求开关验证：无需求时隐藏 Fr 并按 0 计算，原值可恢复。"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.engine import Engine, apply_fr_mode
from app.core.project import import_project_docx
from app.export.docx_export import export_document
from tests.test_formulas import make_project


def test_fr_mode_zero_and_restore():
    p = make_project(Fr=500.0)
    eng = Engine(p)
    assert p.params["Fr_mode"] == "yes" and p.params["Fr"] == 500.0
    p.params["Fr_mode"] = "none"
    apply_fr_mode(p.params)
    eng.rebuild()
    assert p.params["Fr"] == 0.0 and p.params["_Fr_saved"] == 500.0
    detail = eng.results["brg_P"].details.get("Fr")
    if detail is not None:
        assert detail.raw == 0.0
    p.params["Fr_mode"] = "yes"
    apply_fr_mode(p.params)
    eng.rebuild()
    assert p.params["Fr"] == 500.0 and "_Fr_saved" not in p.params


def test_calculation_follows_fr_mode():
    p = make_project(Fr=1000.0, brg_category="deep_groove")
    with_fr = Engine(p).results["brg_P"].value
    p2 = make_project(Fr=1000.0, Fr_mode="none", brg_category="deep_groove")
    without = Engine(p2).results["brg_P"].value
    # Fa/Fr=1.7 > e=0.26 → P = 0.56×1000 + 1.6×1700 = 3280
    assert abs(with_fr - 3280.0) < 1e-6
    assert abs(without - p2.params["F_design"]) < 1e-6


def test_visibility():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from app.ui.project_page import ProjectPage
    app = QApplication.instance() or QApplication([])
    page = ProjectPage(make_project(Fr=500.0))
    page.show()
    app.processEvents()
    rows = page.selection_page.rows
    assert not rows["Fr"].isHidden()
    rows["Fr_mode"].editor.setCurrentIndex(rows["Fr_mode"].editor.findData("none"))
    app.processEvents(); app.processEvents()
    assert rows["Fr"].isHidden()
    assert page.project.params["Fr"] == 0.0
    # 计算区径向输入行也应隐藏
    from app.ui.calc_page import CalcPage
    hidden = []
    for cp in page.calc_pages:
        for card in cp.findChildren(__import__("app.ui.widgets", fromlist=["StepCard"]).StepCard):
            for key, row in card.rows.items():
                if key == "Fr":
                    hidden.append(row.isHidden())
    assert hidden and all(hidden)


def test_docx_roundtrip():
    p = make_project(Fr=800.0, Fr_mode="none")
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
        assert q.params["Fr_mode"] == "none"
        assert q.params["Fr"] == 0.0 and q.params["_Fr_saved"] == 800.0
