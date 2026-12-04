# -*- coding: utf-8 -*-
"""共用计算步骤构建器。

反向式/正向式行星滚柱丝杠共用推力/寿命/静强度/轴承/加速度公式族；
滚珠丝杠、梯形丝杠在此基础上按各自传动特性扩展独立流程。
轴承校核分固定端 / 游动端两组，各自独立选择类别与型号。
"""
from __future__ import annotations

import math
import re

from ..formula import R, S, N, O, F, P, Sup
from ..engine import ParamDef, InputDef, StepDef, SectionDef
from .. import bearings

PI = math.pi

# 直线加速度工况约束阈值（工程经验缺省值，按电机/丝杠样册可调整）
ACCEL_LIMIT_G = 5.0          # 最大直线加速度能力上限（g）
T_START_MIN_S = 0.05         # 最短启动时间（s），过短机械冲击大
T_START_MAX_S = 5.0          # 最长启动时间（s），过长响应差
M_MARGIN_MIN = 0.10          # 额定转矩相对负载转矩的最小余量
G0 = 9.80665                 # 标准重力加速度，仅用于 g 值换算判定


# ================================================================ 选型参数
def base_param_groups(screw_params: list, extra_groups: list | None = None,
                      eta_default=80.0) -> list:
    mech = [
        ParamDef("F_design", "额定推力（设计推力）", "N", 1000.0,
                 "电缸需要输出的额定直线推力，是寿命与加速度计算的负载依据。"),
        ParamDef("S", "行程", "mm", 100.0, "电缸单程直线行程；寿命换算按往返 2S 计。"),
        ParamDef("v_mode", "运行速度来源", "", "manual",
                 "手动填写：直接输入运行速度（兼容旧项目）；"
                 "由导程和额定转速计算：v = Ps × n额定 / 60。",
                 kind="choice", choices=[("手动填写", "manual"),
                                         ("由导程和额定转速计算", "calc")]),
        ParamDef("v", "运行速度", "mm/s", 100.0,
                 "手动填写模式下使用：电缸额定直线运行速度。",
                 mode_group="v_mode", mode_value="manual"),
        ParamDef("v_calc", "运行速度（计算）", "mm/s", 0.0,
                 "由丝杆导程与电机额定转速自动计算：v = Ps × n额定 / 60。",
                 computed=True, mode_group="v_mode", mode_value="calc"),
        ParamDef("N_target", "目标寿命（往复一次计一次）", "次", 1e6,
                 "设计要求的往返循环次数：滑台往复一次计为一次。用于寿命校核判定。"),
        ParamDef("a_rated", "额定直线加速度", "m/s²", 0.0,
                 "由加速度估算自动回填。", computed=True),
        ParamDef("a_max", "最大直线加速度", "m/s²", 0.0,
                 "由加速度估算自动回填。", computed=True),
        ParamDef("life_actual", "标准寿命（往复一次计一次）", "次", 0.0,
                 "电缸标准寿命 = 丝杠副寿命与两端轴承寿命换算循环次数中的最小值；往复一次计一次。自动回填。",
                 computed=True),
    ]
    motor = [
        ParamDef("U", "额定电压", "", "AC220V",
                 "电机额定供电电压（如 AC220V / AC380V），计算功率时自动提取其中的电压数值。", kind="text"),
        ParamDef("P_mode", "额定功率来源", "", "manual",
                 "手动填写：直接输入额定输出功率（兼容旧项目）；"
                 "由额定电流计算：按所选公式自动计算额定功率。",
                 kind="choice", choices=[("手动填写", "manual"), ("由额定电流计算", "calc")]),
        ParamDef("Pmotor", "额定输出功率", "W", 400.0,
                 "手动填写模式下使用：电机额定输出功率。",
                 mode_group="P_mode", mode_value="manual"),
        ParamDef("P_formula", "功率计算方式", "", "single",
                 "由额定电流计算功率时选择：单相 P=U×I×cosφ；三相 P=√3×U×I×cosφ；视在功率 P=U×I。",
                 kind="choice",
                 choices=[("单相 P=U×I×cosφ", "single"),
                          ("三相 P=√3×U×I×cosφ", "three"),
                          ("视在功率 P=U×I", "apparent")],
                 mode_group="P_mode", mode_value="calc"),
        ParamDef("I_rated", "额定电流", "A", 2.0,
                 "由额定电流计算模式使用：电机额定电流。",
                 mode_group="P_mode", mode_value="calc"),
        ParamDef("PF", "功率因数 cosφ", "", 0.85,
                 "单相/三相功率计算使用；视在功率模式忽略此项。",
                 mode_group="P_mode", mode_value="calc",
                 visible_when={"P_formula": ("single", "three")}),
        ParamDef("Pmotor_calc", "额定输出功率（计算）", "W", 0.0,
                 "按额定电压、额定电流与所选公式自动计算；切换回手动填写可自行输入功率。",
                 computed=True, mode_group="P_mode", mode_value="calc"),
        ParamDef("n_rated", "额定转速", "rpm", 3000.0, "电机额定转速。"),
        ParamDef("n_max", "最高转速", "rpm", 5000.0, "电机允许最高转速。"),
        ParamDef("M_rated", "额定转矩", "N·m", 1.27,
                 "电机额定输出转矩，可按 M≈9550×P(kW)/n 估算后填写。"),
        ParamDef("M_max", "最大转矩", "N·m", 3.81, "电机峰值转矩，用于极限推力与最大加速度。"),
    ]
    _brg_cats = [(v["name"], k) for k, v in bearings.categories().items()]
    # 纯轴向/纯径向类别使用 P=Fa / P=Fr，当量载荷与静载荷系数不参与计算
    _coef_cats = [k for k in bearings.categories()
                  if not (bearings.is_axial_only(k) or bearings.is_radial_only(k))]
    brg = [
        ParamDef("brg_mode", "固定端轴承来源", "", "std",
                 "国标型号：从国标轴承库选择型号，型号只读、参数由选型结果决定；"
                 "非标型号：自定义型号名称与额定载荷、当量载荷系数、寿命与多联指数。",
                 kind="choice", choices=[("国标型号", "std"), ("非标型号", "custom")]),
        # ---- 国标：类别 + 只读型号（下拉滚轮浏览）
        ParamDef("brg_category", "固定端轴承类别", "", "deep_groove",
                 "决定当量载荷公式形态（国标型号按库、非标型号按自定义系数）。", kind="choice",
                 choices=_brg_cats),
        ParamDef("brg_model", "固定端轴承型号", "", "6205",
                 "国标尺寸系列型号；型号由选型结果决定、只读锁定，可用鼠标滚轮上下浏览选择；"
                 "额定载荷等参数自动引用。", kind="choice",
                 visible_when={"brg_mode": ["std"]}),
        ParamDef("brg_count", "固定端联数 i", "", 1,
                 "成对/多联安装数量，额定动载荷按 i^0.7（球）或 i^(7/9)（滚子）修正。", kind="int"),
        # ---- 非标：型号文本 + 参与计算的载荷/系数/指数（尺寸与接触角不参与计算，已移除）
        ParamDef("brg_custom_model", "固定端型号（非标）", "", "非标定制",
                 "非标型号名称，可直接输入（如厂家定制型号）。", kind="text",
                 visible_when={"brg_mode": ["custom"]}),
        ParamDef("brg_Cr", "额定动载荷 Cr（非标）", "N", 10000.0,
                 "非标轴承基本额定动载荷。", visible_when={"brg_mode": ["custom"]}),
        ParamDef("brg_C0r", "额定静载荷 C0r（非标）", "N", 10000.0,
                 "非标轴承基本额定静载荷。", visible_when={"brg_mode": ["custom"]}),
        ParamDef("brg_X0", "静载荷系数 X0（非标）", "", 0.6,
                 "非标当量静载荷系数 X0；纯轴向/纯径向类别不适用。",
                 visible_when={"brg_mode": ["custom"], "brg_category": _coef_cats}),
        ParamDef("brg_Y0", "静载荷系数 Y0（非标）", "", 0.5,
                 "非标当量静载荷系数 Y0；纯轴向/纯径向类别不适用。",
                 visible_when={"brg_mode": ["custom"], "brg_category": _coef_cats}),
        ParamDef("brg_e", "判断系数 e（非标）", "", 0.26,
                 "非标 Fa/Fr 判断系数 e；纯轴向/纯径向类别不适用。",
                 visible_when={"brg_mode": ["custom"], "brg_category": _coef_cats}),
        ParamDef("brg_X", "动载荷系数 X（非标）", "", 0.56,
                 "非标当量动载荷系数 X；纯轴向/纯径向类别不适用。",
                 visible_when={"brg_mode": ["custom"], "brg_category": _coef_cats}),
        ParamDef("brg_Y", "动载荷系数 Y（非标）", "", 1.6,
                 "非标当量动载荷系数 Y；纯轴向/纯径向类别不适用。",
                 visible_when={"brg_mode": ["custom"], "brg_category": _coef_cats}),
        ParamDef("brg_life_exp", "寿命指数 ε（非标）", "", 3.0,
                 "非标轴承寿命指数，球轴承取 3、滚子取 10/3。", visible_when={"brg_mode": ["custom"]}),
        ParamDef("brg_row_exp", "多联指数（非标）", "", 0.7,
                 "非标多联修正指数，球 0.7、滚子 7/9。", visible_when={"brg_mode": ["custom"]}),

        ParamDef("brg_free_mode", "游动端轴承来源", "", "std",
                 "国标型号或自定义非标型号，可与固定端独立设置。",
                 kind="choice", choices=[("国标型号", "std"), ("非标型号", "custom")]),
        # ---- 游动端国标
        ParamDef("brg_free_category", "游动端轴承类别", "", "deep_groove",
                 "游动端可与固定端选择不同类别，决定当量载荷公式形态。", kind="choice",
                 choices=_brg_cats),
        ParamDef("brg_free_model", "游动端轴承型号", "", "6205",
                 "游动端型号只读锁定，可用滚轮浏览选择。", kind="choice",
                 visible_when={"brg_free_mode": ["std"]}),
        ParamDef("brg_free_count", "游动端联数 i", "", 1,
                 "游动端成对/多联安装数量。", kind="int"),
        # ---- 游动端非标
        ParamDef("brg_free_custom_model", "游动端型号（非标）", "", "非标定制",
                 "游动端非标型号名称，可直接输入。", kind="text",
                 visible_when={"brg_free_mode": ["custom"]}),
        ParamDef("brg_free_Cr", "额定动载荷 Cr（游动端非标）", "N", 10000.0,
                 "游动端非标额定动载荷。", visible_when={"brg_free_mode": ["custom"]}),
        ParamDef("brg_free_C0r", "额定静载荷 C0r（游动端非标）", "N", 10000.0,
                 "游动端非标额定静载荷。", visible_when={"brg_free_mode": ["custom"]}),
        ParamDef("brg_free_X0", "静载荷系数 X0（游动端非标）", "", 0.6,
                 "游动端非标静载荷系数 X0；纯轴向/纯径向类别不适用。",
                 visible_when={"brg_free_mode": ["custom"], "brg_free_category": _coef_cats}),
        ParamDef("brg_free_Y0", "静载荷系数 Y0（游动端非标）", "", 0.5,
                 "游动端非标静载荷系数 Y0；纯轴向/纯径向类别不适用。",
                 visible_when={"brg_free_mode": ["custom"], "brg_free_category": _coef_cats}),
        ParamDef("brg_free_e", "判断系数 e（游动端非标）", "", 0.26,
                 "游动端非标判断系数 e；纯轴向/纯径向类别不适用。",
                 visible_when={"brg_free_mode": ["custom"], "brg_free_category": _coef_cats}),
        ParamDef("brg_free_X", "动载荷系数 X（游动端非标）", "", 0.56,
                 "游动端非标动载荷系数 X；纯轴向/纯径向类别不适用。",
                 visible_when={"brg_free_mode": ["custom"], "brg_free_category": _coef_cats}),
        ParamDef("brg_free_Y", "动载荷系数 Y（游动端非标）", "", 1.6,
                 "游动端非标动载荷系数 Y；纯轴向/纯径向类别不适用。",
                 visible_when={"brg_free_mode": ["custom"], "brg_free_category": _coef_cats}),
        ParamDef("brg_free_life_exp", "寿命指数 ε（游动端非标）", "", 3.0,
                 "游动端非标寿命指数。", visible_when={"brg_free_mode": ["custom"]}),
        ParamDef("brg_free_row_exp", "多联指数（游动端非标）", "", 0.7,
                 "游动端非标多联修正指数。", visible_when={"brg_free_mode": ["custom"]}),
        ParamDef("journal", "固定端轴颈直径", "mm", 25.0, "用于轴承内径匹配参考。"),
        ParamDef("K", "载荷系数", "", 1.2, "平稳运行、轻微冲击载荷取 1.2。"),
        ParamDef("S0", "静强度安全系数（常规）", "", 2.0, "常规载荷下轴承静强度安全系数。"),
        ParamDef("S0_max", "静强度安全系数（极限）", "", 1.5, "极限载荷下静强度安全系数。"),
        ParamDef("Fr_mode", "径向力需求", "", "yes",
                 "有径向力需求：填写轴承径向载荷 Fr；无径向需求：隐藏 Fr 与计算区径向输入，计算按 Fr=0。",
                 kind="choice", choices=[("有径向力需求", "yes"), ("无径向需求", "none")]),
        ParamDef("Fr", "轴承径向载荷", "N", 0.0,
                 "有径向力需求时填写；电缸主要受轴向力时取 0。",
                 mode_group="Fr_mode", mode_value="yes"),
        ParamDef("Fa_free", "游动端轴向载荷", "N", 0.0,
                 "游动端通常不承担轴向力（轴向力由固定端承担），取 0；如有请手动填写。"),
    ]
    inertia = [
        ParamDef("round_mode", "中间值修约方式", "", "doc",
                 "工程修约：转矩保留2位小数、惯量3位有效数字、寿命4位有效数字后再代入下一步；"
                 "全精度模式：中间值不舍入。", kind="choice",
                 choices=[("工程修约（推荐）", "doc"), ("全精度", "full")]),
        ParamDef("g", "重力加速度 g（手动填写）", "m/s²", 9.8,
                 "需手动填写：一般取 9.8 或 9.81，按当地重力加速度填写。"),
        ParamDef("J_mode", "转动惯量获取方式", "", "formula",
                 "公式计算（实心/空心圆柱 + 转子 + 联轴器，默认）或手动输入实测值（如 CAD 质量属性）。",
                 kind="choice",
                 choices=[("公式计算", "formula"), ("手动输入实测值", "manual")]),
        ParamDef("J_rot_manual", "转动惯量（手动实测）", "kg·mm²", 0.0,
                 "手动模式使用：实测转动惯量（如 CAD 质量属性-惯性张量-Lxx），单位 kg·mm²。",
                 mode_group="J_mode", mode_value="manual"),
        ParamDef("J_formula_type", "惯量公式类型", "", "solid",
                 "公式计算时选择：实心圆柱 ρπLd⁴/32；空心圆柱 ρπL(d⁴-d内⁴)/32。", kind="choice",
                 choices=[("实心圆柱", "solid"), ("空心圆柱", "hollow")],
                 mode_group="J_mode", mode_value="formula"),
        ParamDef("rho", "丝杠材料密度", "kg/m³", 7850.0, "轴承钢/合金钢密度。",
                 mode_group="J_mode", mode_value="formula"),
        ParamDef("L_screw", "丝杠旋转部分长度", "mm", 200.0, "公式计算惯量时的丝杠长度。",
                 mode_group="J_mode", mode_value="formula"),
        ParamDef("d_inner", "丝杠内径（空心）", "mm", 0.0, "空心丝杠内径；实心填 0。",
                 visible_when={"J_formula_type": ("hollow",)},
                 mode_group="J_mode", mode_value="formula"),
        ParamDef("J_motor", "电机转子惯量", "kg·mm²", 0.0, "查电机样册，公式计算时叠加。",
                 mode_group="J_mode", mode_value="formula"),
        ParamDef("J_coupling", "联轴器惯量", "kg·mm²", 0.0, "查联轴器样册，公式计算时叠加。",
                 mode_group="J_mode", mode_value="formula"),
    ]
    groups = [("机械参数", mech), ("丝杆副参数", screw_params),
              ("电机电气参数", motor), ("轴承配置", brg)]
    if extra_groups:
        groups.extend(extra_groups)
    groups.append(("惯量与常数", inertia))
    return groups


