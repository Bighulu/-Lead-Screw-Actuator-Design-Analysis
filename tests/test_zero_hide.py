# -*- coding: utf-8 -*-
"""零值参数控制计算步骤显隐验证（输入框始终保留，当前仅 Fa_free）。"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.engine import Engine
from app.core.formulas import build_flow
from app.core.project import import_project_docx
from app.export.docx_export import export_document
from tests.test_formulas import make_project

HIDDEN_STEPS = ("brgF_P", "brgF_life", "brgF_cycles", "brgF_static")


def test_step_visibility_config():
    flow = build_flow("inverted_prs", {})
    steps = {st.id: st for sec in flow.sections for st in sec.steps}
    for step_id in HIDDEN_STEPS:
        assert steps[step_id].hide_when_zero == "Fa_free", step_id
    assert steps["brgF_C"].hide_when_zero == ""
    assert steps["brg_P"].hide_when_zero == ""
    # 输入框本身没有隐藏规则
    pdef = {pd.key: pd for _, group in flow.param_groups for pd in group}["Fa_free"]
    assert pdef.hide_when_zero == ""
    assert pdef.is_visible({"Fa_free": 0.0})


def test_calculation_unchanged():
    p = make_project(Fa_free=0.0)
    eng = Engine(p)
    assert eng.results["brgF_P"].value is not None
    p2 = make_project(Fa_free=800.0)
    assert Engine(p2).results["brgF_P"].value is not None


def test_ui_visibility():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from app.ui.project_page import ProjectPage
    from app.ui.widgets import StepCard
    app = QApplication.instance() or QApplication([])
    page = ProjectPage(make_project(Fa_free=0.0))
    page.show()
    app.processEvents()
    cards = {card.step.id: card for cp in page.calc_pages
             for card in cp.findChildren(StepCard)}
    # 输入框保留
    assert not page.selection_page.rows["Fa_free"].isHidden()
    free_inputs = [cards[step_id].rows["Fa"] for step_id in HIDDEN_STEPS
                   if "Fa" in cards[step_id].rows]
    assert free_inputs and all(not row.isHidden() for row in free_inputs)
    # 相关计算步骤隐藏
    for step_id in HIDDEN_STEPS:
        assert cards[step_id].isHidden(), step_id
    assert not cards["brgF_C"].isHidden()
    assert not cards["brg_P"].isHidden()
    # 填入非零后计算步骤显示
    page.selection_page.rows["Fa_free"].editor.setValue(600.0)
    app.processEvents(); app.processEvents()
    for step_id in HIDDEN_STEPS:
        assert not cards[step_id].isHidden(), step_id


def test_docx_roundtrip():
    p = make_project(Fa_free=750.0)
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
        assert q.params["Fa_free"] == 750.0
