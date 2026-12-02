# -*- coding: utf-8 -*-
"""非标轴承冗余参数清理验证：移除不参与计算的字段 + 按类别隐藏无关系数。"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.engine import Engine
from app.core.formulas import build_flow
from app.core.project import import_project_docx
from app.export.docx_export import export_document
from tests.test_formulas import make_project

REMOVED = ("brg_d", "brg_D", "brg_B", "brg_angle",
           "brg_free_d", "brg_free_D", "brg_free_B", "brg_free_angle")
COEFFS = ("brg_X0", "brg_Y0", "brg_e", "brg_X", "brg_Y")


def test_unused_params_removed():
    p = make_project()
    flow = build_flow(p.screw_type, p.params)
    keys = {pd.key for _, pdefs in flow.param_groups for pd in pdefs}
    for key in REMOVED:
        assert key not in keys, key
    # 国标只读核对区仍可从库读取尺寸/接触角
    from app.core import bearings
    fields = bearings.bearing_fields("deep_groove", "6005")
    for key in ("d", "D", "B", "angle"):
        assert key in fields


def test_coeff_visibility_by_category():
    flow = build_flow("inverted_prs", {})
    pdefs = {pd.key: pd for _, group in flow.param_groups for pd in group}
    # 纯轴向/纯径向：P=Fa / P=Fr，系数不参与计算 → 隐藏
    for cat in ("thrust", "thrust_roller", "cylindrical_roller", "needle_roller"):
        params = {"brg_mode": "custom", "brg_category": cat}
        for key in COEFFS:
            assert not pdefs[key].is_visible(params), (cat, key)
    # 其它类别需按 Fa/Fr 判断 → 显示
    for cat in ("deep_groove", "angular", "four_point", "double_row_angular",
                "self_aligning", "tapered"):
        params = {"brg_mode": "custom", "brg_category": cat}
        for key in COEFFS:
            assert pdefs[key].is_visible(params), (cat, key)
    # 游动端同理
    free_pdefs = {k.replace("brg_", "brg_free_"): v for k, v in pdefs.items()
                  if k in COEFFS}
    for cat in ("thrust", "cylindrical_roller"):
        params = {"brg_free_mode": "custom", "brg_free_category": cat}
        for key in free_pdefs:
            assert not free_pdefs[key].is_visible(params), (cat, key)


def test_calculation_unchanged_after_cleanup():
    p = make_project(brg_mode="custom", brg_Cr=20000.0, brg_C0r=12000.0)
    eng = Engine(p)
    assert abs(eng.results["brg_C"].value - 20.0) < 0.05
    # 纯轴向类别：即使系数隐藏，计算仍按 P=Fa
    p2 = make_project(brg_mode="custom", brg_category="thrust",
                      brg_Cr=20000.0, brg_e=0.99, brg_Y=9.9)
    eng2 = Engine(p2)
    assert abs(eng2.results["brg_P"].value - p2.params["F_design"]) < 1e-6


def test_docx_roundtrip_after_cleanup():
    p = make_project(brg_mode="custom", brg_free_mode="custom",
                     brg_Cr=12345.0, brg_X0=0.55, brg_free_Cr=6789.0)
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
        for key in ("brg_Cr", "brg_X0", "brg_free_Cr", "brg_mode"):
            assert q.params[key] == p.params[key], key
