# -*- coding: utf-8 -*-
"""直线加速度工况约束校验：阈值、判定、边界与恢复。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.engine import Engine
from app.core.formulas import SCREW_TYPES
from app.core.formulas.common import (
    ACCEL_LIMIT_G, T_START_MIN_S, T_START_MAX_S, M_MARGIN_MIN, G0,
)
from tests.test_formulas import make_project

CHECKS = ("alpha", "a_rated", "alpha_max", "t_start", "a_max")


def test_thresholds():
    assert ACCEL_LIMIT_G == 5.0
    assert T_START_MIN_S == 0.05 and T_START_MAX_S == 5.0
    assert M_MARGIN_MIN == 0.10
    assert abs(G0 - 9.80665) < 1e-6


def test_all_types_have_checks():
    for st in SCREW_TYPES:
        eng = Engine(make_project(screw_type=st))
        for key in CHECKS:
            r = eng.results[key]
            assert r.check_status is not None, (st, key)
            assert r.check_text, (st, key)


def test_default_sample_detects_overruns():
    """默认参考算例：转矩余量不足、启动时间过短四类全触发；梯形另有负加速度。"""
    for st in SCREW_TYPES:
        eng = Engine(make_project(screw_type=st))
        assert eng.results["alpha"].check_status is False, st
        assert eng.results["t_start"].check_status is False, st
        assert eng.results["alpha_max"].check_status is True, st
        assert eng.results["a_max"].check_status is True, st
        if st == "trapezoidal":
            assert eng.results["a_rated"].check_status is False
            assert eng.results["a_rated"].value < 0
        else:
            assert eng.results["a_rated"].check_status is True


def test_margin_boundary():
    """额定转矩余量恰好 10% 时通过，9% 时不通过。"""
    load = Engine(make_project()).results["M_load"].value
    p = make_project(M_rated=load * 1.10)
    assert Engine(p).results["alpha"].check_status is True
    p = make_project(M_rated=load * 1.09)
    assert Engine(p).results["alpha"].check_status is False


def test_trapezoidal_needs_larger_motor():
    """梯形丝杠额定转矩提至 2.35 N·m 以上后负加速度消除。"""
    p = make_project(screw_type="trapezoidal", M_rated=2.35)
    eng = Engine(p)
    assert eng.results["a_rated"].value > 0
    assert eng.results["a_rated"].check_status is True


def test_start_time_recovered_by_realistic_inertia():
    """转动惯量增至 500 kg·mm² 后启动时间回到合理区间。"""
    p = make_project(J_rot_manual=500.0)
    eng = Engine(p)
    t = eng.results["t_start"].value
    assert T_START_MIN_S <= t <= T_START_MAX_S, t
    assert eng.results["t_start"].check_status is True
