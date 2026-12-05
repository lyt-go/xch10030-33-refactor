"""设备校准状态分组的唯一统计口径（综合管理统计重构）。

重构前，综合管理看板（``cross_module.management_aggregate``）、模块状态快照
（``BaseModuleService.domain_snapshot``）、工作台指标卡（前端按状态位置取值）
和年报引用各自按状态字符串计数，存在三类问题：

1. ``已校准`` 与 ``合格`` 是相邻阶段，分组口径分散、容易重复或遗漏；
2. ``已停用`` 设备没有独立分组，工作台甚至把最后一个状态当成“不合格设备”，
   停用设备可能被并入不合格/合格口径；
3. 年报引用、外部核对轮次和面板分组不是同一函数，无法用同一轮设备记录复算。

本模块定义唯一的规范分组与复算函数，所有统计入口（综合看板、年报统计引用、
外部核对、发布复算、前端分组展示）都必须调用 :func:`equipment_group_stats`。

兼容性约定（任务要求“已发布统计字段和现有口径不变、状态名保持兼容”）：

- 公开字段名 ``total / qualified / unqualified / pending / abnormal`` 含义与旧版一致：
  ``qualified`` 只统计状态恰好为 ``合格`` 的记录，``unqualified`` 只统计 ``不合格``，
  ``pending`` 只统计 ``待校准``，``abnormal`` 取 ``abnormal`` 标记计数；
- 中文状态名一律不改名，``已停用`` 固定进入 ``decommissioned`` 分组，
  任何情况下都不会被计入 ``qualified``；
- 新增的 ``calibrated / decommissioned / groups`` 为追加字段，不改变旧字段数值口径。
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

#: 设备记录上标识校准轮次/批次的字段。
ROUND_FIELD = "轮次编号"
YEAR_FIELD = "年度"

#: 规范分组定义。顺序即面板分组展示顺序；每个分组对应一个既有中文状态名。
GROUP_DEFS: list[dict[str, str]] = [
    {"key": "qualified", "label": "合格", "status": "合格"},
    {"key": "unqualified", "label": "不合格", "status": "不合格"},
    {"key": "pending", "label": "待校准", "status": "待校准"},
    {"key": "calibrated", "label": "已校准", "status": "已校准"},
    {"key": "decommissioned", "label": "已停用", "status": "已停用"},
]

#: 状态名 → 规范分组键。
STATUS_GROUP: dict[str, str] = {g["status"]: g["key"] for g in GROUP_DEFS}

#: 对外公开的标量统计字段（含异常计数）。
PUBLIC_COUNT_KEYS = [
    "total",
    "qualified",
    "unqualified",
    "pending",
    "calibrated",
    "decommissioned",
    "other",
    "abnormal",
]

CLASSIFIER_VERSION = "equipment_groups/v1"

#: 轮次元数据。轮次的设备记录保存在 ``equipment_calib`` 中，以 ``轮次编号`` 区分；
#: 2025 已发布轮次的记录快照随年报冻结引用保存（见 workflow_seed）。
ROUND_META: dict[str, dict[str, Any]] = {
    "EQ-2026-R1": {
        "round_id": "EQ-2026-R1",
        "year": "2026",
        "round_no": 1,
        "title": "2026年度设备校准第一轮（年报初稿引用轮）",
        "batch": "CAL-BATCH-2026-R1",
        "caliber_time": "2026-09-30T18:00:00+08:00",
        "kind": "draft",
        "kind_label": "前期初稿轮",
        "note": "年度报告初稿作为引用核对稿送外部管理部门时采用的前期轮次，6台设备数据完整、可按年度使用。",
    },
    "EQ-2026-R2": {
        "round_id": "EQ-2026-R2",
        "year": "2026",
        "round_no": 2,
        "title": "2026年度设备校准第二轮（批次更新·迟到合格证明补齐轮）",
        "batch": "CAL-BATCH-2026-R2",
        "caliber_time": "2026-12-02T16:30:00+08:00",
        "kind": "supplemented",
        "kind_label": "补齐更新轮",
        "note": "设备更新到另一批次；拉曼光谱仪迟到的合格证明于2026-12-02到达；原约定停用的旧热分析仪按约定继续单列已停用分组。",
    },
    "EQ-2025-R1": {
        "round_id": "EQ-2025-R1",
        "year": "2025",
        "round_no": 1,
        "title": "2025年度设备校准第一轮（2025年报发布采用轮）",
        "batch": "CAL-BATCH-2025",
        "caliber_time": "2026-01-10T12:00:00+08:00",
        "kind": "published_frozen",
        "kind_label": "已发布冻结轮",
        "note": "2025年度年报发布时实际采用的轮次，来源与数值已随报告冻结；后续校准不能使该报告数发生变化。",
    },
}


def classify_status(status: Any) -> str:
    """把原始状态名归入规范分组键；未知状态归入 ``other``，保证分组可Partition。"""
    return STATUS_GROUP.get(str(status or ""), "other")


def canonical_fingerprint(rows: list[dict[str, Any]]) -> str:
    """对一轮设备记录做稳定指纹，供统计引用与复算核对来源是否同一轮数据。"""
    canonical = [
        {key: row.get(key) for key in sorted(row.keys())}
        for row in sorted(rows, key=lambda r: int(r.get("id", 0) or 0))
    ]
    payload = {"classifier": CLASSIFIER_VERSION, "rows": canonical}
    digest = hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()
    return f"sha256:{digest}"


def equipment_group_stats(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """对同一轮设备记录计算规范分组统计。

    返回 ``values``（标量计数，键与公开字段一致）、``groups``（带 id 清单的分组）
    和 ``fingerprint``。合格/不合格/异常全部来自这同一份 ``rows``，可直接复算。
    """
    rows = list(rows)
    counts = {g["key"]: 0 for g in GROUP_DEFS}
    ids: dict[str, list[Any]] = {g["key"]: [] for g in GROUP_DEFS}
    other_count = 0
    other_ids: list[Any] = []
    abnormal_ids: list[Any] = []

    for row in rows:
        key = classify_status(row.get("status"))
        rid = row.get("id")
        if key == "other":
            other_count += 1
            other_ids.append(rid)
        else:
            counts[key] += 1
            ids[key].append(rid)
        if row.get("abnormal"):
            abnormal_ids.append(rid)

    groups = [
        {
            "key": g["key"],
            "label": g["label"],
            "status": g["status"],
            "count": counts[g["key"]],
            "ids": list(ids[g["key"]]),
        }
        for g in GROUP_DEFS
    ]
    values: dict[str, Any] = {
        "total": len(rows),
        "qualified": counts["qualified"],
        "unqualified": counts["unqualified"],
        "pending": counts["pending"],
        "calibrated": counts["calibrated"],
        "decommissioned": counts["decommissioned"],
        "other": other_count,
        "abnormal": len(abnormal_ids),
        "abnormal_ids": abnormal_ids,
        "other_ids": other_ids,
    }
    return {
        "values": values,
        "groups": groups,
        "fingerprint": canonical_fingerprint(rows),
        "classifier": CLASSIFIER_VERSION,
    }


def public_group_block(
    stats: dict[str, Any],
    *,
    recent: list[dict[str, Any]] | None = None,
    round_id: str | None = None,
    scope: str = "ledger",
) -> dict[str, Any]:
    """把规范统计转成既有综合看板的公开字段块（字段名/口径兼容）。"""
    values = stats["values"]
    block: dict[str, Any] = {
        "scope": scope,
        "round_id": round_id,
        "total": values["total"],
        "qualified": values["qualified"],
        "unqualified": values["unqualified"],
        "pending": values["pending"],
        "calibrated": values["calibrated"],
        "decommissioned": values["decommissioned"],
        "abnormal": values["abnormal"],
        "abnormal_ids": values["abnormal_ids"],
        "groups": [
            {"key": g["key"], "label": g["label"], "count": g["count"]}
            for g in stats["groups"]
        ],
        "fingerprint": stats["fingerprint"],
        "classifier": stats.get("classifier", CLASSIFIER_VERSION),
    }
    if recent is not None:
        block["recent"] = recent
    return block


def group_counts_only(stats: dict[str, Any]) -> dict[str, int]:
    """提取可冻结/可比对的标量计数（不含 id 清单）。"""
    return {key: int(stats["values"].get(key, 0)) for key in PUBLIC_COUNT_KEYS}
