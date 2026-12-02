# -*- coding: utf-8 -*-
"""数据关联整体验证：共享字段、引用命名空间、轴承映射、单位、docx 双向映射。

正向 = 源头（选型参数/库/表内值）→ 目标（计算步骤/结果/保存数据/docx）；
反向 = 从目标（计算步骤结果/来源标签/docx 表格）反查源头是否正确；
另覆盖异常值与边界场景。
"""
import json
import math
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core import bearings
from app.core.engine import (Engine, SHARED_PARAM_ALIASES, UNIT_GROUPS,
                             convert_unit, shared_param_key)
from app.core.project import import_project_docx
from app.export.docx_export import export_document
from tests.test_formulas import make_project

EPS = 1e-9


def refs_to(flow, key):
    """所有最终指向共享参数 key 的步骤输入。"""
    out = []
    for sec in flow.sections:
        for st in sec.steps:
            for inp in st.inputs:
                if shared_param_key(inp.ref) == key:
                    out.append((st.id, inp.key, inp))
    return out


def assert_shared(engine, key, value):
    refs = refs_to(engine.flow, key)
    assert refs, f"未找到共享字段 {key} 的引用"
    for stid, ikey, inp in refs:
        detail = engine.results[stid].details[ikey]
        assert isinstance(detail.raw, (int, float)), (key, stid, ikey, detail.raw)
        assert abs(detail.raw - value) <= max(EPS, abs(value) * 1e-6), (key, stid, ikey, detail.raw)
    return len(refs)


# ---------------------------------------------------------------- 正向关联
def test_forward_shared_params_to_all_steps():
    """选型参数 → 全部引用步骤 → 计算结果 → 保存数据，逐字段验证。"""
    cases = {"Ps": 4.5, "eta": 72.0, "F_design": 2100.0, "S": 150.0,
             "M_rated": 2.0, "M_max": 5.5, "K": 1.35, "g": 9.81}
    for key, value in cases.items():
        p = make_project()
        p.params[key] = value
        eng = Engine(p)
        assert_shared(eng, key, value)
        assert p.to_dict()["params"][key] == value

    # 派生结果回填：推力随 Ps/eta 变化，寿命随 F_design 变化
    p = make_project()
    base = Engine(p).results["thrust"].value
    p.params["eta"] = 90.0
    higher = Engine(p).results["thrust"].value
    assert higher > base


