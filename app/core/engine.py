# -*- coding: utf-8 -*-
"""计算引擎：参数引用解析、逐步骤计算、代入过程与校核结论生成。

引用命名空间：
- p:xxx  设计选型参数
- s:xxx  前序计算步骤输出
- b:xxx  当前所选轴承样册参数（Cr/C0r/X0/Y0/e/X/Y 等）
- d:xxx  由参数派生的系数（如支承方式对应的长度系数 μ）
- c:xxx  数学常数
每个输入默认联动引用，可切换为手动输入（override）。
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Callable

from .formula import Node, Sym, Row, Op, linear, html, fmt_val
from . import bearings

CONSTANTS = {"pi": math.pi, "2pi": 2 * math.pi}

# 工程修约约定（doc 模式）：中间值按工程习惯修约后再代入下一步
_DOC_ROUND = {
    "M_load": ("dec", 2),
    "J_move": ("sig", 3),
    "J_rot": ("sig", 3),
    "life_screw": ("sig", 4),
    "brg_life": ("sig", 4),
    "static_screw": ("sig", 3),
    "brg_C": ("sig", 3),
}


def _round_sig(x: float, n: int) -> float:
    if x == 0:
        return 0.0
    return round(x, n - 1 - math.floor(math.log10(abs(x))))


def _apply_doc_round(step_id: str, value: float) -> float:
    rule = _DOC_ROUND.get(step_id)
    if not rule:
        return value
    kind, n = rule
    return round(value, n) if kind == "dec" else _round_sig(value, n)


# 单位换算组：value = 该单位 1 个数值对应的基准单位数值
# 长度基准 mm / 力基准 N / 转矩基准 N·m / 惯量基准 kg·mm² / 压强基准 MPa / 质量基准 kg
UNIT_GROUPS = {
    "length": {
        "label": "长度", "base": "mm",
        "units": [("mm", 1.0), ("cm", 10.0), ("m", 1000.0), ("inch", 25.4)],
    },
    "force": {
        "label": "力", "base": "N",
        "units": [("N", 1.0), ("kN", 1000.0)],
    },
    "torque": {
        "label": "转矩", "base": "N·m",
        "units": [("N·m", 1.0), ("N·mm", 0.001), ("kgf·m", 9.80665)],
    },
    "inertia": {
        "label": "惯量", "base": "kg·mm²",
        "units": [("kg·mm²", 1.0), ("kg·m²", 1e6)],
    },
    "pressure": {
        "label": "压强", "base": "MPa",
        "units": [("MPa", 1.0), ("kPa", 0.001), ("Pa", 1e-6)],
    },
    # 寿命循环次数：内部基准始终为“次”，界面可按 10⁵/10⁶/10⁷ 次显示。
    "cycle": {
        "label": "寿命循环", "base": "次", "default_display": "10⁶次",
        "units": [("次", 1.0), ("10⁵次", 1e5), ("10⁶次", 1e6), ("10⁷次", 1e7)],
    },
}


# 参数所属单位组（未列出的参数不支持单位切换）
PARAM_UNIT_GROUP = {
    "S": "length", "d0": "length", "Ps": "length", "d1": "length",
    "d_inner": "length", "L_screw": "length", "L_install": "length",
    "journal": "length", "gap": "length", "H": "length",
    "F_design": "force", "Fr": "force", "Fa_free": "force",
    "M_rated": "torque", "M_max": "torque", "Mz": "torque",
    "J_rot_manual": "inertia", "J_motor": "inertia", "J_coupling": "inertia",
    "p_allow": "pressure", "sigma_allow": "pressure",
    "N_target": "cycle",
}


def apply_fr_mode(params: dict):
    """按径向力需求开关归一化 Fr。

    无径向需求时把 Fr 归零参与计算，原值暂存以便切回时恢复；
    这样隐藏参数与计算取值始终一致，且不丢失用户输入。
    """
    if params.get("Fr_mode", "yes") == "none":
        if "_Fr_saved" not in params:
            params["_Fr_saved"] = params.get("Fr", 0.0)
        params["Fr"] = 0.0
    elif "_Fr_saved" in params:
        params["Fr"] = params.pop("_Fr_saved")


def unit_group_for(key: str) -> str | None:
    return PARAM_UNIT_GROUP.get(key)


def convert_unit(value: float, group: str, from_unit: str, to_unit: str) -> float:
    """在单位组的两个单位间换算数值。"""
    units = dict(UNIT_GROUPS[group]["units"])
    return value * units[from_unit] / units[to_unit]


# ---------------------------------------------------------------- 共享字段统一关联
# 设计选型参数（p:xxx）在各计算步骤被重复引用，属于同一逻辑字段的多个视图。
# 约定：p:xxx 类输入若被手动修改，统一回写到 project.params[xxx]（单一数据源），
#       所有引用该参数的步骤自动读取同一值；overrides 仅保留给步骤派生值（s:/b:/d:）使用。
# 别名：同一物理量可能在不同步骤用不同 key（如导程 Ps、效率 eta 的核心字段），
#       这里登记 key→规范参数名，确保一处修改处处同步。
SHARED_PARAM_ALIASES = {
    "Ps": "Ps",        # 丝杠导程
    "eta": "eta",      # 机械效率
    "Mz": "Mz",        # 摩擦/空转转矩
    "F_design": "F_design",  # 设计轴向力
    "S": "S",          # 行程
    "M_rated": "M_rated", "M_max": "M_max",
    "d0": "d0", "d1": "d1", "K": "K", "Ca": "Ca", "C0a": "C0a",
    "g": "g", "J_motor": "J_motor", "J_coupling": "J_coupling",
    "Fr": "Fr", "Fa_free": "Fa_free",
    "brg_count": "brg_count", "brg_free_count": "brg_free_count",
    "S0": "S0", "S0_max": "S0_max",
}


def shared_param_key(ref: str) -> str | None:
    """若引用是设计选型参数（p:xxx），返回其规范参数键；否则 None。"""
    if not isinstance(ref, str) or not ref.startswith("p:"):
        return None
    key = ref[2:]
    return SHARED_PARAM_ALIASES.get(key, key)


# 参数符号映射：界面在参数名称后显示对应符号，与公式符号保持一致
PARAM_SYMBOLS = {
    "F_design": "F设计", "S": "S", "v": "v", "N_target": "N目标",
    "v_mode": "—", "v_calc": "v",
    "a_rated": "a额定", "a_max": "a最大", "life_actual": "N标准",
    "U": "U", "Pmotor": "P", "n_rated": "n额定", "n_max": "n最大",
    "P_mode": "—", "P_formula": "—", "I_rated": "I额定",
    "PF": "cosφ", "Pmotor_calc": "P",
    "M_rated": "M额定", "M_max": "M最大",
    "brg_category": "—", "brg_model": "—", "brg_count": "i固定",
    "brg_free_category": "—", "brg_free_model": "—", "brg_free_count": "i游动",
    "journal": "d轴颈", "K": "K", "S0": "S₀", "S0_max": "S₀max",
    "Fr": "Fr", "Fa_free": "Fa游动", "Fr_mode": "—",
    "round_mode": "—", "g": "g", "J_mode": "—",
    "J_rot_manual": "J输入", "J_formula_type": "—",
    "rho": "ρ", "L_screw": "L", "d_inner": "d内",
    "J_motor": "J电机", "J_coupling": "J联",
    "d0": "d₀/d₂", "Ps": "Ps", "Ca": "Ca", "C0a": "C₀a",
    "eta": "η", "Mz": "Mz", "gap": "—", "Lscrew_rated": "L₁₀基准",
    "d1": "d₁", "support_mode": "μ/f", "L_install": "L跨距",
    "E": "E", "fs_stab": "fs", "beta": "β", "f": "f", "H": "H",
    "p_allow": "[p]", "sigma_allow": "[σ]",
    # 轴承国标/非标模式
    "brg_mode": "—", "brg_free_mode": "—",
    "brg_custom_model": "—", "brg_free_custom_model": "—",
    "brg_Cr": "Cr", "brg_C0r": "C₀r",
    "brg_X0": "X₀", "brg_Y0": "Y₀", "brg_e": "e", "brg_X": "X", "brg_Y": "Y",
    "brg_life_exp": "ε", "brg_row_exp": "p",
    "brg_free_Cr": "Cr游", "brg_free_C0r": "C₀r游",
    "brg_free_X0": "X₀游", "brg_free_Y0": "Y₀游", "brg_free_e": "e游",
    "brg_free_X": "X游", "brg_free_Y": "Y游",
    "brg_free_life_exp": "ε游", "brg_free_row_exp": "p游",
}


@dataclass
class ParamDef:
    key: str
    label: str
    unit: str
    default: object
    meaning: str = ""
    kind: str = "float"  # float / int / text / choice
    choices: list | None = None  # [(label, value), ...]
    computed: bool = False
    # 参数符号（如 η、Ps、J转），显示在名称文字之后
    symbol: str = ""
    # 获取方式分组：同组参数由某个 choice 参数决定显示哪一个（如 J_mode）
    mode_group: str | None = None
    # 本参数代表的获取方式取值；与 mode_group 搭配使用
    mode_value: str | None = None
    # 条件可见：{参数key: 允许值集合}，全部满足才显示（如 J_formula_type=hollow 才显示 d_inner）
    visible_when: dict | None = None
    # 值为 0 或未填时自动隐藏（可选参数，如 Fa_free）
    hide_when_zero: str = ""

    def __post_init__(self):
        if not self.symbol:
            self.symbol = PARAM_SYMBOLS.get(self.key, "")

    def is_visible(self, params: dict) -> bool:
        """统一判定该参数在当前取值下是否显示（获取方式 + 条件可见）。"""
        if self.mode_group and self.mode_value is not None:
            if params.get(self.mode_group, "") != self.mode_value:
                return False
        for key, allowed in (self.visible_when or {}).items():
            if params.get(key) not in allowed:
                return False
        if self.hide_when_zero:
            value = params.get(self.hide_when_zero, 0)
            try:
                if float(value or 0) == 0:
                    return False
            except (TypeError, ValueError):
                return False
        return True


# 计算步骤输入项的符号映射（与公式中的希腊字母/下标写法一致）
INPUT_SYMBOLS = {
    "F": "F额定", "Favg": "F平均", "Fm": "F最大", "Fa": "Fₐ", "Fr": "Fᵣ",
    "M": "M额定", "Mr": "M额定", "M_rated": "M额定", "Mmax": "M最大",
    "M_max": "M最大", "Ml": "M负载", "Mz": "Mᶻ",
    "Ps": "Ps", "eta": "η", "rho": "ρ", "beta": "β", "f": "f",
    "fs": "fs", "lam": "λ", "g": "g", "S": "S", "S0": "S₀",
    "L": "L", "L10": "L₁₀", "d": "d", "d1": "d₁", "d2": "d₂", "di": "d内",
    "I": "I", "E": "E", "H": "H", "K": "K", "Ca": "Ca", "C0": "C₀a",
    "Cb": "C轴承", "C1": "C单", "X": "X", "X0": "X₀", "Y": "Y", "Y0": "Y₀",
    "P": "P", "alpha": "α", "amax": "a最大", "f_speed": "f转",
    "Jm": "J输入", "Jmotor": "J电机", "Jcoup": "J联", "Jr": "J转",
    "i": "i", "n": "n", "mu": "μ", "p_allow": "[p]", "sigma_allow": "[σ]",
}


@dataclass
class InputDef:
    key: str
    label: str
    unit: str
    ref: str
    meaning: str = ""
    conv: float = 1.0
    conv_note: str = ""
    # 显隐规则（与 ParamDef 一致）：切换时只刷新行显隐，不重建页面
    mode_group: str | None = None
    mode_value: str | None = None
    visible_when: dict | None = None
    symbol: str = ""
    shared: bool = False  # 是否引用全局共享选型参数（一处修改处处同步）
    # 源参数为 0 或未填时隐藏该输入行（如游动端轴向载荷）
    hide_when_zero: str = ""

    def __post_init__(self):
        if not self.symbol:
            self.symbol = INPUT_SYMBOLS.get(self.key, "")
        if not self.shared and shared_param_key(self.ref) is not None:
            self.shared = True

    def is_visible(self, params: dict) -> bool:
        if self.mode_group and self.mode_value is not None:
            if params.get(self.mode_group, "") != self.mode_value:
                return False
        for key, allowed in (self.visible_when or {}).items():
            if params.get(key) not in allowed:
                return False
        if self.hide_when_zero:
            value = params.get(self.hide_when_zero, 0)
            try:
                if float(value or 0) == 0:
                    return False
            except (TypeError, ValueError):
                return False
        return True


@dataclass
class StepDef:
    id: str
    title: str
    desc: str
    inputs: list
    out_sym: Sym
    out_unit: str
    formula: Node
    calc: Callable
    note: str = ""
    check: Callable | None = None
    # 校核依据来源说明（界面“查看依据”中展示），缺省时由步骤说明兜底
    check_source: str = ""
    # 按当前参数动态生成公式树（结构不变、内容随模式切换）
    formula_fn: Callable | None = None
    # 动态标题
    title_fn: Callable | None = None
    # 源参数为 0 或未填时隐藏该计算步骤卡片（输入框始终保留）
    hide_when_zero: str = ""


@dataclass
class SectionDef:
    id: str
    title: str
    desc: str
    steps: list


@dataclass
class FlowDef:
    key: str
    name: str
    desc: str
    param_groups: list  # [(group_name, [ParamDef...]), ...]
    sections: list
    computed: dict = field(default_factory=dict)  # param_key -> fn(results, params)


@dataclass
class InputDetail:
    mode: str
    ref: str
    ref_label: str
    raw: object
    conv: float
    conv_note: str


@dataclass
class StepResult:
    value: float | None
    error: str | None
    process: str
    check_status: object  # True / False / None
    check_text: str
    details: dict


def derived_values(params: dict) -> dict:
    """支承方式等派生系数。"""
    support = params.get("support_mode", "fs")
    mu_map = {"ff": 0.5, "fs": 0.7, "ss": 1.0, "fc": 2.0}
    f_map = {"ff": 21.9, "fs": 15.1, "ss": 9.7, "fc": 3.4}
    return {"mu": mu_map.get(support, 0.7), "f_speed": f_map.get(support, 15.1)}


class Engine:
    def __init__(self, project):
        self.project = project
        apply_fr_mode(project.params)
        self.results: dict[str, StepResult] = {}
        self.computed: dict = {}
        self.flow: FlowDef | None = None
        self.rebuild()

    # ------------------------------------------------------------ 流程构建
    def rebuild(self):
        from .formulas import build_flow
        self.flow = build_flow(self.project.screw_type, self.project.params)
        self.recompute()

    def structure_signature(self) -> str:
        """流程结构签名：步骤/输入/公式形态变化时界面需要重建。"""
        parts = []
        for sec in self.flow.sections:
            parts.append(sec.id + sec.title)
        for st in sec.steps:
            # 动态公式/显隐步骤的结构恒定，签名固定，避免切换时重建页面
            if st.formula_fn or any(i.mode_group or i.visible_when for i in st.inputs):
                parts.append(st.id + "|dynamic")
            else:
                parts.append(st.id + html(st.formula))
            parts.extend(i.key + i.ref + i.label for i in st.inputs)
        for gname, pdefs in self.flow.param_groups:
            parts.append(gname)
            parts.extend(p.key + p.label + str(p.choices) for p in pdefs)
        return "|".join(parts)

    # ------------------------------------------------------------ 引用解析
    def ref_value(self, ref: str):
        ns, name = ref.split(":", 1)
        if ns == "p":
            return self.project.params.get(name)
        if ns == "s":
            r = self.results.get(name)
            return r.value if r else None
        if ns == "b":
            return bearings.bearing_fields_for(self.project.params, "brg").get(name)
        if ns == "bf":
            return bearings.bearing_fields_for(self.project.params, "brg_free").get(name)
        if ns == "d":
            return derived_values(self.project.params).get(name)
        if ns == "c":
            return CONSTANTS.get(name)
        return None

    def ref_label(self, ref: str) -> str:
        ns, name = ref.split(":", 1)
        if ns == "p":
            for _, pdefs in self.flow.param_groups:
                for p in pdefs:
                    if p.key == name:
                        return f"选型参数 · {p.label}"
            return f"选型参数 · {name}"
        if ns == "s":
            for sec in self.flow.sections:
                for st in sec.steps:
                    if st.id == name:
                        return f"计算结果 · {st.title}"
            return f"计算结果 · {name}"
        if ns in ("b", "bf"):
            names = {"Cr": "额定动载荷 Cr", "C0r": "额定静载荷 C0r", "X0": "静载荷系数 X0",
                     "Y0": "静载荷系数 Y0", "e": "判断系数 e", "X": "动载荷系数 X",
                     "Y": "动载荷系数 Y", "life_exp": "寿命指数", "row_exp": "多联指数"}
            end = "固定端轴承样册" if ns == "b" else "游动端轴承样册"
            return f"{end} · {names.get(name, name)}"
        if ns == "d":
            return f"派生系数 · {name}"
        if ns == "c":
            return f"常数 · {name}"
        return ref

    def input_state(self, step: StepDef, inp: InputDef):
        ov = self.project.overrides.get(f"{step.id}.{inp.key}")
        key = shared_param_key(inp.ref)
        if key is not None:
            # 共享字段（导程/效率/设计力等）：单一数据源在 project.params，
            # 计算区的手动修改由 on_input_changed 统一回写 params，
            # 这里直接读 params，保证所有栏位显示/计算/保存完全一致。
            return ("manual" if (ov and ov.get("mode") == "manual") else "ref"), \
                   inp.ref, self.project.params.get(key, self.ref_value(inp.ref))
        if ov and ov.get("mode") == "manual":
            return "manual", inp.ref, ov.get("value")
        ref = (ov or {}).get("ref", inp.ref)
        return "ref", ref, self.ref_value(ref)

    def normalize_shared_overrides(self):
        """规范化共享字段：移除 p:xxx 类输入的手动 override。

        共享字段的单一数据源是 project.params；计算区手动修改已回写 params，
        override 若残留 manual 会造成"显示手动态但值和参数相同"的不一致。
        返回被清理的数量（便于测试与日志）。
        """
        removed = 0
        targets = []
        for sec in self.flow.sections:
            for st in sec.steps:
                for inp in st.inputs:
                    if shared_param_key(inp.ref) is not None:
                        targets.append(f"{st.id}.{inp.key}")
        for k in targets:
            if k in self.project.overrides:
                del self.project.overrides[k]
                removed += 1
        return removed

    # ------------------------------------------------------------ 主计算
    def recompute(self):
        self.results = {}
        for sec in self.flow.sections:
            for step in sec.steps:
                vals, details = {}, {}
                upstream_error = None
                for inp in step.inputs:
                    mode, ref, raw = self.input_state(step, inp)
                    # 上游步骤计算失败时不得静默取 0 继续算，否则下游会显示误导性的 0
                    if ref.startswith("s:") and raw is None:
                        upstream = self.results.get(ref[2:])
                        if upstream is not None and upstream.error:
                            upstream_error = f"{ref[2:]}：{upstream.error}"
                    numeric = isinstance(raw, (int, float))
                    vals[inp.key] = raw * inp.conv if numeric else 0.0
                    details[inp.key] = InputDetail(mode, ref, self.ref_label(ref),
                                                   raw, inp.conv, inp.conv_note)
                if upstream_error:
                    self.results[step.id] = StepResult(
                        None, f"上游计算失败（{upstream_error}）",
                        f"计算失败：上游计算失败（{upstream_error}）", None, "", details)
                    continue
                value, error = None, None
                try:
                    raw_val = step.calc(vals, self)
                    if raw_val is None:
                        # 本步不适用（如游动端轴承当量载荷为 0）
                        self.results[step.id] = StepResult(
                            None, None, "本步不适用：该端轴承当量载荷为 0，不受载，不参与寿命限制。",
                            None, "", details)
                        continue
                    value = float(raw_val)
                    if self.project.params.get("round_mode", "doc") == "doc":
                        value = _apply_doc_round(step.id, value)
                except Exception as exc:  # 除零等
                    error = str(exc)
                if value is not None:
                    subst = linear(step.formula, values=vals)
                    process = f"{subst} = {fmt_val(value)} {step.out_unit}".strip()
                else:
                    process = f"计算失败：{error}"
                status, ctext = None, ""
                if step.check is not None and value is not None:
                    try:
                        status, ctext = step.check(value, vals, self)
                    except Exception as exc:
                        status, ctext = None, f"校核失败：{exc}"
                self.results[step.id] = StepResult(value, error, process, status, ctext, details)
        self.computed = {}
        for key, fn in self.flow.computed.items():
            try:
                self.computed[key] = fn(self.results, self.project.params)
            except Exception:
                self.computed[key] = None

    def hours_from_cycles(self, cycles) -> float | None:
        """把直线往返循环寿命按运行速度/行程估算为工作小时数。

        往返一次行程 2S（mm），运行速度 v（mm/s）；小时 = 循环数×2S/(v×3600)。
        用于判定详情中展示轴承寿命与速度类参数的联动关系，不参与正式计算。
        """
        if not isinstance(cycles, (int, float)):
            return None
        v = float(self.project.params.get("v", 0) or 0)
        s = float(self.project.params.get("S", 0) or 0)
        if v <= 0 or s <= 0:
            return None
        return float(cycles) * 2 * s / (v * 3600)

    # ------------------------------------------------------------ 界面辅助
    def flow_section_of(self, step_id: str) -> str:
        for sec in self.flow.sections:
            for st in sec.steps:
                if st.id == step_id:
                    return sec.title
        return ""

    def step_formula(self, step: StepDef) -> Node:
        return step.formula_fn(self.project.params) if step.formula_fn else step.formula

    def step_title(self, step: StepDef) -> str:
        return step.title_fn(self.project.params) if step.title_fn else step.title

    def expr_html(self, step: StepDef) -> str:
        return html(Row([step.out_sym, Op("="), self.step_formula(step)]))

    def result_text(self, step: StepDef) -> str:
        r = self.results.get(step.id)
        if r is None or r.value is None:
            return "—"
        return f"{fmt_val(r.value)} {step.out_unit}".strip()