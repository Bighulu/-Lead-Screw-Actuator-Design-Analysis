# -*- coding: utf-8 -*-
"""丝杆电缸类型注册表：每种类型一个相对独立的公式模块。"""
from __future__ import annotations

from . import inverted_prs, standard_prs, ball_screw, trapezoidal

SCREW_TYPES = {
    "inverted_prs": {
        "name": "反向式行星滚柱丝杠电缸",
        "short": "反向式 PRS",
        "desc": "IPRS 结构，小导程大推力，机械效率默认 80%。",
        "build": inverted_prs.build,
    },
    "standard_prs": {
        "name": "正向式行星滚柱丝杠电缸",
        "short": "正向式 PRS",
        "desc": "标准 PRS 结构，效率默认 90%。",
        "build": standard_prs.build,
    },
    "ball_screw": {
        "name": "滚珠丝杠电缸",
        "short": "滚珠丝杠",
        "desc": "含压杆稳定性与临界转速校核。",
        "build": ball_screw.build,
    },
    "trapezoidal": {
        "name": "梯形丝杠（滑动）电缸",
        "short": "梯形丝杠",
        "desc": "滑动传动，含自锁判断与耐磨性校核。",
        "build": trapezoidal.build,
    },
}


def build_flow(screw_type: str, params: dict):
    entry = SCREW_TYPES.get(screw_type, SCREW_TYPES["inverted_prs"])
    return entry["build"](params)


def type_name(screw_type: str) -> str:
    return SCREW_TYPES.get(screw_type, {}).get("name", screw_type)


# 各类型的关键计算步骤 id：新建项目后按类型展示对应公式，新建对话框阶段不展示。
KEY_STEP_IDS = {
    "inverted_prs": ["thrust", "life_screw", "static_screw", "brg_life", "M_load", "alpha"],
    "standard_prs": ["thrust", "life_screw", "static_screw", "brg_life", "M_load", "alpha"],
    "ball_screw": ["thrust", "life_screw", "static_screw", "F_cr", "n_cr", "brg_life", "M_load"],
    "trapezoidal": ["rho_prime", "lambda", "eta_calc", "thrust", "wear_p", "screw_sigma", "M_load"],
}


def key_steps(screw_type: str, flow) -> list:
    """按类型返回关键步骤对象，供界面展示该类型计算方式。"""
    wanted = KEY_STEP_IDS.get(screw_type, KEY_STEP_IDS["inverted_prs"])
    found = {st.id: st for sec in flow.sections for st in sec.steps}
    return [found[k] for k in wanted if k in found]