def prs_screw_params(eta_default=80.0) -> list:
    return [
        ParamDef("d0", "丝杆中径", "mm", 16.0, "行星滚柱丝杠副公称中径。"),
        ParamDef("Ps", "丝杆导程", "mm", 5.0, "丝杠每转直线位移。"),
        ParamDef("Ca", "丝杠副额定动载荷", "kN", 20.0, "基本额定动载荷（10⁶r 寿命基准）。"),
        ParamDef("C0a", "丝杠副额定静载荷", "kN", 40.0, "基本额定静载荷，用于静强度校核。"),
        ParamDef("eta", "机械效率", "%", eta_default, "丝杠副传动效率，按结构型式与厂家样册填写。"),
        ParamDef("Mz", "摩擦转矩", "N·m", 0.1, "丝杠副空载摩擦转矩。"),
        ParamDef("gap", "轴向间隙（可调整）", "mm", 0.02, "反向间隙，影响定位精度。"),
        ParamDef("Lscrew_rated", "额定寿命基准", "10⁶r", 1.0, "额定动载荷对应 10⁶ 转。"),
    ]


# ================================================================ 推力
def thrust_section(num="2.1", eta_ref="p:eta", eta_conv=0.01, eta_unit="%") -> SectionDef:
    step = StepDef(
        id="thrust", title="电缸额定推力",
        desc="由电机额定输出转矩、丝杠导程、机械效率、摩擦转矩，计算电缸额定推力。",
        inputs=[
            InputDef("M_rated", "电机额定转矩", "N·m", "p:M_rated", "电机额定输出转矩。"),
            InputDef("Mz", "摩擦转矩", "N·m", "p:Mz", "丝杠副摩擦转矩。"),
            InputDef("eta", "机械效率", eta_unit, eta_ref, "传动效率（代入公式时化为小数）。",
                     conv=eta_conv, conv_note="%" if eta_unit == "%" else ""),
            InputDef("Ps", "丝杆导程", "mm", "p:Ps", "导程，代入公式化为 m。",
                     conv=0.001, conv_note="mm→m"),
        ],
        out_sym=S("F", "额定"), out_unit="N",
        formula=F(R(P(R(S("M", "额定", key="M_rated"), O("−"), S("M", "z", key="Mz"))),
                    O("×"), N("2π"), O("×"), S("η", key="eta")),
                  S("P", "s", key="Ps")),
        calc=lambda v, e: (v["M_rated"] - v["Mz"]) * 2 * PI * v["eta"] / v["Ps"],
        note="电机转矩扣除摩擦后经丝杠副转换为直线推力：F = (M_额定−M_z)·2πη/Ps。",
        check_source="选型参数「额定推力 F_design」；电机额定转矩 M_rated、丝杠导程 Ps、机械效率 eta、摩擦转矩 Mz。",

        check=lambda val, v, e: (
            val >= e.project.params.get("F_design", 0),
            f"{'满足' if val >= e.project.params.get('F_design', 0) else '不满足'}设计推力要求："
            f"F_额定 = {val:.4g} N {'≥' if val >= e.project.params.get('F_design', 0) else '<'} "
            f"F_设计 = {e.project.params.get('F_design', 0):.4g} N"),
    )
    return SectionDef("thrust", "电缸推力校核",
                      "电机额定输出转矩，丝杠导程，机械效率，摩擦转矩，计算电缸额定推力。", [step])


