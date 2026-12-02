# -*- coding: utf-8 -*-
"""暴力验证数据关联：全类型 × 轴承类别 × 模式 × 型号 × 修约 × 惯量 × 寿命单位。

运行：python tests/brute_force_links.py
退出码 0 表示全部通过；非 0 表示发现问题（问题明细输出到 stdout）。
"""
import itertools
import math
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core import bearings
from app.core.engine import Engine, shared_param_key
from app.core.formulas import SCREW_TYPES, build_flow
from app.core.project import Project, import_project_docx
from app.export.docx_export import export_document


def base_params(screw_type):
    flow = build_flow(screw_type, {})
    return {p.key: p.default for _, pdefs in flow.param_groups
            for p in pdefs if not p.computed}


def make_params(st, cat, mode, model_idx, round_mode, jmode, unit, bad=None):
    p = base_params(st)
    p.update({
        "F_design": 1700.0, "S": 120.0, "v": 150.0, "N_target": 3e6,
        "M_rated": 1.27, "M_max": 4.46, "Mz": 0.25, "eta": 80.0,
        "Ps": 3.0, "d0": 12.0, "Ca": 13.2, "C0a": 27.0,
        "brg_category": cat, "brg_model": model_idx, "brg_mode": mode,
        "brg_free_category": cat, "brg_free_model": model_idx,
        "brg_free_mode": mode, "brg_count": 1, "brg_free_count": 1,
        "K": 1.2, "S0": 2.0, "S0_max": 1.5, "Fr": 0.0, "Fa_free": 0.0,
        "round_mode": round_mode, "J_mode": jmode,
        "J_rot_manual": 96.492, "_unit_N_target": unit,
    })
    models = bearings.models(cat)
    model = models[model_idx % len(models)]["model"]
    p["brg_model"] = model
    p["brg_free_model"] = model
    if mode == "custom":
        p.update({
            "brg_Cr": 14000.0, "brg_C0r": 8000.0, "brg_d": 25.0,
            "brg_D": 52.0, "brg_B": 15.0, "brg_X0": 0.6, "brg_Y0": 0.5,
            "brg_e": 0.26, "brg_X": 0.56, "brg_Y": 1.6,
            "brg_life_exp": 10.0 / 3.0, "brg_row_exp": 7.0 / 9.0,
            "brg_free_Cr": 9000.0, "brg_free_C0r": 5000.0,
            "brg_free_d": 25.0, "brg_free_D": 47.0, "brg_free_B": 12.0,
            "brg_free_X0": 0.6, "brg_free_Y0": 0.5, "brg_free_e": 0.26,
            "brg_free_X": 0.56, "brg_free_Y": 1.6,
            "brg_free_life_exp": 3.0, "brg_free_row_exp": 0.7,
        })
    if bad:
        p.update(bad)
    return p


def check_results(eng, label, problems):
    for step_id, r in eng.results.items():
        if r.value is None:
            if not r.error and "不适用" not in r.process:
                problems.append(f"{label} | {step_id} 无值且无失败/不适用说明")
        elif not math.isfinite(r.value):
            problems.append(f"{label} | {step_id} 非有限值 {r.value}")
        for key, d in r.details.items():
            if d.ref and ":" not in d.ref:
                problems.append(f"{label} | {step_id}.{key} 引用格式错误 {d.ref}")
            if not d.ref_label:
                problems.append(f"{label} | {step_id}.{key} 来源标签缺失")


def check_shared(eng, value, label, problems):
    refs = [(st.id, inp.key) for sec in eng.flow.sections for st in sec.steps
            for inp in st.inputs if shared_param_key(inp.ref) == "Ps"]
    if not refs:
        problems.append(f"{label} | 未找到 Ps 引用")
        return
    for stid, ikey in refs:
        raw = eng.results[stid].details[ikey].raw
        if not isinstance(raw, (int, float)) or abs(raw - value) > 1e-6:
            problems.append(f"{label} | {stid}.{ikey} Ps 未同步: {raw} != {value}")


def main():
    started = time.time()
    problems = []
    count = 0
    types = list(SCREW_TYPES)
    cats = list(bearings.categories())
    units = ["次", "10⁵次", "10⁶次"]
    combos = itertools.product(types, cats, ["std", "custom"], range(3),
                               ["doc", "full"], ["formula", "manual"], units)
    for st, cat, mode, mi, rm, jm, unit in combos:
        label = f"{st}/{cat}/{mode}/{mi}/{rm}/{jm}/{unit}"
        params = make_params(st, cat, mode, mi, rm, jm, unit)
        meta = {"id": "bf", "name": "暴力测试", "code": "BF", "screw_type": st}
        try:
            eng = Engine(Project(meta, params, {}))
        except Exception as exc:
            problems.append(f"{label} | 引擎异常: {exc}")
            continue
        check_results(eng, label, problems)
        # 每 16 组做一次共享字段反向变更验证
        if count % 16 == 0:
            params["Ps"] = 4.5
            eng.rebuild()
            check_shared(eng, 4.5, label, problems)
            params["Ps"] = 3.0
            eng.rebuild()
        count += 1

    # 异常/边界注入
    bad_cases = [
        {"F_design": 0.0}, {"F_design": -100.0}, {"eta": 0.0}, {"eta": 150.0},
        {"K": 0.0}, {"g": 0.0}, {"Ps": 0.0}, {"Ps": -3.0}, {"brg_count": 0},
        {"brg_count": -1}, {"N_target": 0.0}, {"J_rot_manual": 1e-15},
        {"N_target": 1e15}, {"M_rated": 0.0}, {"Ca": 0.0},
    ]
    bad_count = 0
    for bad in bad_cases:
        for st in types:
            label = f"异常/{st}/{bad}"
            params = make_params(st, "deep_groove", "std", 0, "doc", "manual", "10⁶次", bad)
            try:
                eng = Engine(Project({"id": "x", "name": "x", "screw_type": st}, params, {}))
            except Exception as exc:
                problems.append(f"{label} | 引擎异常: {exc}")
                continue
            check_results(eng, label, problems)
            bad_count += 1

    # docx 模板抽样往返（每种类型）
    docx_count = 0
    with tempfile.TemporaryDirectory() as td:
        import app.core.project as pm
        old = pm.projects_dir
        pm.projects_dir = lambda: td
        try:
            for st in types:
                params = make_params(st, "angular", "custom", 1, "doc", "formula", "10⁵次")
                proj = Project({"id": "d", "name": "docx抽样", "code": "DX",
                                "screw_type": st}, params, {})
                path = os.path.join(td, f"{st}.docx")
                export_document(proj, Engine(proj), path)
                try:
                    restored = import_project_docx(path)
                except Exception as exc:
                    problems.append(f"docx/{st} | 导入异常: {exc}")
                    continue
                for key in ("F_design", "Ps", "eta", "N_target", "brg_mode",
                            "brg_Cr", "_unit_N_target", "round_mode"):
                    if restored.params.get(key) != params.get(key):
                        problems.append(f"docx/{st} | {key} 往返不一致: "
                                        f"{restored.params.get(key)} != {params.get(key)}")
                docx_count += 1
        finally:
            pm.projects_dir = old

    print(f"组合验证: {count} 组")
    print(f"异常/边界注入: {bad_count} 组")
    print(f"docx 抽样往返: {docx_count} 组")
    print(f"耗时: {time.time() - started:.1f}s")
    if problems:
        print(f"发现问题 {len(problems)} 项：")
        for p in problems[:40]:
            print(" -", p)
        return 1
    print("暴力验证结论：全部通过，未发现数据关联问题。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
