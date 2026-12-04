# -*- coding: utf-8 -*-
"""梯形丝杠（滑动丝杠）电缸。

独立流程：螺纹几何与自锁性 → 推力校核 → 静强度（极限轴向力）
→ 耐磨性与强度校核 → 轴承选型 → 加速度估算。
滑动丝杠无滚动体 L10 寿命概念，以螺纹副压强（磨损）校核代替寿命校核；
效率由螺纹升角与当量摩擦角计算：η = tanλ / tan(λ+ρ')。
"""
from __future__ import annotations

import math

from ..engine import FlowDef, ParamDef, InputDef, StepDef, SectionDef
from ..formula import R, S, N, O, F, P, Sup
from . import common

PI = math.pi
DEG = PI / 180.0


def geometry_section(num="2.1") -> SectionDef:
    rho = StepDef(
        id="rho_prime", title="当量摩擦角 ρ'",
        desc="梯形螺纹牙型半角 β 使法向压力增大，当量摩擦系数 f' = f/cosβ。",
        inputs=[
            InputDef("f", "摩擦系数", "", "p:f", "钢-青铜、润滑良好取 0.08~0.10。"),
            InputDef("beta", "牙型半角", "°", "p:beta", "Tr 梯形螺纹牙型角 30°，半角 15°。",
                     conv=DEG, conv_note="°→rad"),
        ],
        out_sym=S("ρ", "′"), out_unit="°",
        formula=R(N("arctan"), P(F(S("f", key="f"), R(N("cos"), S("β", key="beta"))))),
        calc=lambda v, e: math.degrees(math.atan(v["f"] / math.cos(v["beta"]))),
        note="ρ' = arctan(f/cosβ)。",
    )
    lam = StepDef(
        id="lambda", title="螺纹升角 λ 与自锁判断",
        desc="升角小于等于当量摩擦角时螺纹副自锁（断电不逆转）。",
        inputs=[
            InputDef("Ps", "导程", "mm", "p:Ps", "单线螺纹导程=螺距。"),
            InputDef("d2", "螺纹中径", "mm", "p:d0", "梯形螺纹中径 d2。"),
        ],
        out_sym=S("λ"), out_unit="°",
        formula=R(N("arctan"), P(F(S("P", "s", key="Ps"), R(N("π"), S("d", "2", key="d2"))))),
        calc=lambda v, e: math.degrees(math.atan(v["Ps"] / (PI * v["d2"]))),
        note="λ = arctan(Ps/(πd2))。自锁条件 λ ≤ ρ'。",
        check_source="自锁条件来源：丝杠导程 Ps、中径 d0 与当量摩擦角 ρ'（由摩擦系数与牙型角形成）。",
        check=lambda val, v, e: (
            val <= (e.results["rho_prime"].value if "rho_prime" in e.results else 0),
            f"λ = {val:.4g}° {'≤' if val <= e.results['rho_prime'].value else '>'} "
            f"ρ' = {e.results['rho_prime'].value:.4g}°，"
            f"{'满足自锁条件' if val <= e.results['rho_prime'].value else '不满足自锁条件（可被负载逆转）'}"),
    )
    eta = StepDef(
        id="eta_calc", title="传动效率 η",
        desc="滑动螺旋传动效率由升角与当量摩擦角决定。",
        inputs=[
            InputDef("lam", "螺纹升角", "°", "s:lambda", "上一步升角。", conv=DEG, conv_note="°→rad"),
            InputDef("rho", "当量摩擦角", "°", "s:rho_prime", "当量摩擦角。", conv=DEG, conv_note="°→rad"),
        ],
        out_sym=S("η"), out_unit="",
        formula=F(R(N("tan"), S("λ", key="lam")),
                  R(N("tan"), P(R(S("λ", key="lam"), O("+"), S("ρ", "′", key="rho"))))),
        calc=lambda v, e: math.tan(v["lam"]) / math.tan(v["lam"] + v["rho"]),
        note="η = tanλ/tan(λ+ρ')，结果 0~1，后续推力/加速度公式自动引用本值。",
    )
    return SectionDef("geometry", "螺纹几何与自锁性",
                      "梯形丝杠为滑动摩擦传动，先计算升角、当量摩擦角、效率并判断自锁。",
                      [rho, lam, eta])


