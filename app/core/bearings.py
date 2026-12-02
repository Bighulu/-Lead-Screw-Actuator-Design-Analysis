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


# 非标型号可自定义的字段及其默认基准（沿用深沟球常用值）
CUSTOM_FIELD_DEFAULTS = {
    "Cr": 10000.0, "C0r": 10000.0, "d": 25.0, "D": 52.0, "B": 15.0,
    "X0": 0.6, "Y0": 0.5, "e": 0.26, "X": 0.56, "Y": 1.6,
    "life_exp": 3.0, "row_exp": 0.7, "angle": 0.0,
}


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


def bearing_fields_for(params: dict, end: str) -> dict:
    """按项目参数返回某端生效的轴承字段，统一处理国标/非标两种模式。

    end: "brg"（固定端）或 "brg_free"（游动端）。
    - 国标模式（默认）：从轴承库按 category/model 读取，型号只读不可手改。
    - 非标模式（brg_mode="custom"）：从 params 的 brg_<field> 自定义字段读取。
    """
    mode_key = f"{end}_mode"
    if params.get(mode_key, "std") == "custom":
        return {f: params.get(f"{end}_{f}", dft)
                for f, dft in CUSTOM_FIELD_DEFAULTS.items()}
    cat = params.get(f"{end}_category", "deep_groove")
    model = params.get(f"{end}_model", "")
    return bearing_fields(cat, model)


# 纯轴向承载类别（推力球、推力圆柱滚子）：P = Fa
_AXIAL_ONLY = {"thrust", "thrust_roller"}
# 纯径向承载类别（圆柱滚子 NU/N、滚针）：P = Fr（轴向由其它轴承承担）
_RADIAL_ONLY = {"cylindrical_roller", "needle_roller"}
# 纯轴向类别含推力球（沿用旧行为，仅当类别精确为 thrust）
_AXIAL_LOADING = {"thrust", "thrust_roller"}


def is_axial_only(category: str) -> bool:
    return category in _AXIAL_LOADING


def is_radial_only(category: str) -> bool:
    return category in _RADIAL_ONLY


def equivalent_dynamic(category: str, Fr: float, Fa: float, e: float, X: float, Y: float) -> float:
    """当量动载荷 P（N），按轴承类别切换公式。"""
    if category in _AXIAL_ONLY:
        return Fa
    if category in _RADIAL_ONLY:
        return Fr
    if Fr <= 1e-9:
        # 纯轴向：深沟球/调心球按 P=Fa；角接触/四点/双列/圆锥滚子按 Y·Fa
        return Fa if category in ("deep_groove", "self_aligning") else Y * Fa
    if Fa / Fr <= e:
        return Fr
    if category == "tapered":
        return 0.4 * Fr + Y * Fa
    # 四点接触/双列角接触/角接触/调心球均按 X·Fr + Y·Fa
    return X * Fr + Y * Fa


def equivalent_static(category: str, Fr: float, Fa: float, X0: float, Y0: float) -> float:
    """当量静载荷 P0（N）。"""
    if category in _AXIAL_ONLY:
        return Fa
    if category in _RADIAL_ONLY:
        return Fr
    p0 = X0 * Fr + Y0 * Fa
    return max(p0, Fr)