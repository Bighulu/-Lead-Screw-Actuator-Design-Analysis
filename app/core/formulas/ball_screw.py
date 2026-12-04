# -*- coding: utf-8 -*-
"""滚珠丝杠电缸。

独立流程：推力校核 → 寿命校核 → 静强度校核 → 压杆稳定性与临界转速校核
→ 轴承选型 → 加速度估算。
稳定性与临界转速采用丝杠样册常用实用公式：
- 欧拉临界载荷 F_cr = π²EI/(μL)²；
- 临界转速 n_cr = f·d1/L² × 10⁷ (r/min)，f 按支承方式取值。
"""
from __future__ import annotations

import math

from ..engine import FlowDef, ParamDef, InputDef, StepDef, SectionDef
from ..formula import R, S, N, O, F, P, Sup
from .. import settings
from . import common

PI = math.pi


def stability_section(params: dict, num="2.4") -> SectionDef:
    inertia = StepDef(
        id="I_sec", title="丝杠截面惯性矩",
        desc="按丝杠底径计算圆截面惯性矩 I = πd1⁴/64。",
        inputs=[InputDef("d1", "丝杠底径", "mm", "p:d1", "螺纹底径（危险截面）。",
                         conv=0.001, conv_note="mm→m")],
        out_sym=S("I"), out_unit="m⁴",
        formula=F(R(N("π"), Sup(S("d", "1", key="d1"), "4")), N("64")),
        calc=lambda v, e: PI * v["d1"] ** 4 / 64,
        note="圆截面惯性矩公式。",
    )
    buckling = StepDef(
        id="F_cr", title="压杆稳定性临界载荷",
        desc="丝杠受压时按欧拉公式校核稳定性，长度系数 μ 由支承方式决定。",
        inputs=[
            InputDef("E", "弹性模量", "GPa", "p:E", "钢材约 206 GPa。", conv=1e9, conv_note="GPa→Pa"),
            InputDef("I", "截面惯性矩", "m⁴", "s:I_sec", "上一步结果。"),
            InputDef("mu", "长度系数 μ", "", "d:mu",
                     "两端固定 0.5；固定-支承 0.7；两端支承 1.0；固定-自由 2.0。"),
            InputDef("L", "安装跨距", "mm", "p:L_install", "受压段最大长度。",
                     conv=0.001, conv_note="mm→m"),
            InputDef("fs", "稳定安全系数", "", "p:fs_stab", "一般取 2.5~4，默认 3。"),
        ],
        out_sym=S("F", "cr"), out_unit="kN",
        formula=F(R(N("π²"), S("E", key="E"), S("I", key="I")),
                  Sup(P(R(S("μ", key="mu"), S("L", key="L"))), "2")),
        calc=lambda v, e: PI ** 2 * v["E"] * v["I"] / (v["mu"] * v["L"]) ** 2 / 1000.0,
        note="欧拉临界载荷 F_cr = π²EI/(μL)²。校核条件：F_设计 ≤ F_cr/fs。",
        check_source="压杆稳定性阈值来源：丝杠材料弹性模量 E、截面惯量 I、支承方式系数 μ 与选型参数「行程 S」、安全系数 fs。",
        check=lambda val, v, e: (
            e.project.params.get("F_design", 0) / 1000.0 <= val / v["fs"],
            f"F_设计 = {e.project.params.get('F_design', 0) / 1000.0:.4g} kN "
            f"{'≤' if e.project.params.get('F_design', 0) / 1000.0 <= val / v['fs'] else '>'} "
            f"F_cr/fs = {val / v['fs']:.4g} kN，"
            f"{'满足' if e.project.params.get('F_design', 0) / 1000.0 <= val / v['fs'] else '不满足'}稳定性要求"),
    )
    critical = StepDef(
        id="n_cr", title="临界转速",
        desc="丝杠旋转的弯曲共振临界转速，工作转速应低于 0.8 倍临界转速。",
        inputs=[
            InputDef("f_speed", "支承系数 f", "", "d:f_speed",
                     "两端固定 21.9；固定-支承 15.1；两端支承 9.7；固定-自由 3.4。"),
            InputDef("d1", "丝杠底径", "mm", "p:d1", "螺纹底径。"),
            InputDef("L", "安装跨距", "mm", "p:L_install", "支承间最大距离。"),
        ],
        out_sym=S("n", "cr"), out_unit="rpm",
        formula=R(S("f", key="f_speed"), O("×"),
                  F(S("d", "1", key="d1"), Sup(S("L", key="L"), "2")), O("×"), N("10⁷")),
        calc=lambda v, e: v["f_speed"] * v["d1"] / v["L"] ** 2 * 1e7,
        note="丝杠样册实用公式 n_cr = f·d1/L²×10⁷（d1、L 单位 mm）。",
        check_source="临界转速阈值来源：支承方式系数 f_speed、丝杠中径 d0 与行程 S；额定转速 n_rated 来自选型参数。",
        check=lambda val, v, e: (
            e.project.params.get("n_rated", 0) <= 0.8 * val,
            f"n_额定 = {e.project.params.get('n_rated', 0):.4g} rpm "
            f"{'≤' if e.project.params.get('n_rated', 0) <= 0.8 * val else '>'} "
            f"0.8·n_cr = {0.8 * val:.4g} rpm，"
            f"{'满足' if e.project.params.get('n_rated', 0) <= 0.8 * val else '不满足'}临界转速要求"),
    )
    return SectionDef("stability", "稳定性与临界转速校核",
                      "滚珠丝杠细长比大，需校核压杆稳定性与临界转速。",
                      [inertia, buckling, critical])


