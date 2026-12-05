"""年报统计引用 / 外部核对 / 培训页签页接续的工作流存储。

与业务模块的 ``modules`` 表共用同一个 SQLite 文件，但使用独立的
``workflow_collections`` 表，因此不会改变 18 个业务模块的枚举、健康面板和
运营概览口径。工作流集合包括：

- ``stats_references``      年报统计引用（锁定某一设备轮次的分组数值+记录快照+指纹）
- ``review_cases``          对同一稿件的外部管理部门核对案件（外发/回签/校准更新/联合提交）
- ``training_signoffs``     管理部门已核对的培训页签字凭据（可转移接续）
- ``credential_transfers``  培训凭据跨轮次转移记录
- ``supplementary_reviews`` 不同口径时点的补审结果
- ``equipment_round_packages`` 运行期登记的额外设备轮次包（种子轮次在 equipment_calib 中）

种子数据把任务场景的初始状态一次性落库：2025 已发布年报的冻结引用、
2026 初稿（报告 id=2）引用的 R1 轮、已外发核对案件、管理部门已核对待回送的培训页。
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone, timedelta
from typing import Any, Iterator

from app.store import store
from app.services.equipment_stats import (
    ROUND_FIELD,
    ROUND_META,
    equipment_group_stats,
    group_counts_only,
)

TZ_CN = timezone(timedelta(hours=8))

COLLECTIONS = [
    "stats_references",
    "review_cases",
    "training_signoffs",
    "credential_transfers",
    "supplementary_reviews",
    "equipment_round_packages",
]

TABLE_SQL = (
    "CREATE TABLE IF NOT EXISTS workflow_collections ("
    "name TEXT PRIMARY KEY, records TEXT NOT NULL)"
)


def now_cn() -> str:
    """业务口径时间：东八区 ISO 秒级时间戳。"""
    return datetime.now(TZ_CN).isoformat(timespec="seconds")


# ── 2025 已发布年报冻结引用所用的设备轮次快照（EQ-2025-R1，8 台）──────────
FROZEN_2025_ROUND_RECORDS: list[dict[str, Any]] = [
    {"id": 101, "status": "合格", "pending": False, "abnormal": False,
     "设备名称": "X射线荧光光谱仪(XRF)", "设备型号": "Bruker Tracer 5i",
     "校准参数": "元素定量精度±5%", "校准结果": "通过", "校准单位": "省计量科学研究院",
     "校准人": "赵工程师", "校准日期": "2025-03-12", "备注说明": "2025年度首轮校准",
     "年度": "2025", ROUND_FIELD: "EQ-2025-R1"},
    {"id": 102, "status": "合格", "pending": False, "abnormal": False,
     "设备名称": "扫描电子显微镜(SEM)", "设备型号": "JEOL JSM-IT500",
     "校准参数": "放大倍率标定、EDS定量", "校准结果": "通过", "校准单位": "日立科学仪器",
     "校准人": "日立工程师", "校准日期": "2025-04-08", "备注说明": "半年检合格",
     "年度": "2025", ROUND_FIELD: "EQ-2025-R1"},
    {"id": 103, "status": "合格", "pending": False, "abnormal": False,
     "设备名称": "热释光测年仪(TL)", "设备型号": "Riso TL-DA-20",
     "校准参数": "剂量率标定、本底扣除", "校准结果": "通过", "校准单位": "中国计量院",
     "校准人": "孙工程师", "校准日期": "2025-05-16", "备注说明": "年度校准合格",
     "年度": "2025", ROUND_FIELD: "EQ-2025-R1"},
    {"id": 104, "status": "不合格", "pending": True, "abnormal": True,
     "设备名称": "拉曼光谱仪(Raman)", "设备型号": "Renishaw inVia",
     "校准参数": "波数精度±2cm⁻¹", "校准结果": "波数偏差5cm⁻¹不通过",
     "校准单位": "雷尼绍中国", "校准人": "雷尼绍工程师",
     "校准日期": "2025-09-02", "备注说明": "需维修后复校",
     "年度": "2025", ROUND_FIELD: "EQ-2025-R1"},
    {"id": 105, "status": "合格", "pending": False, "abnormal": False,
     "设备名称": "恒温恒湿箱", "设备型号": "Binder KBF240",
     "校准参数": "温度±0.5°C 湿度±3%RH", "校准结果": "通过", "校准单位": "市计量测试所",
     "校准人": "钱工", "校准日期": "2025-05-20", "备注说明": "年度校准有效",
     "年度": "2025", ROUND_FIELD: "EQ-2025-R1"},
    {"id": 106, "status": "合格", "pending": False, "abnormal": False,
     "设备名称": "气相色谱仪(GC)", "设备型号": "Agilent 7890B",
     "校准参数": "保留时间重复性、检出限", "校准结果": "通过", "校准单位": "省计量科学研究院",
     "校准人": "赵工程师", "校准日期": "2025-06-11", "备注说明": "有机分析用",
     "年度": "2025", ROUND_FIELD: "EQ-2025-R1"},
    {"id": 107, "status": "合格", "pending": False, "abnormal": False,
     "设备名称": "紫外分光光度计", "设备型号": "Shimadzu UV-2600",
     "校准参数": "波长准确度、吸光度线性", "校准结果": "通过", "校准单位": "市计量测试所",
     "校准人": "钱工", "校准日期": "2025-07-03", "备注说明": "颜料分析配套",
     "年度": "2025", ROUND_FIELD: "EQ-2025-R1"},
    {"id": 108, "status": "已停用", "pending": False, "abnormal": True,
     "设备名称": "旧热分析仪(TGA)", "设备型号": "TA Instruments Q500",
     "校准参数": "温度标定", "校准结果": "停用报废", "校准单位": "-", "校准人": "-",
     "校准日期": "", "备注说明": "设备老化损坏，按原约定报停并保留在已停用分组",
     "年度": "2025", ROUND_FIELD: "EQ-2025-R1"},
]

SEED_SIGNOFFS: list[dict[str, Any]] = [
    {
        "signoff_id": "TS-2026-TR01-P1",
        "training_id": 1,
        "training_topic": "青铜器修复基础技法",
        "training_date": "2026-08-10",
        "page_ref": "TRAIN-PAGE-2026-0810-P1",
        "page_title": "培训页（学员签到与考核记录页）",
        "verified_by": "外部管理部门",
        "verifier": "周衡（外部管理部门培训页核对员）",
        "status": "已核对待回送",
        "verified_at": "2026-09-28T15:20:00+08:00",
        "signed_at": "2026-09-28T15:20:00+08:00",
        "signature": "周衡 核对签字（外部管理部门培训页核对专用章）",
        "caliber_time": "2026-09-28T15:20:00+08:00",
        "linked_case_id": "EXT-2026-AR02",
        "credential_type": "培训页核对签字凭据",
        "continuation_status": "待回送接续",
        "note": "管理部门此前已完成该培训页核对并签字；签字件在回送年报核对件时一并送回，凭据可跨轮次转移接续。",
        "transfer": None,
    }
]

SEED_CASES: list[dict[str, Any]] = [
    {
        "case_id": "EXT-2026-AR02",
        "report_id": 2,
        "report_year": "2026年度",
        "report_title": "2026年度保护年报（前三季度初稿）",
        "channel": "外部管理部门",
        "purpose": "仅供引用核对（初稿引用轮随稿外发，不作为发布依据）",
        "status": "已外发·待回签",
        "stage": "draft_sent",
        "created_at": "2026-09-30T18:05:00+08:00",
        "primary_ref_id": "STAT-2026-AR02-R1",
        "round_id": "EQ-2026-R1",
        "signoff_ids": ["TS-2026-TR01-P1"],
        "returned_signoff_ids": [],
        "submissions": [
            {
                "submission_id": "SUB-2026-AR02-01",
                "kind": "draft_reference",
                "ref_id": "STAT-2026-AR02-R1",
                "round_id": "EQ-2026-R1",
                "submitted_at": "2026-09-30T18:05:00+08:00",
                "note": "年度报告初稿把作为初稿的设备轮次送给外部管理部门；双方确认仅供引用核对。",
            }
        ],
        "calibration_updates": [],
        "joint_submissions": [],
        "supplementary_review_ids": [],
        "timeline": [
            {"at": "2026-09-28T15:20:00+08:00", "actor": "外部管理部门·周衡",
             "type": "training_verified",
             "text": "管理部门完成培训页核对并签字（TS-2026-TR01-P1），签字页待随回函送回"},
            {"at": "2026-09-30T17:40:00+08:00", "actor": "编制人·刘馆长",
             "type": "reference_created",
             "text": "生成年报统计引用 STAT-2026-AR02-R1，锁定设备轮次 EQ-2026-R1 的合格/不合格/异常分组数值与指纹"},
            {"at": "2026-09-30T18:05:00+08:00", "actor": "编制人·刘馆长",
             "type": "external_sent",
             "text": "2026年度年报初稿连同统计引用送外部管理部门核对，约定仅供引用核对"},
        ],
    }
]


def _build_reference(
    *,
    ref_id: str,
    report_id: int,
    report_year: str,
    round_id: str,
    records: list[dict[str, Any]],
    created_by: str,
    created_at: str,
    status: str,
    note: str,
    source: str,
) -> dict[str, Any]:
    stats = equipment_group_stats(records)
    meta = ROUND_META.get(round_id, {"title": round_id, "caliber_time": created_at, "year": ""})
    return {
        "ref_id": ref_id,
        "report_id": report_id,
        "report_year": report_year,
        "year": meta.get("year", ""),
        "round_id": round_id,
        "round_title": meta.get("title", round_id),
        "caliber_time": meta.get("caliber_time", created_at),
        "classifier": stats["classifier"],
        "source": source,
        "created_by": created_by,
        "created_at": created_at,
        "status": status,
        "note": note,
        "values": group_counts_only(stats),
        "abnormal_ids": stats["values"]["abnormal_ids"],
        "groups": [{"key": g["key"], "label": g["label"], "count": g["count"]} for g in stats["groups"]],
        "record_ids": [r.get("id") for r in records],
        "records_snapshot": json.loads(json.dumps(records, ensure_ascii=False)),
        "fingerprint": stats["fingerprint"],
    }


def build_seed_collections() -> dict[str, list[dict[str, Any]]]:
    """构造初始工作流集合（R1 引用取自 equipment_calib 中真实的 R1 记录）。"""
    equipment_rows = store.rows("equipment_calib")
    r1_records = [r for r in equipment_rows if str(r.get(ROUND_FIELD, "")) == "EQ-2026-R1"]
    if not r1_records:  # 兼容旧种子库：没有轮次标记时把全部设备视为 R1
        r1_records = list(equipment_rows)

    ref_r1 = _build_reference(
        ref_id="STAT-2026-AR02-R1",
        report_id=2,
        report_year="2026年度",
        round_id="EQ-2026-R1",
        records=r1_records,
        created_by="刘馆长（年度报告编制人）",
        created_at="2026-09-30T17:40:00+08:00",
        status="初稿引用·已外发核对",
        note="2026年度年报初稿采用的前期设备轮次统计引用；随初稿送外部管理部门，仅供引用核对。",
        source="equipment_calib#轮次编号=EQ-2026-R1",
    )
    ref_2025 = _build_reference(
        ref_id="STAT-2025-AR01-FROZEN",
        report_id=1,
        report_year="2025年度",
        round_id="EQ-2025-R1",
        records=FROZEN_2025_ROUND_RECORDS,
        created_by="高教授（年度报告编制人）",
        created_at="2026-01-15T10:30:00+08:00",
        status="已发布冻结",
        note="2025年度年报审核发布时真实采用的设备轮次来源及数值；发布后冻结，后续校准不得改变该报告数。",
        source="workflow_seed#frozen_snapshot=EQ-2025-R1",
    )
    # 发布采用信息直接挂在冻结引用上，便于“用已发布报告复算”。
    ref_2025["adopted_at"] = "2026-01-15T10:30:00+08:00"
    ref_2025["adopted_by"] = "年度报告审核发布流程"

    return {
        "stats_references": [ref_r1, ref_2025],
        "review_cases": json.loads(json.dumps(SEED_CASES, ensure_ascii=False)),
        "training_signoffs": json.loads(json.dumps(SEED_SIGNOFFS, ensure_ascii=False)),
        "credential_transfers": [],
        "supplementary_reviews": [],
        "equipment_round_packages": [],
    }


class WorkflowDB:
    """workflow_collections 表的读写；一次 ``edit`` 事务内可原子改多个集合与模块行。"""

    def __init__(self) -> None:
        self.path = store.path
        with closing(self.connect()) as db, db:
            db.execute(TABLE_SQL)
            for name, rows in build_seed_collections().items():
                db.execute(
                    "INSERT OR IGNORE INTO workflow_collections (name, records) VALUES (?,?)",
                    (name, json.dumps(rows, ensure_ascii=False)),
                )
        self._ensure_report_pointers()

    def connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path, timeout=10)

    @staticmethod
    def _load(db: sqlite3.Connection, name: str) -> list[dict[str, Any]]:
        row = db.execute(
            "SELECT records FROM workflow_collections WHERE name=?", (name,)
        ).fetchone()
        return json.loads(row[0]) if row else []

    def load_all(self) -> dict[str, list[dict[str, Any]]]:
        with closing(self.connect()) as db:
            db.execute(TABLE_SQL)
            return {name: self._load(db, name) for name in COLLECTIONS}

    @contextmanager
    def edit(self) -> Iterator[tuple[sqlite3.Connection, dict[str, list[dict[str, Any]]]]]:
        with closing(self.connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(TABLE_SQL)
            collections = {name: self._load(db, name) for name in COLLECTIONS}
            try:
                yield db, collections
            except Exception:
                db.rollback()
                raise
            for name, rows in collections.items():
                db.execute(
                    "INSERT INTO workflow_collections (name, records) VALUES (?,?) "
                    "ON CONFLICT(name) DO UPDATE SET records=excluded.records",
                    (name, json.dumps(rows, ensure_ascii=False)),
                )

    # ── 业务模块（modules 表）行的同事务读写 ──
    @staticmethod
    def module_rows(db: sqlite3.Connection, module: str) -> list[dict[str, Any]]:
        row = db.execute("SELECT records FROM modules WHERE name=?", (module,)).fetchone()
        return json.loads(row[0]) if row else []

    @staticmethod
    def save_module_rows(db: sqlite3.Connection, module: str, rows: list[dict[str, Any]]) -> None:
        db.execute(
            "UPDATE modules SET records=? WHERE name=?",
            (json.dumps(rows, ensure_ascii=False), module),
        )

    def find_report(self, db: sqlite3.Connection, report_id: int) -> dict[str, Any] | None:
        for row in self.module_rows(db, "annual_report"):
            if int(row.get("id", 0)) == int(report_id):
                return row
        return None

    def _ensure_report_pointers(self) -> None:
        """把种子引用指针补到年报行上（仅在缺失时写入，不覆盖场景推进结果）。"""
        seed = build_seed_collections()
        ref_r1 = next(r for r in seed["stats_references"] if r["ref_id"] == "STAT-2026-AR02-R1")
        ref_2025 = next(r for r in seed["stats_references"] if r["ref_id"] == "STAT-2025-AR01-FROZEN")
        with closing(self.connect()) as db, db:
            rows = self.module_rows(db, "annual_report")
            changed = False
            for row in rows:
                if int(row.get("id", 0)) == 1 and not row.get("published_stats_ref"):
                    row["published_ref_id"] = ref_2025["ref_id"]
                    row["published_stats_ref"] = json.loads(json.dumps(ref_2025, ensure_ascii=False))
                    changed = True
                if int(row.get("id", 0)) == 2 and not row.get("selected_ref_id"):
                    row["selected_ref_id"] = ref_r1["ref_id"]
                    row["stats_reference_ids"] = [ref_r1["ref_id"]]
                    changed = True
            if changed:
                self.save_module_rows(db, "annual_report", rows)


wf_db = WorkflowDB()
