# -*- coding: utf-8 -*-
"""公式抽象语法树（AST）与多目标渲染。

同一棵公式树可渲染为：
- linear()  : 纯文本线性表达式（用于“计算过程”代入数值）
- html()    : 带上下标的富文本（用于界面显示）
- omml()    : Word 原生数学公式 XML（用于 docx 导出，效果接近 MathType）

设计目标：公式形态与机械设计中丝杠副/轴承校核的通用表达式一致。
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from xml.sax.saxutils import escape

_SUP_MAP = str.maketrans("0123456789+-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻")


def sup_text(s: str) -> str:
    """把 10 的指数转成 Unicode 上标，如 -3 -> ⁻³"""
    return str(s).translate(_SUP_MAP)


def fmt_val(x, sig: int = 5) -> str:
    """工程数值格式化，优先遵循全局“保留小数位”设置：
    设置小数位 d 时：普通数保留至多 d 位小数；|x|≥10⁶ 或 <10⁻³ 用科学计数（尾数 d 位小数）。
    未设置时按有效数字 sig 位格式化。
    """
    if x is None:
        return "?"
    if isinstance(x, str):
        return x
    if x == 0:
        return "0"
    from . import settings
    dec = settings.decimals()
    ax = abs(x)
    if ax >= 1e6 or ax < 1e-3:
        e = math.floor(math.log10(ax))
        m = x / (10 ** e)
        nd = dec if dec is not None else sig - 1
        ms = f"{m:.{nd}f}".rstrip("0").rstrip(".")
        if ms in ("1", "-1"):
            return ("-" if ms == "-1" else "") + f"10{sup_text(e)}"
        return f"{ms}×10{sup_text(e)}"
    if dec is not None:
        r = round(x, dec)
        # 小量（如导程换算后的 0.003 m）按小数位修约会变成 0，
        # 此时改用有效数字显示，避免代入过程出现误导性的 "×0"。
        if r == 0.0 and abs(x) > 0:
            nd = max(sig - 1, 1)
            s = f"{x:.{nd}g}"
            return s
        if r == int(r):
            return str(int(r))
        return f"{r:.{dec}f}".rstrip("0").rstrip(".")
    d = sig - 1 - math.floor(math.log10(ax))
    r = round(x, d)
    if r == int(r):
        return str(int(r))
    return f"{r:.{max(d, 0)}f}".rstrip("0").rstrip(".")


# ---------------------------------------------------------------- AST 节点
class Node:
    pass


@dataclass
class Row(Node):
    children: list


@dataclass
class Sym(Node):
    base: str
    sub: str | None = None
    sup: str | None = None
    key: str | None = None  # 代入数值时的输入键


@dataclass
class Num(Node):
    text: str


@dataclass
class Op(Node):
    text: str


@dataclass
class Frac(Node):
    num: Node
    den: Node


@dataclass
class Paren(Node):
    child: Node


@dataclass
class Sup(Node):
    base: Node
    sup: str


def R(*children) -> Row:
    return Row(list(children))


def S(base, sub=None, sup=None, key=None) -> Sym:
    return Sym(base, sub, sup, key)


def N(text) -> Num:
    return Num(str(text))


def O(text) -> Op:
    return Op(text)


def F(num, den) -> Frac:
    return Frac(num, den)


def P(child) -> Paren:
    return Paren(child)


_ADDOPS = {"+", "−", "-", "+"}

# 数学函数名：其后紧跟括号/变量时表示函数调用，不是隐式乘法
_FUNC_NAMES = {"arctan", "cos", "sin", "tan", "cot", "ln", "log", "exp", "sqrt", "max", "min"}


def _is_additive(node: Node) -> bool:
    if isinstance(node, Row):
        return any(isinstance(c, Op) and c.text in _ADDOPS for c in node.children)
    return False


def _is_value_node(node: Node) -> bool:
    """可参与隐式乘法的"值"节点；函数名不算值节点。"""
    if isinstance(node, Num):
        return node.text not in _FUNC_NAMES
    return isinstance(node, (Sym, Frac, Paren, Sup))


# ---------------------------------------------------------------- 线性文本
def linear(node: Node, values: dict | None = None) -> str:
    if isinstance(node, Row):
        # 相邻值节点之间补乘号，避免代入数值后 "1.2" 与 "1.7" 粘连成 "1.21.7"
        parts: list[str] = []
        prev_value = False
        for c in node.children:
            value = _is_value_node(c)
            if parts and prev_value and value:
                parts.append("×")
            parts.append(linear(c, values))
            prev_value = value
        return "".join(parts)
    if isinstance(node, Sym):
        if values is not None and node.key is not None and node.key in values:
            v = values[node.key]
            s = fmt_val(v)
            if isinstance(v, (int, float)) and v < 0:
                s = f"({s})"
            return s
        s = node.base
        if node.sub:
            s += f"_{node.sub}"
        if node.sup:
            s += f"^{node.sup}" if not node.sup.lstrip("-").isdigit() else sup_text(node.sup)
        return s
    if isinstance(node, Num):
        return node.text
    if isinstance(node, Op):
        return node.text
    if isinstance(node, Frac):
        nl = linear(node.num, values)
        dl = linear(node.den, values)
        if _is_additive(node.num):
            nl = f"({nl})"
        if _is_additive(node.den) or isinstance(node.den, Row) or any(c in dl for c in "×/+−"):
            dl = f"({dl})"
        return f"{nl}/{dl}"
    if isinstance(node, Paren):
        return f"({linear(node.child, values)})"
    if isinstance(node, Sup):
        b = linear(node.base, values)
        s = node.sup
        return f"{b}{sup_text(s) if s.lstrip('-').isdigit() else '^(' + s + ')'}"
    return ""


# ---------------------------------------------------------------- 界面富文本
def html(node: Node, values: dict | None = None) -> str:
    if isinstance(node, Row):
        return "".join(html(c, values) for c in node.children)
    if isinstance(node, Sym):
        if values is not None and node.key is not None and node.key in values:
            return escape(fmt_val(values[node.key]))
        s = f"<i>{escape(node.base)}</i>"
        if node.sub:
            s += f"<sub>{escape(node.sub)}</sub>"
        if node.sup:
            s += f"<sup>{escape(node.sup)}</sup>"
        return s
    if isinstance(node, Num):
        return escape(node.text)
    if isinstance(node, Op):
        t = node.text
        if t in ("=", "≤", "≥", "<", ">"):
            return f" {escape(t)} "
        return escape(t)
    if isinstance(node, Frac):
        nl = html(node.num, values)
        dl = html(node.den, values)
        if _is_additive(node.num):
            nl = f"({nl})"
        if _is_additive(node.den) or isinstance(node.den, Row) or "×" in dl:
            dl = f"({dl})"
        return f"{nl} / {dl}"
    if isinstance(node, Paren):
        return f"({html(node.child, values)})"
    if isinstance(node, Sup):
        return f"{html(node.base, values)}<sup>{escape(node.sup)}</sup>"
    return ""


# ---------------------------------------------------------------- Word OMML
def _run(text: str) -> str:
    return f'<m:r><m:t xml:space="preserve">{escape(text)}</m:t></m:r>'


def omml(node: Node) -> str:
    """生成 m: 命名空间下的 OMML 片段（不含 m:oMath 外壳）。"""
    if isinstance(node, Row):
        return "".join(omml(c) for c in node.children)
    if isinstance(node, Sym):
        base = _run(node.base)
        if node.sub and node.sup:
            return (f"<m:sSubSup><m:e>{base}</m:e>"
                    f"<m:sub>{_run(node.sub)}</m:sub>"
                    f"<m:sup>{_run(node.sup)}</m:sup></m:sSubSup>")
        if node.sub:
            return f"<m:sSub><m:e>{base}</m:e><m:sub>{_run(node.sub)}</m:sub></m:sSub>"
        if node.sup:
            return f"<m:sSup><m:e>{base}</m:e><m:sup>{_run(node.sup)}</m:sup></m:sSup>"
        return base
    if isinstance(node, (Num, Op)):
        return _run(node.text)
    if isinstance(node, Frac):
        return f"<m:f><m:num>{omml(node.num)}</m:num><m:den>{omml(node.den)}</m:den></m:f>"
    if isinstance(node, Paren):
        return f"<m:d><m:e>{omml(node.child)}</m:e></m:d>"
    if isinstance(node, Sup):
        return f"<m:sSup><m:e>{omml(node.base)}</m:e><m:sup>{_run(node.sup)}</m:sup></m:sSup>"
    return ""