# ================================================================ 寿命
def life_section(num="2.2") -> SectionDef:
    life = StepDef(
        id="life_screw", title="丝杠副寿命 L10",
        desc="使用丝杆副基本额定动载荷校核电缸寿命。考虑加载时电缸平稳运行、轻微冲击载荷，取载荷系数 K。",
        inputs=[
            InputDef("Ca", "丝杠副额定动载荷", "kN", "p:Ca", "基本额定动载荷。"),
            InputDef("K", "载荷系数", "", "p:K", "轻微冲击取 1.2。"),
            InputDef("Favg", "平均负载", "N", "p:F_design",
                     "电缸主要受轴向力、径向力忽略；平稳运行忽略传动件自重时，平均负载取设计推力。",
                     conv=0.001, conv_note="N→kN"),
        ],
        out_sym=S("L", "10电缸"), out_unit="10⁶r",
        formula=Sup(P(F(S("C", "a", key="Ca"),
                        R(S("K", key="K"), S("F", "avg", key="Favg")))), "3"),
        calc=lambda v, e: (v["Ca"] / (v["K"] * v["Favg"])) ** 3,
        note="滚动丝杠副基本额定寿命 L10 = (C/(K·F_avg))³，单位 10⁶ 转。",
    )
    cycles = StepDef(
        id="cycles_screw", title="丝杠寿命换算（次循环）",
        desc="按导程与往返行程（2×行程）把丝杠副转数寿命换算为直线往返循环次数（往复一次计一次）。",
        inputs=[
            InputDef("L10", "丝杠副寿命", "10⁶r", "s:life_screw", "上一步计算的丝杠副 L10。"),
            InputDef("Ps", "丝杆导程", "mm", "p:Ps", "每转直线位移。"),
            InputDef("S", "行程", "mm", "p:S", "单程行程；往返一次运行距离 2S。"),
        ],
        out_sym=S("N", "丝杠寿命"), out_unit="次循环",
        formula=F(R(S("L", "10电缸", key="L10"), O("×"), N("10⁶"), O("×"), S("P", "s", key="Ps")),
                  R(N("2"), O("×"), S("S", key="S"))),
        calc=lambda v, e: v["L10"] * 1e6 * v["Ps"] / (2 * v["S"]),
        note="寿命(次) = L10×10⁶×导程/(2×行程)；往复一次计一次。",
        check_source="选型参数「额定寿命 N_target」；丝杠副额定动载荷 Ca、载荷系数 K、设计推力 F_design。",

        check=lambda val, v, e: (
            val >= e.project.params.get("N_target", 0),
            f"{'满足' if val >= e.project.params.get('N_target', 0) else '不满足'}目标寿命："
            f"{val:.4g} 次 {'≥' if val >= e.project.params.get('N_target', 0) else '<'} "
            f"目标 {e.project.params.get('N_target', 0):.4g} 次"),
    )
    return SectionDef("life", "电缸寿命校核",
                      "使用丝杆副基本额定动载荷校核电缸寿命，考虑载荷系数与平均负载。", [life, cycles])