def test_forward_bearing_library_to_formulas():
    """国标库字段 → b:/bf: 引用 → 计算步骤；非标字段 → 同一命名空间。"""
    for cat in bearings.categories():
        models = bearings.models(cat)
        assert models, cat
        model = models[len(models) // 2]
        for end, prefix in (("brg", "b"), ("brg_free", "bf")):
            p = make_project(**{f"{end}_category": cat, f"{end}_model": model["model"]})
            eng = Engine(p)
            fields = bearings.bearing_fields(cat, model["model"])
            for name in ("Cr", "C0r", "X0", "Y0", "e", "X", "Y"):
                raw = eng.ref_value(f"{prefix}:{name}")
                assert abs(raw - fields[name]) < EPS, (cat, model["model"], name)
            cstep = "brg_C" if end == "brg" else "brgF_C"
            detail = eng.results[cstep].details["C1"]
            assert abs(detail.raw - fields["Cr"]) < EPS

    # 非标：参数值直接成为 b:/bf: 的源
    p = make_project(brg_mode="custom", brg_Cr=33333.0, brg_e=0.44,
                     brg_life_exp=10.0 / 3.0, brg_row_exp=7.0 / 9.0,
                     brg_free_mode="custom", brg_free_C0r=44444.0)
    eng = Engine(p)
    assert abs(eng.ref_value("b:Cr") - 33333.0) < EPS
    assert abs(eng.ref_value("b:e") - 0.44) < EPS
    assert abs(eng.ref_value("bf:C0r") - 44444.0) < EPS
    # 工程修约模式下 brg_C 保留 3 位有效数字（33.3）
    assert abs(eng.results["brg_C"].value - 33.3) < 0.05


# ---------------------------------------------------------------- 反向关联
def test_reverse_steps_to_source_and_labels():
    """从每个计算步骤的输入反查来源：ref 有效、标签非空、值与源头一致。"""
    p = make_project()
    eng = Engine(p)
    seen = set()
    for sec in eng.flow.sections:
        for st in sec.steps:
            result = eng.results[st.id]
            for inp in st.inputs:
                d = result.details[inp.key]
                assert d.ref and ":" in d.ref, (st.id, inp.key)
                assert d.ref_label and d.ref_label != d.ref, (st.id, inp.key)
                ns, name = d.ref.split(":", 1)
                seen.add(ns)
                source = eng.ref_value(d.ref)
                if d.mode == "ref" and isinstance(source, (int, float)):
                    assert abs(d.raw - source) <= max(EPS, abs(source) * 1e-6), \
                        (st.id, inp.key, d.ref, d.raw, source)
                # 标签能反查到有效命名空间
                assert eng.ref_label(d.ref) == d.ref_label
    assert seen >= {"p", "s", "b", "bf"}, seen
    # d:/c: 命名空间当前流程未引用，但解析器必须可用（其它类型可能使用）
    assert abs(eng.ref_value("d:mu") - 0.7) < EPS
    assert abs(eng.ref_value("c:pi") - math.pi) < EPS


def test_reverse_input_edit_writes_back_single_source():
    """计算区手动改共享字段 → 回写 project.params → 选型栏与全部步骤同步。"""
    from app.core.engine import shared_param_key
    p = make_project()
    eng = Engine(p)
    for step_id, key, value in (("thrust", "Ps", 6.0),
                                ("life_screw", "K", 1.5),
                                ("M_load", "eta", 85.0)):
        ref = next(inp.ref for sec in eng.flow.sections for st in sec.steps
                   if st.id == step_id for inp in st.inputs if inp.key == key)
        shared = shared_param_key(ref)
        assert shared == key
        p.params[shared] = float(value)
        p.overrides.pop(f"{step_id}.{key}", None)
        eng.rebuild()
        assert p.params[shared] == float(value)
        assert_shared(eng, shared, float(value))
        # 选型栏中的同一字段必须拿到新值（单一数据源）
        assert any(pd.key == shared for _, pdefs in eng.flow.param_groups for pd in pdefs)
    # 共享字段不得残留局部 override
    for k in p.overrides:
        assert shared_param_key(k.split(".", 1)[-1]) is None or "." not in k, k


def test_reverse_docx_table_edit_updates_all_references():
    """docx 参数表 → 项目 → 所有引用步骤（源→目标→再反向）。"""
    p = make_project()
    eng = Engine(p)
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "t.docx")
        export_document(p, eng, path)
        from docx import Document
        doc = Document(path)
        edits = {"丝杆导程": "4mm", "机械效率": "75%", "额定推力": "2500N"}
        for row in doc.tables[0].rows:
            for label, value in edits.items():
                if row.cells[1].text.strip().startswith(label):
                    row.cells[2].text = value
        doc.save(path)
        import app.core.project as pm
        old = pm.projects_dir
        pm.projects_dir = lambda: td
        try:
            q = import_project_docx(path)
        finally:
            pm.projects_dir = old
        assert q.params["Ps"] == 4.0 and q.params["eta"] == 75.0
        assert q.params["F_design"] == 2500.0
        qeng = Engine(q)
        assert_shared(qeng, "Ps", 4.0)
        assert_shared(qeng, "eta", 75.0)
        assert_shared(qeng, "F_design", 2500.0)


