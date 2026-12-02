# -*- coding: utf-8 -*-
"""项目模型与持久化。每个电缸项目一个 JSON 文件，独立管理。"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import uuid


def app_root() -> str:
    """程序根目录：打包后为 exe 所在目录，开发时为仓库根目录。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def projects_dir() -> str:
    d = os.path.join(app_root(), "projects")
    os.makedirs(d, exist_ok=True)
    return d


def _safe_name(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|]', "_", name).strip() or "未命名项目"


class Project:
    def __init__(self, meta: dict, params: dict, overrides: dict, path: str | None = None):
        self.meta = meta
        self.params = params
        self.overrides = overrides
        self.path = path

    # ------------------------------------------------------------ 基本属性
    @property
    def name(self) -> str:
        return self.meta.get("name", "未命名项目")

    @property
    def code(self) -> str:
        return self.meta.get("code", "")

    @property
    def screw_type(self) -> str:
        return self.meta.get("screw_type", "inverted_prs")

    # ------------------------------------------------------------ 创建
    @classmethod
    def create(cls, name: str, code: str, screw_type: str) -> "Project":
        from .formulas import build_flow
        flow = build_flow(screw_type, {})
        params = {}
        for _, pdefs in flow.param_groups:
            for p in pdefs:
                if not p.computed:
                    params[p.key] = p.default
        # 轴承默认型号
        params.setdefault("brg_category", "deep_groove")
        params.setdefault("brg_model", "6005")
        params.setdefault("brg_free_model", "6805")
        now = time.strftime("%Y-%m-%d %H:%M:%S")
        meta = {"id": uuid.uuid4().hex[:12], "name": name, "code": code,
                "screw_type": screw_type, "created": now, "modified": now, "notes": ""}
        proj = cls(meta, params, {})
        proj.path = os.path.join(projects_dir(), f"{_safe_name(name)}_{meta['id']}.json")
        proj.save()
        return proj

    # ------------------------------------------------------------ 读写
    def to_dict(self) -> dict:
        """项目模板字典（导入/导出共用同一模板）。"""
        return {"schema_version": 1, "meta": self.meta,
                "params": self.params, "overrides": self.overrides}

    def save(self):
        self.meta["modified"] = time.strftime("%Y-%m-%d %H:%M:%S")
        data = self.to_dict()
        if not self.path:
            self.path = os.path.join(projects_dir(),
                                     f"{_safe_name(self.name)}_{self.meta.get('id', uuid.uuid4().hex[:12])}.json")
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    @classmethod
    def load(cls, path: str) -> "Project":
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        proj = cls(data.get("meta", {}), data.get("params", {}), data.get("overrides", {}), path)
        # 补齐新版本新增参数
        from .formulas import build_flow
        flow = build_flow(proj.screw_type, proj.params)
        for _, pdefs in flow.param_groups:
            for p in pdefs:
                if not p.computed and p.key not in proj.params:
                    proj.params[p.key] = p.default
        return proj

    def delete_file(self):
        if self.path and os.path.exists(self.path):
            os.remove(self.path)

    def duplicate(self) -> "Project":
        import copy
        meta = copy.deepcopy(self.meta)
        meta["id"] = uuid.uuid4().hex[:12]
        meta["name"] = self.name + " - 副本"
        meta["created"] = meta["modified"] = time.strftime("%Y-%m-%d %H:%M:%S")
        proj = Project(meta, copy.deepcopy(self.params), copy.deepcopy(self.overrides))
        proj.path = os.path.join(projects_dir(), f"{_safe_name(meta['name'])}_{meta['id']}.json")
        proj.save()
        return proj


def list_projects() -> list[Project]:
    out = []
    d = projects_dir()
    for fn in os.listdir(d):
        if fn.lower().endswith(".json"):
            try:
                out.append(Project.load(os.path.join(d, fn)))
            except Exception:
                continue
    out.sort(key=lambda p: p.meta.get("modified", ""), reverse=True)
    return out


def import_project(path: str) -> Project:
    """按项目模板 JSON 导入：校验类型后以新 id 创建独立项目并带入全部数值。"""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or "params" not in data:
        raise ValueError("不是有效的项目模板文件（缺少 params 字段）。")
    from .formulas import SCREW_TYPES, build_flow
    meta = dict(data.get("meta", {}))
    st = meta.get("screw_type", "inverted_prs")
    if st not in SCREW_TYPES:
        raise ValueError(f"未知丝杆电缸类型：{st}")
    meta["id"] = uuid.uuid4().hex[:12]
    meta["name"] = meta.get("name") or "导入项目"
    meta["created"] = meta["modified"] = time.strftime("%Y-%m-%d %H:%M:%S")
    proj = Project(meta, dict(data.get("params", {})), dict(data.get("overrides", {})))
    flow = build_flow(st, proj.params)
    for _, pdefs in flow.param_groups:
        for p in pdefs:
            if not p.computed and p.key not in proj.params:
                proj.params[p.key] = p.default
    proj.path = os.path.join(projects_dir(), f"{_safe_name(proj.name)}_{meta['id']}.json")
    proj.save()
    return proj