# ================================================================ 静强度
def static_section(num="2.3", eta_ref="p:eta", eta_conv=0.01, eta_unit="%",
                   limit_ref="p:C0a") -> SectionDef:
    def _check(val, v, e):
        lim = e.project.params.get(limit_ref.split(":", 1)[1]) if limit_ref else None
        if lim is None:
            return None, f"F_m = {val:.4g} kN，供后续强度与轴承极限校核使用。"
        ok = val <= lim
        return ok, (f"F_m = {val:.4g} kN {'≤' if ok else '>'} 额定静载荷 {lim:.4g} kN，"
                    f"{'满足要求' if ok else '不满足要求'}")

    step = StepDef(
        id="static_screw", title="极限负载轴向力",
        desc="丝杆在极限负载（电机最大转矩）下的轴向力，与额定静载荷比较。",
        inputs=[
            InputDef("M_max", "电机最大转矩", "N·m", "p:M_max", "电机峰值转矩。"),
            InputDef("Mz", "摩擦转矩", "N·m", "p:Mz", "丝杠副摩擦转矩。"),
            InputDef("eta", "机械效率", eta_unit, eta_ref, "传动效率。",
                     conv=eta_conv, conv_note="%" if eta_unit == "%" else ""),
            InputDef("Ps", "丝杆导程", "mm", "p:Ps", "导程，代入公式化为 m。",
                     conv=0.001, conv_note="mm→m"),
        ],
        out_sym=S("F", "m"), out_unit="kN",
        formula=F(R(P(R(S("M", "最大", key="M_max"), O("−"), S("M", "z", key="Mz"))),
                    O("×"), N("2π"), O("×"), S("η", key="eta")),
                  S("P", "s", key="Ps")),
        calc=lambda v, e: (v["M_max"] - v["Mz"]) * 2 * PI * v["eta"] / v["Ps"] / 1000.0,
        note="F_m = (M_最大−M_z)·2πη/Ps，结果化为 kN 与额定静载荷比较。",
        check_source="选型参数「静强度安全系数 S0」；丝杠副额定静载荷 C0a、载荷系数 K、设计推力 F_design。",

        check=_check,
    )
    return SectionDef("static", "丝杆静强度校核",
                      "丝杆在极限负载下的轴向力，满足要求。", [step])