def build(params: dict) -> FlowDef:
    eta_default = settings.efficiency_default("ball_screw")
    screw = common.prs_screw_params(eta_default=eta_default)
    screw[0] = ParamDef("d0", "丝杠公称直径", "mm", 16.0, "滚珠丝杠公称直径。")
    screw[2] = ParamDef("Ca", "丝杠副额定动载荷", "kN", 20.0, "滚珠丝杠基本额定动载荷。")
    screw[3] = ParamDef("C0a", "丝杠副额定静载荷", "kN", 40.0, "滚珠丝杠基本额定静载荷。")
    screw[4] = ParamDef("eta", "机械效率", "%", eta_default, "滚珠丝杠传动效率一般 90%~95%。")
    install = [
        ParamDef("d1", "丝杠底径", "mm", 13.0, "螺纹底径，稳定性与临界转速计算用。"),
        ParamDef("support_mode", "支承方式", "", "fs", "决定长度系数 μ 与支承系数 f。",
                 kind="choice",
                 choices=[("两端固定", "ff"), ("一端固定一端支承", "fs"),
                          ("两端支承", "ss"), ("一端固定一端自由", "fc")]),
        ParamDef("L_install", "安装跨距", "mm", 300.0, "支承间最大距离。"),
        ParamDef("E", "弹性模量", "GPa", 206.0, "钢材弹性模量。"),
        ParamDef("fs_stab", "稳定安全系数", "", 3.0, "压杆稳定安全系数，一般 2.5~4。"),
    ]
    groups = common.base_param_groups(screw, extra_groups=[("安装与稳定性", install)])
    sections = [
        common.thrust_section("2.1"),
        common.life_section("2.2"),
        common.static_section("2.3"),
        stability_section(params, "2.4"),
        common.bearing_section(params, "2.5"),
        common.accel_section(params, "2.6"),
    ]
    return FlowDef(
        key="ball_screw",
        name="滚珠丝杠电缸",
        desc="滚珠丝杠传动，效率默认 90%，增加压杆稳定性与临界转速校核。",
        param_groups=groups,
        sections=sections,
        computed=common.standard_computed(),
    )