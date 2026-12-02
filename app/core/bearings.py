# -*- coding: utf-8 -*-
"""国标常用滚动轴承数据库访问与类型相关系数。

数据来源：app/data/bearings.json（GB/T 276 / 292 / 297 / 301 尺寸系列，
额定载荷为行业样册常用参考值）。
"""
from __future__ import annotations

import json
import os
import sys
from functools import lru_cache


def data_dir() -> str:
    """兼容 PyInstaller 打包后的资源路径。"""
    if getattr(sys, "frozen", False):
        base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
        return os.path.join(base, "app", "data")
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


@lru_cache(maxsize=1)
def _db() -> dict:
    with open(os.path.join(data_dir(), "bearings.json"), "r", encoding="utf-8") as f:
        return json.load(f)


def categories() -> dict:
    return _db()["categories"]


def category_name(key: str) -> str:
    return categories().get(key, {}).get("name", key)


def models(category: str) -> list[dict]:
    return _db()["models"].get(category, [])


def get_model(category: str, model: str) -> dict | None:
    for m in models(category):
        if m["model"] == model:
            return m
    return None


def bearing_fields(category: str, model: str) -> dict:
    """返回公式引擎可引用的轴承参数（b: 引用命名空间）。

    Cr / C0r 单位 N；X0/Y0/e/X/Y 为当量载荷系数；
    life_exp 寿命指数；row_exp 多联安装指数。
    """
    cat = categories().get(category, {})
    m = get_model(category, model) or {}
    return {
        "Cr": m.get("Cr", 0.0),
        "C0r": m.get("C0r", 0.0),
        "d": m.get("d", 0.0),
        "D": m.get("D", 0.0),
        "B": m.get("B", 0.0),
        "X0": m.get("X0", cat.get("X0", 0.6)),
        "Y0": m.get("Y0", cat.get("Y0", 0.5)),
        "e": m.get("e", cat.get("e", 0.26)),
        "X": m.get("X", cat.get("X", 0.56)),
        "Y": m.get("Y", cat.get("Y", 1.6)),
        "life_exp": cat.get("life_exp", 3.0),
        "row_exp": cat.get("row_exp", 0.7),
        "angle": m.get("angle", 0.0),
    }


def equivalent_dynamic(category: str, Fr: float, Fa: float, e: float, X: float, Y: float) -> float:
    """当量动载荷 P（N），按轴承类别切换公式。"""
    if category == "thrust":
        return Fa
    if Fr <= 1e-9:
        # 纯轴向：深沟球按 P=Fa；角接触/圆锥滚子按 GB 公式 X·Fr+Y·Fa 退化为 Y·Fa
        return Fa if category == "deep_groove" else Y * Fa
    if Fa / Fr <= e:
        return Fr
    if category == "tapered":
        return 0.4 * Fr + Y * Fa
    return X * Fr + Y * Fa


def equivalent_static(category: str, Fr: float, Fa: float, X0: float, Y0: float) -> float:
    """当量静载荷 P0（N）。"""
    if category == "thrust":
        return Fa
    p0 = X0 * Fr + Y0 * Fa
    return max(p0, Fr)