# ================================================================ 轴承（固定端/游动端）
def _end_steps(prefix: str, ns: str, cat_key: str, model: str, count_ref: str,
               fa_ref: str, fa_val: float, end_name: str, params: dict,
               with_max: bool) -> list:
    """一端轴承的完整校核步骤：动载荷修正→当量动载荷→寿命→循环换算→静强度。"""
    end = "brg_free" if ns == "bf" else "brg"
    fields = bearings.bearing_fields_for(params, end)  # 国标/非标统一字段
    cat = bearings.categories().get(cat_key, {})
    row_exp = fields.get("row_exp", cat.get("row_exp", 0.7))
    life_exp = fields.get("life_exp", cat.get("life_exp", 3.0))
    row_txt = ("0.7" if abs(row_exp - 0.7) < 1e-6 else
               "7/9" if abs(row_exp - 7/9) < 1e-3 else f"{row_exp:g}")
    exp_txt = ("3" if abs(life_exp - 3) < 1e-6 else
               "10/3" if abs(life_exp - 10/3) < 1e-3 else f"{life_exp:g}")
    Fr = params.get("Fr", 0.0)
    is_custom = params.get(f"{end}_mode") == "custom"
    # 额定载荷引用：国标取库字段 b:Cr / bf:Cr，非标取选型参数 p:brg_Cr 等
    cr_ref = f"p:{end}_Cr" if is_custom else ns + ":Cr"
    c0r_ref = f"p:{end}_C0r" if is_custom else ns + ":C0r"
    x0_ref = f"p:{end}_X0" if is_custom else ns + ":X0"
    y0_ref = f"p:{end}_Y0" if is_custom else ns + ":Y0"
    x_ref = f"p:{end}_X" if is_custom else ns + ":X"
    y_ref = f"p:{end}_Y" if is_custom else ns + ":Y"

    steps = [StepDef(
        id=prefix + "C", title=f"{end_name}额定动载荷修正",
        desc=f"{end_name}选用 {model}（{cat.get('name', '')}），按安装联数修正额定动载荷。",
        inputs=[
            InputDef("i", "安装联数", "", count_ref, "成对/多联安装数量。"),
            InputDef("C1", "单套额定动载荷", "N", cr_ref,
                     "国标取轴承库额定载荷；非标取自定义输入值。可手动覆盖。",
                     conv=0.001, conv_note="N→kN"),
        ],
        out_sym=S("C", "轴承"), out_unit="kN",
        formula=R(Sup(S("i", key="i"), row_txt), O("×"), S("C", "单", key="C1")),
        calc=lambda v, e: v["i"] ** row_exp * v["C1"],
        note=f"多联修正：球轴承 i^0.7、滚子轴承 i^(7/9)，当前类别取 i^{row_txt}。",
    )]

    # ---- 当量动载荷（按类别自动切换公式）
    if bearings.is_axial_only(cat_key):
        p_inputs = [InputDef("Fa", "轴向载荷", "N", fa_ref, "推力轴承仅承受轴向载荷。")]
        p_formula = S("F", "a", key="Fa")
        p_calc = lambda v, e: v["Fa"]
        p_note = cat.get("dynamic_note", "") + " 仅承受轴向载荷，不宜作游动端。"
    elif bearings.is_radial_only(cat_key):
        p_inputs = [InputDef("Fr", "径向载荷", "N", "p:Fr", "圆柱滚子/滚针仅承受径向载荷。", visible_when={"Fr_mode": ["yes"]})]
        p_formula = S("F", "r", key="Fr")
        p_calc = lambda v, e: v["Fr"]
        p_note = cat.get("dynamic_note", "") + " 轴向载荷由其它轴承承担。"
    elif Fr <= 1e-9 and cat_key == "deep_groove":
        p_inputs = [InputDef("Fa", "轴向载荷", "N", fa_ref,
                             "径向力忽略时深沟球轴承当量动载荷取轴向力。")]
        p_formula = S("F", "a", key="Fa")
        p_calc = lambda v, e: v["Fa"]
        p_note = "深沟球轴承纯轴向（Fr≈0）：P = Fa。"
    else:
        ratio = (fa_val / Fr) if Fr > 1e-9 else float("inf")
        e_val = fields.get("e", 0.26)
        if Fr > 1e-9 and ratio <= e_val:
            p_inputs = [InputDef("Fr", "径向载荷", "N", "p:Fr", "Fa/Fr ≤ e，P = Fr。", visible_when={"Fr_mode": ["yes"]})]
            p_formula = S("F", "r", key="Fr")
            p_calc = lambda v, e: v["Fr"]
            p_note = cat.get("dynamic_note", "")
        elif Fr <= 1e-9:
            p_inputs = [
                InputDef("Y", "动载荷系数 Y", "", y_ref, "按轴承类型/接触角查表（非标取自定义值），可手动覆盖。"),
                InputDef("Fa", "轴向载荷", "N", fa_ref, "纯轴向时 X·Fr 项为 0。"),
            ]
            p_formula = R(S("Y", key="Y"), S("F", "a", key="Fa"))
            p_calc = lambda v, e: v["Y"] * v["Fa"]
            p_note = cat.get("dynamic_note", "") + " 当前 Fr≈0，退化为 P = Y·Fa。"
        else:
            xcoef = 0.4 if cat_key == "tapered" else None
            p_inputs = [
                InputDef("Fr", "径向载荷", "N", "p:Fr", "径向载荷。",
                             visible_when={"Fr_mode": ["yes"]}),
                InputDef("Fa", "轴向载荷", "N", fa_ref, "轴向载荷。"),
                InputDef("Y", "动载荷系数 Y", "", y_ref, "按轴承类型查表（非标取自定义值），可手动覆盖。"),
            ]
            if xcoef is None:
                p_inputs.insert(0, InputDef("X", "动载荷系数 X", "", x_ref,
                                            "按接触角查表（非标取自定义值），可手动覆盖。"))
                p_formula = R(S("X", key="X"), S("F", "r", key="Fr"), O("+"),
                              S("Y", key="Y"), S("F", "a", key="Fa"))
                p_calc = lambda v, e: v["X"] * v["Fr"] + v["Y"] * v["Fa"]
            else:
                p_formula = R(N("0.4"), S("F", "r", key="Fr"), O("+"),
                              S("Y", key="Y"), S("F", "a", key="Fa"))
                p_calc = lambda v, e: 0.4 * v["Fr"] + v["Y"] * v["Fa"]
            p_note = cat.get("dynamic_note", "")
    steps.append(StepDef(
        id=prefix + "P", title=f"{end_name}当量动载荷 P",
        desc="按所选轴承类别自动切换当量动载荷公式。",
        inputs=p_inputs, out_sym=S("P", "轴承"), out_unit="N",
        formula=p_formula, calc=p_calc, note=p_note,
    ))

    steps.append(StepDef(
        id=prefix + "life", title=f"{end_name}轴承寿命 L10",
        desc="按修正后的轴承额定动载荷与当量动载荷计算轴承寿命；当量载荷为 0 时本步不适用。",
        inputs=[
            InputDef("Cb", "轴承额定动载荷", "kN", "s:" + prefix + "C", "修正后的轴承动载荷。"),
            InputDef("K", "载荷系数", "", "p:K", "轻微冲击取 1.2。"),
            InputDef("P", "当量动载荷", "N", "s:" + prefix + "P", "上一步当量动载荷。",
                     conv=0.001, conv_note="N→kN"),
        ],
        out_sym=S("L", "10轴承"), out_unit="10⁶r",
        formula=Sup(P(F(S("C", "轴承", key="Cb"),
                        R(S("K", key="K"), S("P", key="P")))), exp_txt),
        calc=lambda v, e: (None if v["P"] <= 1e-12 or v["Cb"] <= 1e-12
                           else (v["Cb"] / (v["K"] * v["P"])) ** life_exp),
        note=f"寿命指数：球轴承 3、滚子轴承 10/3，当前类别取 {exp_txt}。",
    ))
    steps.append(StepDef(
        id=prefix + "cycles", title=f"{end_name}轴承寿命换算（次循环）",
        desc="按导程与往返行程把该端轴承转数寿命换算为直线往返循环次数（往复一次计一次）。",
        inputs=[
            InputDef("L10", "轴承寿命", "10⁶r", "s:" + prefix + "life", "轴承 L10。"),
            InputDef("Ps", "丝杆导程", "mm", "p:Ps", "每转直线位移。"),
            InputDef("S", "行程", "mm", "p:S", "单程行程；往返一次 2S。"),
        ],
        out_sym=S("N", f"{end_name}轴承寿命"), out_unit="次循环",
        formula=F(R(S("L", "10轴承", key="L10"), O("×"), N("10⁶"), O("×"), S("P", "s", key="Ps")),
                  R(N("2"), O("×"), S("S", key="S"))),
        calc=lambda v, e: (None if e.results.get(prefix + "life") is None
                           or e.results[prefix + "life"].value is None
                           else v["L10"] * 1e6 * v["Ps"] / (2 * v["S"])),
        note="电缸标准寿命取丝杠副与两端轴承寿命换算循环次数中的最小值。",
        check_source="寿命阈值来源：选型参数「目标寿命 N_target」；循环次数由轴承样册 Cr/C0r "
                     "算出的 L10、丝杠导程 Ps 与行程 S 形成，轴承型号/载荷变化即自动重算。",
        check=lambda val, v, e: (
            val >= e.project.params.get("N_target", 0),
            f"{'满足' if val >= e.project.params.get('N_target', 0) else '不满足'}目标寿命 "
            f"{e.project.params.get('N_target', 0):.4g} 次"),
    ))

    # ---- 静强度（常规 / 极限）
    def static_inputs(fa_ref_, s0_ref, fa_conv=1.0, fa_note=""):
        if bearings.is_axial_only(cat_key):
            return [InputDef("Fa", "轴向载荷", "N", fa_ref_, "推力轴承 P0 = Fa。",
                             conv=fa_conv, conv_note=fa_note),
                    InputDef("C0", "额定静载荷", "N", c0r_ref, "国标取样册 C0r；非标取自定义值。可手动覆盖。"),
                    InputDef("S0", "静强度安全系数", "", s0_ref, "常规 2 / 极限 1.5。")]
        if bearings.is_radial_only(cat_key):
            return [InputDef("Fr", "径向载荷", "N", "p:Fr", "圆柱滚子/滚针仅承受径向载荷。", visible_when={"Fr_mode": ["yes"]}),
                    InputDef("C0", "额定静载荷", "N", c0r_ref, "国标取样册 C0r；非标取自定义值。可手动覆盖。"),
                    InputDef("S0", "静强度安全系数", "", s0_ref, "常规 2 / 极限 1.5。")]
        return [
            InputDef("X0", "静载荷系数 X0", "", x0_ref, "深沟球 0.6；角接触/圆锥 0.5；非标取自定义值。"),
            InputDef("Y0", "静载荷系数 Y0", "", y0_ref, "深沟球 0.5；角接触 15° 0.46、25° 0.38；非标取自定义值。"),
            InputDef("Fr", "径向载荷", "N", "p:Fr", "电缸径向力忽略时取 0。",
                     visible_when={"Fr_mode": ["yes"]}),
            InputDef("Fa", "轴向载荷", "N", fa_ref_, "常规取设计推力，极限取 F_m。",
                     conv=fa_conv, conv_note=fa_note),
            InputDef("C0", "额定静载荷", "N", c0r_ref, "国标取样册 C0r；非标取自定义值。可手动覆盖。"),
            InputDef("S0", "静强度安全系数", "", s0_ref, "常规 2 / 极限 1.5。"),
        ]

    if bearings.is_axial_only(cat_key):
        s_formula = S("F", "a", key="Fa")
        s_calc = lambda v, e: v["Fa"]
    elif bearings.is_radial_only(cat_key):
        s_formula = S("F", "r", key="Fr")
        s_calc = lambda v, e: v["Fr"]
    else:
        s_formula = R(S("X", "0", key="X0"), S("F", "r", key="Fr"), O("+"),
                      S("Y", "0", key="Y0"), S("F", "a", key="Fa"))
        s_calc = lambda v, e: max(v["X0"] * v["Fr"] + v["Y0"] * v["Fa"], v["Fr"])

    def s_check(val, v, e):
        limit = v["C0"] / v["S0"]
        ok = val <= limit
        return ok, (f"P0 = {val:.4g} N {'≤' if ok else '>'} C0/S0 = "
                    f"{v['C0']:.4g}/{v['S0']:.4g} = {limit:.4g} N，{'满足' if ok else '不满足'}静强度要求")

    steps.append(StepDef(
        id=prefix + "static", title=f"{end_name}静强度校核（常规载荷）",
        desc="参照所选轴承类型校核静强度，常规载荷取该端轴向载荷。",
        inputs=static_inputs(fa_ref, "p:S0"),
        out_sym=S("P", "0"), out_unit="N",
        formula=s_formula, calc=s_calc,
        note=cat.get("static_note", "") + " P0 = max(X0·Fr + Y0·Fa, Fr)。",
        check_source="静强度阈值来源：轴承样册额定静载荷 C0r（国标按型号查库、非标取自定义值）"
                     " ÷ 选型参数「静强度安全系数 S0」；随轴承型号/类别联动。",
        check=s_check,
    ))
    if with_max:
        steps.append(StepDef(
            id=prefix + "static_max", title=f"{end_name}静强度校核（极限载荷）",
            desc="对于极限负载，轴向力取丝杆极限轴向力 F_m。",
            inputs=static_inputs("s:static_screw", "p:S0_max", 1000.0, "kN→N"),
            out_sym=S("P", "0max"), out_unit="N",
            formula=s_formula, calc=s_calc,
            note="极限载荷静强度校核，安全系数取 1.5。",
            check_source="极限静强度阈值来源：轴承样册额定静载荷 C0r ÷ 选型参数"
                         "「极限静强度安全系数 S0_max」；随轴承型号/类别联动。",
            check=s_check,
        ))
    # 游动端轴向载荷为 0 时，隐藏受其影响的计算步骤卡片（输入框始终保留）
    if end == "brg_free":
        for st in steps:
            if st.id in ("brgF_P", "brgF_life", "brgF_cycles", "brgF_static"):
                st.hide_when_zero = "Fa_free"
    return steps


