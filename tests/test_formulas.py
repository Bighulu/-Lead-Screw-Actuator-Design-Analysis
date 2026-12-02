# -*- coding: utf-8 -*-
"""公式引擎回归测试：以独立手算的参考算例基准值校核全部关键步骤。

运行：python tests/test_formulas.py   （或 pytest tests/）
参考算例基准与软件默认参数无关：测试内显式固定全部输入。
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.engine import Engine
from app.core.project import Project
from app.core.formulas import build_flow
from app.core import settings
from app.core.formula import fmt_val

PI = 3.141592653589793

# 参考算例输入（独立手算基准）
REF = dict(
    F_design=1700.0, S=120.0, v=150.0, N_target=3e6,
    U="AC220V", Pmotor=400.0, n_rated=3000.0, n_max=7000.0,
    M_rated=1.27, M_max=4.46,
    d0=12.0, Ps=3.0, Ca=13.2, C0a=27.0, eta=80.0, Mz=0.25, gap=0.02,
    brg_category="deep_groove", brg_model="6005", brg_count=1,
    brg_free_category="deep_groove", brg_free_model="6805", brg_free_count=1,
    journal=25.0, K=1.2, S0=2.0, S0_max=1.5, Fr=0.0, Fa_free=0.0,
    round_mode="doc", g=9.793, J_mode="manual", J_rot_manual=96.492,
    rho=7850.0, L_screw=200.0, d_inner=0.0, J_motor=0.0, J_coupling=0.0,
)


def make_project(screw_type="inverted_prs", **param_overrides):
    flow = build_flow(screw_type, {})
    params = {}
    for _, pdefs in flow.param_groups:
        for p in pdefs:
            if not p.computed:
                params[p.key] = p.default
    params.update(REF)
    params.update(param_overrides)
    meta = {"id": "test", "name": "测试", "code": "REF-01", "screw_type": screw_type}
    return Project(meta, params, {})


def approx(a, b, rel=1e-3):
    assert a is not None, f"结果为空，期望 {b}"
    assert abs(a - b) <= rel * max(abs(b), 1e-12), f"{a} != {b} (rel={rel})"


def test_reference_values():
    """参考算例（工程修约模式）全部关键数值。"""
    eng = Engine(make_project())
    r = eng.results
    approx(r["thrust"].value, 1709, 1e-3)          # F额定 = 1709 N
    approx(r["life_screw"].value, 270.9, 1e-3)     # L10 = 270.9×10⁶ r
    approx(r["cycles_screw"].value, 3.38e6, 5e-3)  # 3.38×10⁶ 次
    approx(r["static_screw"].value, 7.05, 1e-3)    # Fm = 7.05 kN
    approx(r["brg_C"].value, 10.1, 1e-3)           # C = 10.1 kN
    approx(r["brg_P"].value, 1700, 1e-6)           # P = Fa = 1700 N
    approx(r["brg_life"].value, 121.3, 1e-3)       # 121.3×10⁶ r
    approx(r["brg_cycles"].value, 1.51e6, 5e-3)    # 1.51×10⁶ 次
    approx(r["brg_static"].value, 850, 1e-6)       # P0 = 850 N
    approx(r["brg_static_max"].value, 3525, 1e-3)  # 3525 N
    approx(r["M_load"].value, 1.26, 1e-6)          # M负载 = 1.26 N·m
    approx(r["J_move"].value, 3.96e-5, 1e-3)       # J移 = 3.96×10⁻⁵
    approx(r["J_rot"].value, 9.65e-5, 1e-3)        # J转 = 9.65×10⁻⁵
    approx(r["alpha"].value, 73.48, 1e-3)          # α = 73.48 rad/s²
    approx(r["a_rated"].value, 0.035, 5e-3)        # a = 0.035 m/s²
    approx(r["alpha_max"].value, 23512, 1e-3)      # αmax = 23512 rad/s²
    approx(r["t_start"].value, 0.01336, 5e-3)      # t ≈ 14 ms
    approx(r["a_max"].value, 11.22, 5e-3)          # amax = 11.22 m/s²
    assert r["thrust"].check_status is True
    assert r["brg_static"].check_status is True
    assert r["brg_static_max"].check_status is True
    approx(eng.computed["a_rated"], 0.035, 5e-3)
    approx(eng.computed["a_max"], 11.22, 5e-3)
    approx(eng.computed["life_actual"], 1.51e6, 5e-3)


def test_full_precision_mode():
    eng = Engine(make_project(round_mode="full"))
    r = eng.results
    approx(r["M_load"].value, 1700 * 0.003 / (2 * PI * 0.8) + 0.25, 1e-6)
    approx(r["alpha"].value, (1.27 - r["M_load"].value) /
           (r["J_move"].value + 96.492e-6), 1e-6)


def test_manual_override():
    # 共享字段（M_rated 等选型参数）统一以 project.params 为单一数据源：
    # 手动值须回写 params，不能只写局部 override。
    proj = make_project()
    proj.params["M_rated"] = 2.0
    eng = Engine(proj)
    approx(eng.results["thrust"].value, (2.0 - 0.25) * 2 * PI * 0.8 / 0.003, 1e-6)
    # 步骤派生值（如 brg_C 的 C1 来自 b:Cr 样册）仍可用局部 override
    proj2 = make_project()
    proj2.overrides["brg_C.C1"] = {"mode": "manual", "value": 20.0}  # N，经 conv=0.001 → kN
    eng2 = Engine(proj2)
    approx(eng2.results["brg_C"].value, 20.0 * 0.001, 1e-6)


def test_bearing_category_switch():
    eng = Engine(make_project(brg_category="angular", brg_model="7205C"))
    approx(eng.results["brg_P"].value, 1.47 * 1700, 1e-6)
    eng2 = Engine(make_project(brg_category="tapered", brg_model="30205"))
    cb = eng2.results["brg_C"].value
    p = eng2.results["brg_P"].value / 1000
    approx(eng2.results["brg_life"].value, (cb / (1.2 * p)) ** (10 / 3), 1e-3)
    eng3 = Engine(make_project(brg_category="thrust", brg_model="51105"))
    approx(eng3.results["brg_P"].value, 1700, 1e-6)
    approx(eng3.results["brg_static"].value, 1700, 1e-6)


def test_free_end_independent():
    # 游动端独立类别：角接触 7205C，Fa_free=500 → P=Y·Fa；固定端仍深沟球
    eng = Engine(make_project(brg_free_category="angular", brg_free_model="7205C",
                              Fa_free=500.0))
    r = eng.results
    approx(r["brgF_P"].value, 1.47 * 500, 1e-6)
    assert r["brg_P"].value == 1700
    cb = r["brgF_C"].value
    approx(r["brgF_life"].value, (cb / (1.2 * 0.735)) ** 3, 1e-3)
    # 游动端不受载 → 寿命不适用，且不影响标准寿命
    eng2 = Engine(make_project())
    assert eng2.results["brgF_life"].value is None
    assert eng2.results["brgF_cycles"].value is None
    approx(eng2.computed["life_actual"], 1.51e6, 5e-3)


def test_other_screw_types():
    for st in ("standard_prs", "ball_screw", "trapezoidal"):
        eng = Engine(make_project(st))
        assert eng.results["thrust"].value is not None, st
        assert eng.results["a_max"].value is not None, st
    eng = Engine(make_project("trapezoidal"))
    assert 0 < eng.results["eta_calc"].value < 1
    assert eng.results["lambda"].check_status is not None
    # 梯形：效率手算 η = tanλ/tan(λ+ρ')
    lam = __import__("math").atan(3.0 / (PI * 12.0))
    rho = __import__("math").atan(0.10 / __import__("math").cos(__import__("math").radians(15)))
    approx(eng.results["eta_calc"].value,
           __import__("math").tan(lam) / __import__("math").tan(lam + rho), 1e-6)
    eng = Engine(make_project("ball_screw"))
    assert eng.results["F_cr"].value > 0
    assert eng.results["n_cr"].value > 0


def test_stability_check_units():
    # 滚珠丝杠稳定性校核：F_design(N) 应化为 kN 后与 F_cr/fs(kN) 比较
    eng = Engine(make_project("ball_screw", d1=10.0, L_install=300.0, fs_stab=3.0))
    r = eng.results["F_cr"]
    expect = PI ** 2 * 206e9 * (PI * 0.01 ** 4 / 64) / (0.7 * 0.3) ** 2 / 1000.0
    approx(r.value, expect, 1e-6)
    assert r.check_status is True  # 1.7 kN ≤ 22.6/3 kN


def test_cycles_process_display():
    # 代入过程不应重复出现 10⁶（conv 与公式字面量只计一次）
    eng = Engine(make_project())
    proc = eng.results["cycles_screw"].process
    subst = proc.split(" = ")[0]
    assert subst.count("10⁶") == 1, proc
    assert "270.9" in subst and "2×120" in subst, proc


def test_inertia_formula_mode():
    eng = Engine(make_project(J_mode="formula"))
    expect = 7850 * PI * 0.2 * 0.012 ** 4 / 32
    approx(eng.results["J_rot"].value, expect, 5e-3)
    eng2 = Engine(make_project(J_mode="formula", J_formula_type="hollow", d_inner=6.0))
    expect2 = 7850 * PI * 0.2 * (0.012 ** 4 - 0.006 ** 4) / 32
    approx(eng2.results["J_rot"].value, expect2, 5e-3)


def test_global_decimals():
    old = settings._CFG
    try:
        settings._CFG = {"display_decimals": 4}
        assert fmt_val(1709.0264035) == "1709.0264"
        assert fmt_val(0.035) == "0.035"
        settings._CFG = {"display_decimals": 1}
        assert fmt_val(1709.0264035) == "1709"
        assert fmt_val(3.38e6) == "3.4×10⁶"
    finally:
        settings._CFG = old


def test_efficiency_global_config():
    """机械效率默认值来自 config.json，且三处计算步骤全局联动 p:eta。"""
    old = settings._CFG
    try:
        settings._CFG = {"display_decimals": 3,
                         "mechanical_efficiency": {"inverted_prs": 75.0}}
        flow = build_flow("inverted_prs", {})
        eta_defs = [p for _, ps in flow.param_groups for p in ps if p.key == "eta"]
        assert len(eta_defs) == 1 and eta_defs[0].default == 75.0
        # 单值写法对所有类型生效，并支持 0~1 小数
        settings._CFG = {"mechanical_efficiency": 0.85}
        assert settings.efficiency_default("standard_prs") == 85.0
        # 项目参数 eta 优先于全局默认，且推力/静强度/负载转矩三处同步联动
        eng = Engine(make_project(eta=60.0, round_mode="full"))
        r = eng.results
        approx(r["thrust"].value, (1.27 - 0.25) * 2 * PI * 0.6 / 0.003, 1e-6)
        approx(r["static_screw"].value, (4.46 - 0.25) * 2 * PI * 0.6 / 0.003 / 1000, 1e-6)
        approx(r["M_load"].value, 1700 * 0.003 / (2 * PI * 0.6) + 0.25, 1e-6)
    finally:
        settings._CFG = old


def test_process_text_has_multiplication_signs():
    """代入过程相邻数值之间应显式显示乘号，不粘连成 1.21.7。"""
    eng = Engine(make_project(round_mode="full"))
    proc = eng.results["life_screw"].process
    assert "1.2×1.7" in proc, proc
    assert "0.6×0+0.5×1700" in eng.results["brg_static"].process
    assert "1700×0.003/(2π×0.8)+0.25" in eng.results["M_load"].process


def test_param_visibility_rules():
    """获取方式与条件可见规则：惯量按模式切换、空心内径按公式类型显示。"""
    flow = build_flow("inverted_prs", {})
    pdefs = {p.key: p for _, ps in flow.param_groups for p in ps}
    assert pdefs["J_rot_manual"].is_visible({"J_mode": "manual"}) is True
    assert pdefs["J_rot_manual"].is_visible({"J_mode": "formula"}) is False
    assert pdefs["rho"].is_visible({"J_mode": "formula"}) is True
    assert pdefs["rho"].is_visible({"J_mode": "manual"}) is False
    assert pdefs["d_inner"].is_visible(
        {"J_mode": "formula", "J_formula_type": "hollow"}) is True
    assert pdefs["d_inner"].is_visible(
        {"J_mode": "formula", "J_formula_type": "solid"}) is False
    # 纯输入参数不参与显隐规则
    assert pdefs["F_design"].is_visible({}) is True

    from app.core.formulas import key_steps
    e = Engine(make_project("ball_screw"))
    ids = [s.id for s in key_steps("ball_screw", e.flow)]
    assert "F_cr" in ids and "n_cr" in ids and "thrust" in ids


def test_param_symbols():
    """所有参数都有对应符号，界面在名称后显示。"""
    from app.core.engine import PARAM_SYMBOLS
    for st in ("inverted_prs", "standard_prs", "ball_screw", "trapezoidal"):
        flow = build_flow(st, {})
        for _, ps in flow.param_groups:
            for p in ps:
                assert p.symbol, f"{st}/{p.key} 缺少符号"
                assert p.symbol == PARAM_SYMBOLS.get(p.key, "")
    assert [p.symbol for _, ps in build_flow("inverted_prs", {}).param_groups
            for p in ps if p.key == "eta"] == ["η"]


def test_unit_conversion_and_groups():
    """单位切换：显示换算正确，内部基准单位不变。"""
    from app.core.engine import convert_unit, UNIT_GROUPS, unit_group_for
    assert unit_group_for("S") == "length"
    assert unit_group_for("F_design") == "force"
    assert unit_group_for("eta") is None  # 百分比不支持切换
    assert abs(convert_unit(120.0, "length", "mm", "cm") - 12.0) < 1e-9
    assert abs(convert_unit(15.0, "length", "cm", "mm") - 150.0) < 1e-9
    assert abs(convert_unit(1.0, "force", "kN", "N") - 1000.0) < 1e-9
    assert abs(convert_unit(1.0, "inertia", "kg·m²", "kg·mm²") - 1e6) < 1e-6
    # 所有组单位往返换算回到原值
    for g, cfg in UNIT_GROUPS.items():
        for u, _ in cfg["units"]:
            assert abs(convert_unit(convert_unit(7.0, g, u, cfg["base"]),
                                    g, cfg["base"], u) - 7.0) < 1e-6, (g, u)


def test_project_load_keeps_manual_inertia():
    """项目加载不得覆盖用户明确填写的实测惯量。"""
    import tempfile, os
    from app.core.project import Project
    meta = {"id": "t", "name": "惯量测试", "code": "INR-01", "screw_type": "inverted_prs"}
    params = {p.key: p.default for _, ps in build_flow("inverted_prs", {}).param_groups
              for p in ps if not p.computed}
    params.update(J_mode="manual", J_rot_manual=96.492)
    proj = Project(meta, params, {})
    fd, path = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    try:
        proj.path = path
        proj.save()
        loaded = Project.load(path)
        assert loaded.params["J_mode"] == "manual"
        assert loaded.params["J_rot_manual"] == 96.492
    finally:
        if os.path.exists(path):
            os.remove(path)


def test_input_symbols_mapping():
    """计算步骤输入项符号映射：希腊字母与下标写法与公式一致。"""
    class FakeQApp:
        pass
    from app.core.engine import INPUT_SYMBOLS, InputDef
    assert INPUT_SYMBOLS["eta"] == "η"
    assert INPUT_SYMBOLS["rho"] == "ρ"
    assert INPUT_SYMBOLS["alpha"] == "α"
    # InputDef 自动按 key 填充 symbol
    d = InputDef("eta", "机械效率", "%", "p:eta")
    assert d.symbol == "η"
    d2 = InputDef("eta", "机械效率", "%", "p:eta", symbol="自定义")
    assert d2.symbol == "自定义"


def test_calculator_evaluate():
    """科学计算器求值：四则/函数/常量/幂，与标准库一致。"""
    import math
    from app.ui.calculator import CalculatorDialog
    c = CalculatorDialog.__new__(CalculatorDialog)  # 不构造 QWidget，仅用静态方法求值
    cases = [
        ("(1.27-0.25)*2*pi*0.8/0.003", (1.27 - 0.25) * 2 * math.pi * 0.8 / 0.003),
        ("sqrt(2)", math.sqrt(2)),
        ("log(1000)", 3.0),
        ("ln(e)", 1.0),
        ("2^10", 1024.0),
    ]
    for expr, exp in cases:
        val, err = c.evaluate(expr)
        assert err is None, (expr, err)
        assert abs(val - exp) <= 1e-6 * max(abs(exp), 1), (expr, val, exp)
    val, err = c.evaluate("1/0")
    assert err == "除数为零"


def test_shared_params_single_source():
    """共享字段（导程/效率/设计力）单一数据源：改一处所有引用步骤同步。"""
    from app.core.engine import Engine, shared_param_key
    assert shared_param_key("p:Ps") == "Ps"
    assert shared_param_key("p:eta") == "eta"
    assert shared_param_key("p:F_design") == "F_design"
    assert shared_param_key("s:life_screw") is None  # 步骤派生值不共享

    p = make_project(round_mode="full")
    e = Engine(p)
    # 修改导程：所有引用 p:Ps 的步骤输入应读到同一值
    p.params["Ps"] = 5.0
    e.rebuild()
    for sec in e.flow.sections:
        for st in sec.steps:
            for inp in st.inputs:
                if inp.ref == "p:Ps":
                    _, _, val = e.input_state(st, inp)
                    assert abs(val - 5.0) < 1e-9, (st.id, inp.key, val)
    # 推力与导程成反比：5mm 时推力应小于 3mm
    f5 = e.results["thrust"].value
    p.params["Ps"] = 3.0
    e.rebuild()
    f3 = e.results["thrust"].value
    assert f5 < f3

    # 效率同理：所有引用 p:eta 的步骤同步
    p.params["eta"] = 75.0
    e.rebuild()
    for sec in e.flow.sections:
        for st in sec.steps:
            for inp in st.inputs:
                if inp.ref == "p:eta":
                    _, _, val = e.input_state(st, inp)
                    assert abs(val - 75.0) < 1e-9, (st.id, inp.key, val)

    # normalize 清除历史共享 override
    p.overrides["thrust.Ps"] = {"mode": "manual", "value": 9.0}
    assert e.normalize_shared_overrides() == 1
    assert "thrust.Ps" not in p.overrides


def test_extended_bearing_categories():
    """扩展轴承库：新增类别齐全、字段完整、当量载荷规则正确。"""
    from app.core import bearings
    required = ["four_point", "cylindrical_roller", "double_row_angular",
                "self_aligning", "needle_roller", "thrust_roller"]
    for cat in required:
        assert cat in bearings.categories(), cat
        ms = bearings.models(cat)
        assert len(ms) > 0, cat
        for m in ms:
            for f in ("model", "d", "D", "B", "Cr", "C0r", "X0", "Y0", "e", "X", "Y", "angle"):
                assert f in m, (cat, m["model"], f)
    # 当量载荷规则
    assert bearings.equivalent_dynamic("thrust_roller", 100, 500, 0, 0, 0) == 500
    assert bearings.equivalent_dynamic("cylindrical_roller", 800, 100, 0, 1, 0) == 800
    assert bearings.equivalent_dynamic("needle_roller", 800, 100, 0, 1, 0) == 800
    assert bearings.equivalent_static("thrust_roller", 0, 500, 0, 1) == 500
    # 四类电缸用新类别轴承都能跑通
    for cat in required:
        model = bearings.models(cat)[0]["model"]
        eng = Engine(make_project("inverted_prs", brg_category=cat, brg_model=model))
        assert eng.results["brg_C"].value > 0, (cat, eng.results["brg_C"].error)


def test_custom_bearing_mode():
    """轴承国标/非标模式：国标型号只读由库决定，非标从自定义参数计算。"""
    from app.core import bearings
    from app.core.engine import Engine
    # 国标模式：cr 来自库
    p = make_project()
    e = Engine(p)
    assert p.params.get("brg_mode", "std") == "std"
    cr_std = e.results["brg_C"].value
    fields = bearings.bearing_fields_for(p.params, "brg")
    assert abs(cr_std - fields["Cr"] / 1000) < 1e-6

    # 非标模式：cr 来自自定义参数，改值即联动
    p.params["brg_mode"] = "custom"
    p.params["brg_custom_model"] = "MY-BRG"
    p.params["brg_Cr"] = 30000.0
    p.params["brg_C0r"] = 60000.0
    p.params["brg_row_exp"] = 7 / 9
    e.rebuild()
    assert abs(e.results["brg_C"].value - 30.0) < 1e-6
    assert e.results["brg_C"].error is None
    # 自定义型号名进入步骤说明
    assert "MY-BRG" in e.flow.sections[3].desc
    p.params["brg_Cr"] = 50000.0
    e.rebuild()
    assert abs(e.results["brg_C"].value - 50.0) < 1e-6

    # 游动端独立非标
    p.params["brg_free_mode"] = "custom"
    p.params["brg_free_Cr"] = 20000.0
    e.rebuild()
    assert abs(e.results["brgF_C"].value - 20.0) < 1e-6
    # 全部步骤无错误
    assert not [(k, r.error) for k, r in e.results.items() if r.error]


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failed = 0
    for fn in fns:
        try:
            fn()
            print(f"[PASS] {fn.__name__}")
        except AssertionError as exc:
            failed += 1
            print(f"[FAIL] {fn.__name__}: {exc}")
    print(f"\n{len(fns) - failed}/{len(fns)} 通过")
    sys.exit(1 if failed else 0)