def wear_strength_section(num="2.4") -> SectionDef:
    wear = StepDef(
        id="wear_p", title="螺纹副压强（耐磨性）",
        desc="滑动丝杠以螺纹面压强限制磨损，代替滚动丝杠的 L10 寿命校核。",
        inputs=[
            InputDef("F", "轴向载荷", "N", "p:F_design", "设计推力。"),
            InputDef("d2", "螺纹中径", "mm", "p:d0", "中径。"),
            InputDef("H", "螺母高度", "mm", "p:H", "旋合高度，旋合圈数 u=H/Ps。"),
            InputDef("p_allow", "许用压强", "MPa", "p:p_allow",
                     "钢-青铜低速取 18~25 MPa，中速 11~18 MPa。"),
        ],
        out_sym=S("p"), out_unit="MPa",
        formula=F(S("F", key="F"), R(N("0.5π"), S("d", "2", key="d2"), S("H", key="H"))),
        calc=lambda v, e: v["F"] / (0.5 * PI * v["d2"] * v["H"]),
        note="p = F/(πd2·h·u)，螺纹工作高度 h=0.5Ps、圈数 u=H/Ps，化简为 p = F/(0.5πd2H)。",
        check_source="耐磨性压强阈值来源：选型参数「许用压强 p_allow」；由设计推力 F_design、丝杠中径 d0 与螺母高度 H 形成。",
        check=lambda val, v, e: (
            val <= v["p_allow"],
            f"p = {val:.4g} MPa {'≤' if val <= v['p_allow'] else '>'} [p] = {v['p_allow']:.4g} MPa，"
            f"{'满足' if val <= v['p_allow'] else '不满足'}耐磨性要求"),
    )
    strength = StepDef(
        id="screw_sigma", title="丝杠危险截面应力",
        desc="极限轴向力作用下丝杠底径截面的压应力校核。",
        inputs=[
            InputDef("Fm", "极限轴向力", "kN", "s:static_screw", "丝杆静强度校核的极限轴向力。",
                     conv=1000.0, conv_note="kN→N"),
            InputDef("d1", "丝杠底径", "mm", "p:d1", "外螺纹小径 d3（近似 d−Ps）。"),
            InputDef("sigma_allow", "许用应力", "MPa", "p:sigma_allow",
                     "45 钢取约 100 MPa（按材料与工况调整）。"),
        ],
        out_sym=S("σ"), out_unit="MPa",
        formula=F(R(N("4"), S("F", "m", key="Fm")),
                  R(N("π"), Sup(S("d", "1", key="d1"), "2"))),
        calc=lambda v, e: 4 * v["Fm"] / (PI * v["d1"] ** 2),
        note="σ = 4F/(πd1²) ≤ [σ]。必要时另按弯扭合成校核。",
        check_source="危险截面强度阈值来源：选型参数「许用应力 sigma_allow」；由极限推力 F_m 与丝杠小径 d1 形成。",
        check=lambda val, v, e: (
            val <= v["sigma_allow"],
            f"σ = {val:.4g} MPa {'≤' if val <= v['sigma_allow'] else '>'} "
            f"[σ] = {v['sigma_allow']:.4g} MPa，{'满足' if val <= v['sigma_allow'] else '不满足'}强度要求"),
    )
    return SectionDef("wear", "耐磨性与强度校核",
                      "滑动丝杠按螺纹面压强与危险截面应力校核。", [wear, strength])


def build(params: dict) -> FlowDef:
    screw = [
        ParamDef("d0", "螺纹中径 d2", "mm", 16.0, "梯形螺纹中径。"),
        ParamDef("Ps", "导程", "mm", 4.0, "单线梯形螺纹导程=螺距。"),
        ParamDef("d1", "丝杠底径 d1", "mm", 12.0, "外螺纹小径，近似 d−Ps。"),
        ParamDef("beta", "牙型半角", "°", 15.0, "Tr 螺纹牙型角 30°，半角 15°。"),
        ParamDef("f", "摩擦系数", "", 0.10, "钢-青铜润滑取 0.08~0.10。"),
        ParamDef("H", "螺母高度", "mm", 32.0, "旋合高度。"),
        ParamDef("p_allow", "许用压强", "MPa", 18.0, "钢-青铜低速 18~25 MPa。"),
        ParamDef("sigma_allow", "许用应力", "MPa", 100.0, "丝杠材料许用压应力。"),
        ParamDef("Mz", "摩擦转矩（附加）", "N·m", 0.05,
                 "螺母端面/支承附加摩擦转矩（螺纹摩擦已含在效率中）。"),
        ParamDef("gap", "轴向间隙", "mm", 0.05, "滑动丝杠轴向间隙。"),
    ]
    groups = common.base_param_groups(screw)
    sections = [
        geometry_section("2.1"),
        common.thrust_section("2.2", eta_ref="s:eta_calc", eta_conv=1.0, eta_unit=""),
        common.static_section("2.3", eta_ref="s:eta_calc", eta_conv=1.0, eta_unit="",
                              limit_ref=None),
        wear_strength_section("2.4"),
        common.bearing_section(params, "2.5"),
        common.accel_section(params, "2.6", eta_ref="s:eta_calc", eta_conv=1.0, eta_unit=""),
    ]
    def _life_min(res, p):
        vals = [r.value for k, r in res.items()
                if k in ("brg_cycles", "brgF_cycles") and r.value is not None]
        return min(vals) if vals else None

    computed = common.standard_computed()
    computed["life_actual"] = _life_min
    return FlowDef(
        key="trapezoidal",
        name="梯形丝杠（滑动）电缸",
        desc="滑动摩擦传动，效率由 tanλ/tan(λ+ρ') 计算（通常 30%~50%），"
             "含自锁判断、耐磨性与强度校核；丝杠副无 L10 寿命概念，标准寿命由轴承寿命决定。",
        param_groups=groups,
        sections=sections,
        computed=computed,
    )