def bearing_section(params: dict, num="2.4") -> SectionDef:
    fix_cat = params.get("brg_category", "deep_groove")
    free_cat = params.get("brg_free_category", "deep_groove")
    fix_model = params.get("brg_model", "")
    free_model = params.get("brg_free_model", "")
    steps = _end_steps("brg_", "b", fix_cat, fix_model, "p:brg_count",
                       "p:F_design", params.get("F_design", 0.0), "固定端", params, True)
    steps += _end_steps("brgF_", "bf", free_cat, free_model, "p:brg_free_count",
                        "p:Fa_free", params.get("Fa_free", 0.0), "游动端", params, False)
    fix_name = (params.get("brg_custom_model", "非标定制")
                if params.get("brg_mode") == "custom" else fix_model)
    free_name = (params.get("brg_free_custom_model", "非标定制")
                 if params.get("brg_free_mode") == "custom" else free_model)
    desc = (f"固定端轴颈 {params.get('journal', 25):g} mm，选用 {fix_name}"
            f"（{bearings.category_name(fix_cat)}）；游动端选用 {free_name}"
            f"（{bearings.category_name(free_cat)}）。两端类别独立选择、独立校核；"
            "轴向力主要由固定端承担，游动端轴向载荷默认 0（可手动填写）。"
            "国标型号的样册系数可在计算区切换手动输入覆盖；非标型号使用自定义参数。")
    return SectionDef("bearing", "轴承选型计算", desc, steps)


