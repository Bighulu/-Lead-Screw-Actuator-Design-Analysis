# -*- coding: utf-8 -*-
"""反向式行星滚柱丝杠副电缸（IPRS）。

计算流程：推力校核 → 寿命校核 → 静强度校核 → 轴承选型（固定端/游动端）→ 加速度估算。
结构特点：滚柱与螺母同步、丝杠旋转输出直线运动，螺母内孔无内齿圈，
行程由滚柱返回机构决定，适合小导程、大推力、高转速场合。
"""
from __future__ import annotations

from ..engine import FlowDef
from .. import settings
from . import common


def build(params: dict) -> FlowDef:
    groups = common.base_param_groups(
        common.prs_screw_params(eta_default=settings.efficiency_default("inverted_prs")))
    sections = [
        common.thrust_section("2.1"),
        common.life_section("2.2"),
        common.static_section("2.3"),
        common.bearing_section(params, "2.4"),
        common.accel_section(params, "2.5"),
    ]
    return FlowDef(
        key="inverted_prs",
        name="反向式行星滚柱丝杠电缸",
        desc="滚柱无螺旋槽、螺母带内齿圈的反向式结构（IPRS），小导程大推力。"
             "机械效率可在选型参数直接输入（默认值由 config.json 配置）。",
        param_groups=groups,
        sections=sections,
        computed=common.standard_computed(),
    )