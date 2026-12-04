# -*- coding: utf-8 -*-
"""校核依据展开与轴承-速度/寿命联动展示验证。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from app.core.engine import Engine  # noqa: E402
from app.ui.project_page import ProjectPage  # noqa: E402
from tests.test_formulas import make_project  # noqa: E402

app = QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def _close_pages():
    yield
    for w in list(QApplication.instance().topLevelWidgets()):
        if isinstance(w, ProjectPage):
            w.close()
            w.deleteLater()
    app.processEvents()


def test_check_source_metadata():
    """所有带校核的步骤都应有来源说明（或由步骤说明兜底）。"""
    p = make_project()
    eng = Engine(p)
    ids = []
    for sec in eng.flow.sections:
        for st in sec.steps:
            if st.check is not None:
                ids.append(st.id)
                assert st.check_source or st.desc, st.id
    assert len(ids) >= 10


def test_hours_from_cycles():
    p = make_project(S=100.0, v=100.0)
    eng = Engine(p)
    # 360000 次 × 2×100mm / (100mm/s × 3600) = 200 小时
    assert abs(eng.hours_from_cycles(360000) - 200.0) < 1e-9
    p2 = make_project(v=0.0)
    assert Engine(p2).hours_from_cycles(360000) is None


def test_bearing_change_syncs_load_life():
    """轴承换型后额定动载荷、寿命、循环次数、标准寿命同步更新。"""
    e1 = Engine(make_project())
    e2 = Engine(make_project(brg_model="6210"))
    assert e2.results["brg_C"].value > e1.results["brg_C"].value
    assert e2.results["brg_life"].value > e1.results["brg_life"].value
    assert e2.results["brg_cycles"].value > e1.results["brg_cycles"].value
    assert e2.computed["life_actual"] > e1.computed["life_actual"]
    # 标准寿命取丝杠/固定端/游动端循环次数最小值，随轴承换型同步重算
    mins = [e2.results[k].value for k in ("cycles_screw", "brg_cycles", "brgF_cycles")
            if e2.results[k].value is not None]
    assert abs(e2.computed["life_actual"] - min(mins)) < 1


def test_check_detail_expand_and_inheritance():
    page = ProjectPage(make_project())
    page.show()
    app.processEvents()
    cards = [c for cp in page.calc_pages for c in cp.cards
             if c.status_chip.text() in ("满足", "不满足")]
    assert len(cards) >= 10
    card = cards[0]
    assert card.check_detail.isHidden()
    card.check_toggle.click()
    app.processEvents()
    assert not card.check_detail.isHidden()
    txt = card.check_detail_label.text()
    for key in ("判定来源", "判定结论与阈值依据", "计算依据", "形成过程", "输入来源与数值"):
        assert key in txt, key
    assert len([w for w in app.topLevelWidgets() if w.isVisible()]) == 1


def test_bearing_detail_shows_linked_source():
    """轴承寿命卡片详情应显示联动数据源与速度估算小时数。"""
    page = ProjectPage(make_project())
    page.show()
    app.processEvents()
    card = [c for cp in page.calc_pages for c in cp.cards
            if c.step.id == "brg_cycles"][0]
    card.check_toggle.click()
    app.processEvents()
    txt = card.check_detail_label.text()
    assert "轴承联动数据源" in txt
    assert "速度类联动（估算）" in txt
    assert "固定端型号" in txt


def test_detail_refreshes_on_bearing_change():
    page = ProjectPage(make_project())
    page.show()
    app.processEvents()
    card = [c for cp in page.calc_pages for c in cp.cards
            if c.step.id == "brg_cycles"][0]
    card.check_toggle.click()
    app.processEvents()
    before = card.check_detail_label.text()
    rows = page.selection_page.rows
    rows["brg_model"].editor.setCurrentIndex(rows["brg_model"].editor.findData("6210"))
    app.processEvents(); app.processEvents()
    # 页面可能重建，重新取卡片
    card = [c for cp in page.calc_pages for c in cp.cards
            if c.step.id == "brg_cycles"][0]
    card.check_toggle.setChecked(True)
    app.processEvents()
    after = card.check_detail_label.text()
    assert before != after, "轴承型号变化后联动详情应刷新"
    assert "6210" in after