# ================================================================ 加速度
def accel_section(params: dict, num="2.5", eta_ref="p:eta", eta_conv=0.01,
                  eta_unit="%") -> SectionDef:
    steps = []
    steps.append(StepDef(
        id="M_load", title="负载转矩",
        desc="设计推力经丝杠副折算到电机轴的负载转矩，叠加摩擦转矩。",
        inputs=[
            InputDef("F", "设计推力", "N", "p:F_design", "电缸额定直线推力（设计推力）。"),
            InputDef("Ps", "丝杆导程", "mm", "p:Ps", "代入公式化为 m。", conv=0.001, conv_note="mm→m"),
            InputDef("eta", "机械效率", eta_unit, eta_ref, "传动效率。",
                     conv=eta_conv, conv_note="%" if eta_unit == "%" else ""),
            InputDef("Mz", "摩擦转矩", "N·m", "p:Mz", "丝杠副摩擦转矩。"),
        ],
        out_sym=S("M", "负载"), out_unit="N·m",
        formula=R(F(R(S("F", "额定", key="F"), S("P", "s", key="Ps")),
                    R(N("2π"), S("η", key="eta"))), O("+"), S("M", "z", key="Mz")),
        calc=lambda v, e: v["F"] * v["Ps"] / (2 * PI * v["eta"]) + v["Mz"],
        note="M_负载 = F·Ps/(2πη) + M_z。",
    ))
    steps.append(StepDef(
        id="J_move", title="移动惯量",
        desc="直线运动负载折算到电机轴的转动惯量，m = F/g。",
        inputs=[
            InputDef("F", "设计推力", "N", "p:F_design", "负载力，等效质量 m=F/g。"),
            InputDef("g", "重力加速度", "m/s²", "p:g", "手动填写，一般 9.8 或 9.81。"),
            InputDef("Ps", "丝杆导程", "mm", "p:Ps", "代入公式化为 m。", conv=0.001, conv_note="mm→m"),
        ],
        out_sym=S("J", "移"), out_unit="kg·m²",
        formula=R(F(S("F", "额定", key="F"), S("g", key="g")), O("×"),
                  Sup(P(F(S("P", "s", key="Ps"), N("2π"))), "2")),
        calc=lambda v, e: (v["F"] / v["g"]) * (v["Ps"] / (2 * PI)) ** 2,
        note="J_移 = m(Ps/2π)² = (F/g)(Ps/2π)²。",
    ))
    # 固定步骤结构：全部输入项都在，按 J_mode / J_formula_type 显隐。
    # 这样切换获取方式不会改变 structure_signature，界面只刷新行显隐而不重建页面。
    j_inputs = [
        InputDef("Jm", "转动惯量（实测）", "kg·mm²", "p:J_rot_manual",
                 "实测转动惯量，单位 kg·mm²。", conv=1e-6, conv_note="kg·mm²→kg·m²",
                 mode_group="J_mode", mode_value="manual"),
        InputDef("rho", "材料密度", "kg/m³", "p:rho", "钢材约 7850 kg/m³。",
                 mode_group="J_mode", mode_value="formula"),
        InputDef("L", "丝杠长度", "mm", "p:L_screw", "旋转部分长度。",
                 conv=0.001, conv_note="mm→m", mode_group="J_mode", mode_value="formula"),
        InputDef("d", "丝杠直径", "mm", "p:d0", "丝杠中径/外径。",
                 conv=0.001, conv_note="mm→m", mode_group="J_mode", mode_value="formula"),
        InputDef("di", "丝杠内径", "mm", "p:d_inner", "空心内径。",
                 conv=0.001, conv_note="mm→m", mode_group="J_mode", mode_value="formula",
                 visible_when={"J_formula_type": ("hollow",)}),
        InputDef("Jmotor", "电机转子惯量", "kg·mm²", "p:J_motor", "查电机样册。",
                 conv=1e-6, conv_note="kg·mm²→kg·m²", mode_group="J_mode", mode_value="formula"),
        InputDef("Jcoup", "联轴器惯量", "kg·mm²", "p:J_coupling", "查联轴器样册。",
                 conv=1e-6, conv_note="kg·mm²→kg·m²", mode_group="J_mode", mode_value="formula"),
    ]

    def j_calc(v, e):
        p = e.project.params
        if p.get("J_mode", "formula") == "manual":
            return v["Jm"]
        if p.get("J_formula_type", "solid") == "hollow":
            return v["rho"] * PI * v["L"] * (v["d"] ** 4 - v["di"] ** 4) / 32 + v["Jmotor"] + v["Jcoup"]
        return v["rho"] * PI * v["L"] * v["d"] ** 4 / 32 + v["Jmotor"] + v["Jcoup"]

    def j_formula_fn(p):
        if p.get("J_mode", "formula") == "manual":
            return S("J", "输入", key="Jm")
        if p.get("J_formula_type", "solid") == "hollow":
            return R(F(R(S("ρ", key="rho"), N("π"), S("L", key="L"),
                         P(R(Sup(S("d", key="d"), "4"), O("−"), Sup(S("d", "内", key="di"), "4")))),
                     N("32")), O("+"), S("J", "电机", key="Jmotor"), O("+"), S("J", "联", key="Jcoup"))
        return R(F(R(S("ρ", key="rho"), N("π"), S("L", key="L"),
                     Sup(S("d", key="d"), "4")), N("32")),
                 O("+"), S("J", "电机", key="Jmotor"), O("+"), S("J", "联", key="Jcoup"))

    def j_title_fn(p):
        if p.get("J_mode", "formula") == "manual":
            return "转动惯量（手动实测值）"
        return "转动惯量（公式计算）"

    j_formula = j_formula_fn(params)
    steps.append(StepDef(
        id="J_rot", title=j_title_fn(params),
        desc="手动实测值，或按实心/空心圆柱公式计算并叠加电机转子与联轴器惯量。",
        inputs=j_inputs,
        out_sym=S("J", "转"), out_unit="kg·m²",
        formula=j_formula, calc=j_calc,
        formula_fn=j_formula_fn, title_fn=j_title_fn,
        note="手动：J输入×10⁻⁶；公式实心：ρπLd⁴/32；空心：ρπL(d⁴−d内⁴)/32，均叠加转子与联轴器惯量。",
    ))
    steps.append(StepDef(
        id="alpha", title="额定电机角加速度",
        desc="计算负载为设计推力时，电机额定转矩驱动下的角加速度。",
        inputs=[
            InputDef("Mr", "电机额定转矩", "N·m", "p:M_rated", "额定转矩。"),
            InputDef("Ml", "负载转矩", "N·m", "s:M_load", "上一步负载转矩。"),
            InputDef("Jm", "移动惯量", "kg·m²", "s:J_move", "折算移动惯量。"),
            InputDef("Jr", "转动惯量", "kg·m²", "s:J_rot", "旋转件惯量。"),
        ],
        out_sym=S("α"), out_unit="rad/s²",
        formula=F(R(S("M", "额定", key="Mr"), O("−"), S("M", "负载", key="Ml")),
                  R(S("J", "移", key="Jm"), O("+"), S("J", "转", key="Jr"))),
        calc=lambda v, e: (v["Mr"] - v["Ml"]) / (v["Jm"] + v["Jr"]),
        check_source="额定转矩余量阈值来源：选型参数「额定转矩 M_rated」与负载转矩 M_load，"
                     "阈值常量 M_MARGIN_MIN 定义于 common.py（工程经验缺省，可按样册调整）。",
        check=lambda val, v, e: (
            v["Mr"] >= v["Ml"] * (1 + M_MARGIN_MIN),
            f"额定转矩余量 {(v['Mr'] / v['Ml'] - 1) * 100:.1f}%"
            f" {'≥' if v['Mr'] >= v['Ml'] * (1 + M_MARGIN_MIN) else '<'}"
            f" 要求 {M_MARGIN_MIN * 100:.0f}%"),
        note="α = (M_额定 − M_负载)/(J_移 + J_转)。",
    ))
    steps.append(StepDef(
        id="a_rated", title="额定直线加速度",
        desc="角加速度经导程换算为直线加速度。",
        inputs=[
            InputDef("Ps", "丝杆导程", "mm", "p:Ps", "代入公式化为 m。", conv=0.001, conv_note="mm→m"),
            InputDef("alpha", "电机角加速度", "rad/s²", "s:alpha", "额定角加速度。"),
        ],
        out_sym=S("a", "额定"), out_unit="m/s²",
        formula=R(F(S("P", "s", key="Ps"), N("2π")), O("×"), S("α", key="alpha")),
        calc=lambda v, e: v["Ps"] / (2 * PI) * v["alpha"],
        check_source="加速度能力边界：0 < a_rated ≤ ACCEL_LIMIT_G×g0（阈值常量见 common.py）；由 Ps/(2π)·α 形成，随导程与额定转矩联动。",

        check=lambda val, v, e: (
            0 < val <= ACCEL_LIMIT_G * G0,
            f"额定加速度 {val:.4g} m/s²"
            f" {'在' if 0 < val <= ACCEL_LIMIT_G * G0 else '不在'}"
            f" (0, {ACCEL_LIMIT_G:g}g={ACCEL_LIMIT_G * G0:.1f} m/s²] 能力区间；"
            + ("额定转矩不足以克服负载" if val <= 0 else "")),
        note="a = Ps/(2π)·α。结果自动回填选型参数表。",
    ))
    steps.append(StepDef(
        id="alpha_max", title="最大电机角加速度",
        desc="电机最大转矩驱动下的角加速度。",
        inputs=[
            InputDef("Mmax", "电机最大转矩", "N·m", "p:M_max", "峰值转矩。"),
            InputDef("Ml", "负载转矩", "N·m", "s:M_load", "负载转矩。"),
            InputDef("Jm", "移动惯量", "kg·m²", "s:J_move", "折算移动惯量。"),
            InputDef("Jr", "转动惯量", "kg·m²", "s:J_rot", "旋转件惯量。"),
        ],
        out_sym=S("α", "最大"), out_unit="rad/s²",
        formula=F(R(S("M", "最大", key="Mmax"), O("−"), S("M", "负载", key="Ml")),
                  R(S("J", "移", key="Jm"), O("+"), S("J", "转", key="Jr"))),
        calc=lambda v, e: (v["Mmax"] - v["Ml"]) / (v["Jm"] + v["Jr"]),
        check_source="选型参数「最大转矩 M_max」必须大于负载转矩 M_load，否则峰值工况无法驱动。",

        check=lambda val, v, e: (
            v["Mmax"] > v["Ml"],
            f"峰值转矩 {v['Mmax']:.3g} N·m {'>' if v['Mmax'] > v['Ml'] else '≤'}"
            f" 负载转矩 {v['Ml']:.3g} N·m"),
        note="α_max = (M_最大 − M_负载)/(J_移 + J_转)。",
    ))
    steps.append(StepDef(
        id="t_start", title="加速到额定转速时间",
        desc="以最大角加速度从静止加速到额定转速所需时间。",
        inputs=[
            InputDef("n", "额定转速", "rpm", "p:n_rated", "ω = 2πn/60。"),
            InputDef("amax", "最大角加速度", "rad/s²", "s:alpha_max", "上一步结果。"),
        ],
        out_sym=S("t", "启动"), out_unit="s",
        formula=F(R(N("2π"), S("n", key="n"), O("/"), N("60")), S("α", "最大", key="amax")),
        calc=lambda v, e: (2 * PI * v["n"] / 60) / v["amax"],
        check_source="启动时间工程区间 [T_START_MIN_S, T_START_MAX_S]（阈值常量见 common.py）；由额定转速与 α_max 形成。",

        check=lambda val, v, e: (
            T_START_MIN_S <= val <= T_START_MAX_S,
            f"启动时间 {val:.4g} s {'在' if T_START_MIN_S <= val <= T_START_MAX_S else '不在'}"
            f" [{T_START_MIN_S:g}, {T_START_MAX_S:g}] s 合理区间"
            + ("（过短，机械冲击大）" if val < T_START_MIN_S else
               "（过长，响应差）" if val > T_START_MAX_S else "")),
        note="t = ω/α_max，其中 ω = 2πn/60（如 3000rpm = 100π rad/s）。",
    ))
    steps.append(StepDef(
        id="a_max", title="最大直线加速度",
        desc="最大角加速度换算为最大直线加速度。",
        inputs=[
            InputDef("Ps", "丝杆导程", "mm", "p:Ps", "代入公式化为 m。", conv=0.001, conv_note="mm→m"),
            InputDef("amax", "最大角加速度", "rad/s²", "s:alpha_max", "最大角加速度。"),
        ],
        out_sym=S("a", "最大"), out_unit="m/s²",
        formula=R(F(S("P", "s", key="Ps"), N("2π")), O("×"), S("α", "最大", key="amax")),
        calc=lambda v, e: v["Ps"] / (2 * PI) * v["amax"],
        check_source="加速度能力边界：0 < a_max ≤ ACCEL_LIMIT_G×g0（阈值常量见 common.py）；随导程与最大转矩联动。",

        check=lambda val, v, e: (
            0 < val <= ACCEL_LIMIT_G * G0,
            f"最大加速度 {val:.4g} m/s² ({val / G0:.2f}g)"
            f" {'≤' if val <= ACCEL_LIMIT_G * G0 else '>'} 能力上限 {ACCEL_LIMIT_G:g}g"),
        note="a_max = Ps/(2π)·α_max。结果自动回填选型参数表。",
    ))
    return SectionDef("accel", "估算直线加速度",
                      "负载转矩、移动惯量、转动惯量，计算额定/最大角加速度与直线加速度。", steps)