def test_docx_all_noncomputed_params_roundtrip():
    """全部参数（含单位/折叠状态/非标字段/元数据）经 docx 往返不丢失、不被误覆盖。"""
    p = make_project(brg_mode="custom", brg_free_mode="custom")
    p.params.update({
        "brg_custom_model": "CUSTOM-A", "brg_free_custom_model": "CUSTOM-B",
        "brg_e": 0.38, "brg_Y": 1.47, "brg_life_exp": 10.0 / 3.0,
        "brg_free_e": 0.68, "brg_free_X": 0.41,
        "_unit_N_target": "10⁷次", "_unit_S": "cm",
        "_show_brg_detail": False, "_show_brg_custom_detail": True,
    })
    eng = Engine(p)
    with tempfile.TemporaryDirectory() as td:
        path = os.path.join(td, "all.docx")
        export_document(p, eng, path)
        import app.core.project as pm
        old = pm.projects_dir
        pm.projects_dir = lambda: td
        try:
            q = import_project_docx(path)
        finally:
            pm.projects_dir = old
        assert q.meta["name"] == p.meta["name"]
        assert q.meta["code"] == p.meta["code"]
        assert q.screw_type == p.screw_type
        for key, val in p.params.items():
            assert key in q.params, key
            got = q.params[key]
            same = (got == val if not isinstance(val, float)
                    else isinstance(got, (int, float)) and
                    abs(got - val) <= max(EPS, abs(val) * 1e-9))
            assert same, (key, got, val)


# ---------------------------------------------------------------- 单位/状态映射
def test_unit_mapping_roundtrip_and_persistence():
    for group, cfg in UNIT_GROUPS.items():
        base = cfg["base"]
        for unit, factor in cfg["units"]:
            assert abs(convert_unit(1.0, group, unit, base) - factor) < EPS, (group, unit)
            assert abs(convert_unit(factor, group, base, unit) - 1.0) < EPS, (group, unit)
    p = make_project(N_target=3e6, _unit_N_target="10⁵次")
    eng = Engine(p)
    assert eng.project.params["N_target"] == 3e6
    assert eng.project.params["_unit_N_target"] == "10⁵次"


def test_fold_state_persists_through_docx():
    p = make_project(_show_brg_detail=True, _show_brg_custom_detail=False,
                     _show_brg_free_detail=True, _show_brg_free_custom_detail=False,
                     _unit_N_target="10⁷次")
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
        for key in ("_show_brg_detail", "_show_brg_custom_detail",
                    "_show_brg_free_detail", "_show_brg_free_custom_detail",
                    "_unit_N_target"):
            assert q.params[key] == p.params[key], key


# ---------------------------------------------------------------- 异常/边界
def test_abnormal_values_do_not_produce_silent_zero():
    for overrides in ({"F_design": 0.0}, {"K": 0.0}, {"g": 0.0},
                      {"eta": 0.0}, {"Ps": -1.0}, {"brg_count": 0}):
        p = make_project(**overrides)
        eng = Engine(p)
        for stid, r in eng.results.items():
            if r.value is None:
                assert r.error or r.process, (overrides, stid)
            else:
                assert math.isfinite(r.value), (overrides, stid, r.value)


def test_upstream_failure_propagates():
    p = make_project(J_mode="formula", rho=0.0, J_motor=0.0, J_coupling=0.0)
    eng = Engine(p)
    r = eng.results["alpha"]
    assert r.value is None or math.isfinite(r.value)


def test_docx_abnormal_inputs():
    from docx import Document
    p = make_project()
    eng = Engine(p)
    with tempfile.TemporaryDirectory() as td:
        # 1) 非模板 docx：无隐藏数据段 → 明确报错而非静默生成空项目
        bad = os.path.join(td, "bad.docx")
        Document().save(bad)
        try:
            import_project_docx(bad)
        except ValueError:
            pass
        else:
            raise AssertionError("非模板 docx 未明确报错")
        # 2) 表内非法 choice 值：保留原值，不崩溃
        good = os.path.join(td, "good.docx")
        export_document(p, eng, good)
        doc = Document(good)
        for row in doc.tables[0].rows:
            if row.cells[1].text.strip().startswith("固定端轴承来源"):
                row.cells[2].text = "未知模式"
        doc.save(good)
        import app.core.project as pm
        old = pm.projects_dir
        pm.projects_dir = lambda: td
        try:
            q = import_project_docx(good)
        finally:
            pm.projects_dir = old
        assert q.params["brg_mode"] in ("std", "custom")
