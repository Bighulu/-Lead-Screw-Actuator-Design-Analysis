# -*- coding: utf-8 -*-
"""全局显示设置（小数位数等），保存在程序根目录 config.json。"""
from __future__ import annotations

import json
import os

from .project import app_root

_CFG = None

# 机械效率出厂默认值（%），仅用于新建项目的选型参数默认值。
# 用户始终可在选型参数输入框直接修改，项目内的值优先于此处配置。
_DEFAULT_EFFICIENCY = {
    "inverted_prs": 80.0,
    "standard_prs": 90.0,
    "ball_screw": 90.0,
}


def _path() -> str:
    return os.path.join(app_root(), "config.json")


def _load() -> dict:
    global _CFG
    if _CFG is None:
        try:
            with open(_path(), "r", encoding="utf-8") as f:
                _CFG = json.load(f)
        except Exception:
            _CFG = {}
    return _CFG


def decimals() -> int:
    """全局保留小数位数（0~6），默认 3。"""
    try:
        d = int(_load().get("display_decimals", 3))
    except Exception:
        d = 3
    return max(0, min(6, d))


def set_decimals(d: int):
    cfg = _load()
    cfg["display_decimals"] = max(0, min(6, int(d)))
    with open(_path(), "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def efficiency_default(screw_type: str) -> float:
    """机械效率默认值（%），来自 config.json 的 mechanical_efficiency 配置。

    配置支持两种写法：
      - 单值：{"mechanical_efficiency": 85.0} —— 对所有类型生效；
      - 分类型：{"mechanical_efficiency": {"inverted_prs": 80, ...}}。
    未配置或配置非法时回退到出厂默认值。项目参数 eta 始终优先于本默认值。
    """
    cfg = _load().get("mechanical_efficiency")
    if isinstance(cfg, dict):
        raw = cfg.get(screw_type)
    else:
        raw = cfg
    if raw is None:
        return _DEFAULT_EFFICIENCY.get(screw_type, 80.0)
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return _DEFAULT_EFFICIENCY.get(screw_type, 80.0)
    # 允许 0~1 的小数写法与百分数写法
    if 0 < value <= 1:
        value *= 100.0
    if not 0 < value <= 100:
        return _DEFAULT_EFFICIENCY.get(screw_type, 80.0)
    return value