# ================================================================ 回填映射
def _voltage_value(text) -> float:
    """从「AC220V」/「380V」等文本中提取电压数值。"""
    m = re.search(r"\d+(?:\.\d+)?", str(text or ""))
    return float(m.group(0)) if m else 0.0


def speed_computed(res, params) -> float | None:
    """由导程与额定转速计算直线运行速度（mm/s）。"""
    if params.get("v_mode", "manual") != "calc":
        return None
    ps = float(params.get("Ps", 0) or 0)
    n = float(params.get("n_rated", 0) or 0)
    return ps * n / 60.0


def motor_power_computed(res, params) -> float | None:
    """由额定电流计算功率：单相 U·I·cosφ / 三相 √3·U·I·cosφ / 视在 U·I。"""
    if params.get("P_mode", "manual") != "calc":
        return None
    u = _voltage_value(params.get("U", "AC220V"))
    i = float(params.get("I_rated", 0) or 0)
    pf = float(params.get("PF", 0.85) or 0.85)
    kind = params.get("P_formula", "single")
    if kind == "three":
        return math.sqrt(3) * u * i * pf
    if kind == "apparent":
        return u * i
    return u * i * pf


def standard_computed() -> dict:
    def life_min(res, params):
        vals = [r.value for k, r in res.items()
                if k in ("cycles_screw", "brg_cycles", "brgF_cycles") and r.value is not None]
        return min(vals) if vals else None
    return {
        "a_rated": lambda res, p: res["a_rated"].value if "a_rated" in res else None,
        "a_max": lambda res, p: res["a_max"].value if "a_max" in res else None,
        "life_actual": life_min,
        "Pmotor_calc": motor_power_computed,
        "v_calc": speed_computed,
    }