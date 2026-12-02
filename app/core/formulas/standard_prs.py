# -*- coding: utf-8 -*-
"""正向式（标准式）行星滚柱丝杠副电缸（PRS）。

与反向式共用推力/寿命/静强度/轴承/加速度公式族，但为独立模块：
- 结构特点：滚柱带螺旋槽、丝杠与滚柱螺纹啮合，螺母内齿圈与滚柱端部齿轮啮合；
- 传动效率默认 90%（正向式啮合效率高于反向式）；
- 寿命指数、载荷系数等可按厂家样册在界面覆盖。
"""
from __future__ import annotations

from ..engine import FlowDef
from .. import settings
from . import common


def build(params: dict) -> FlowDef:
    groups = common.base_param_groups(
        common.prs_screw_params(eta_default=settings.efficiency_default("standard_prs")))
    sections = [
        common.thrust_section("2.1"),
        common.life_section("2.2"),
        common.static_section("2.3"),
        common.bearing_section(params, "2.4"),
        common.accel_section(params, "2.5"),
    ]
    return FlowDef(
        key="standard_prs",
        name="正向式行星滚柱丝杠电缸",
        desc="标准式行星滚柱丝杠（PRS），滚柱带螺旋槽、两端齿轮与螺母内齿圈啮合。"
             "机械效率可在选型参数直接输入（默认值由 config.json 配置），计算流程独立配置。",
        param_groups=groups,
        sections=sections,
        computed=common.standard_computed(),
    )