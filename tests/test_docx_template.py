# -*- coding: utf-8 -*-
"""docx 项目模板双向往返 + 寿命循环单位切换回归测试。"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.engine import Engine, UNIT_GROUPS, convert_unit
from app.core.project import import_project_docx
from app.export.docx_export import export_document
from tests.test_formulas import make_project


def test_cycle_unit_switch():
    """目标寿命的 10^N 次单位与内部“次”基准换算。"""
    units = dict(UNIT_GROUPS["cycle"]["units"])
    assert units["10⁶次"] == 1e6
    assert UNIT_GROUPS["cycle"]["base"] == "次"
    assert convert_unit(1, "cycle", "10⁶次", "次") == 1e6
    assert convert_unit(2, "cycle", "10⁵次", "次") == 2e5
    assert convert_unit(1e7, "cycle", "次", "10⁷次") == 1


def test_docx_project_template_roundtrip():
    """导出的 docx 说明书同时是可回填项目模板：参数与数据完整往返。"""
    project = make_project()
    engine = Engine(project)
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "template.docx")
        export_document(project, engine, path)

        from docx import Document
        from docx.oxml.ns import qn
        doc = Document(path)
        paragraphs = [p.text for p in doc.paragraphs]
        assert "设计选型参数" in paragraphs
        assert "设计计算" in paragraphs
        assert any(t.startswith("ACTUATOR_PROJECT_DATA:") for t in paragraphs)
        assert len(doc.element.body.findall(".//" + qn("m:oMath"))) > 0

        import app.core.project as project_module
        original = project_module.projects_dir
        project_module.projects_dir = lambda: td
        try:
            restored = import_project_docx(path)
            assert restored.params["F_design"] == 1700.0
            assert restored.params["Ps"] == 3.0
            assert restored.params["N_target"] == 3e6
            assert restored.params["brg_model"] == "6005"

            # 用户直接改 docx 参数表后重新导入，表内数值应覆盖
            for row in doc.tables[0].rows:
                if row.cells[1].text.strip().startswith("额定推力"):
                    row.cells[2].text = "2500N"
                    break
            doc.save(path)
            updated = import_project_docx(path)
            assert updated.params["F_design"] == 2500.0
        finally:
            project_module.projects_dir = original
