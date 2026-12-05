"""年报统计引用与外部核对工作流领域服务。

把任务场景落成可复算、可接续、可冻结的业务流程：

1. 编制人把某一设备轮次（R1 初稿轮）生成“年报统计引用”，引用锁定该轮记录的
   规范分组数值、记录快照与指纹，随初稿发外部管理部门，仅供引用核对；
2. 外部管理部门此前已核对的培训页签字回送后，培训页凭据保持有效、可继续办理；
3. 设备更新到另一批次（R2）并收到迟到合格证明后，可对同一稿件联合提交
   “校准更新 + 原审核回签”；
4. 已复核培训凭据可转移到更新轮次，并取得不同口径时点的补审结果；
5. 年报审核发布必须真实采用某条统计引用：发布时把来源与数值冻结进报告行，
   之后任何校准/轮次变化都不改变该报告数；已发布报告可用冻结快照复算。

所有设备分组都走 :mod:`app.services.equipment_stats` 的同一函数，
保证同一次年报的合格/不合格/异常关联数据能用同一轮设备记录复算。
"""
from __future__ import annotations

import copy
from typing import Any

from app.store import store
from app.workflow_db import (
    COLLECTIONS,
    WorkflowDB,
    now_cn,
    wf_db,
)
from app.services.equipment_stats import (
    ROUND_FIELD,
    ROUND_META,
    equipment_group_stats,
    group_counts_only,
)


class WorkflowError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


# ── 读取与轮次解析 ─────────────────────────────────────────────────


def _round_records(
    round_id: str,
    *,
    equipment_rows: list[dict[str, Any]] | None = None,
    collections: dict[str, list[dict[str, Any]]] | None = None,
) -> tuple[list[dict[str, Any]], str]:
    """按轮次编号解析“同一轮设备记录”。

    优先级：equipment_calib 中带 ``轮次编号`` 的台账记录 → 运行期登记的轮次包
    → 统计引用里冻结的记录快照（如 2025 已发布轮）。
    """
    equipment = equipment_rows if equipment_rows is not None else store.rows("equipment_calib")
    tagged = [r for r in equipment if str(r.get(ROUND_FIELD, "")) == round_id]
    if tagged:
        return tagged, "equipment_calib"

    coll = collections if collections is not None else wf_db.load_all()
    for pkg in coll.get("equipment_round_packages", []):
        if pkg.get("round_id") == round_id:
            return list(pkg.get("records", [])), "equipment_round_package"

    for ref in coll.get("stats_references", []):
        if ref.get("round_id") == round_id and ref.get("records_snapshot"):
            return list(ref["records_snapshot"]), "frozen_reference_snapshot"

    return [], "missing"


def _round_summary(round_id: str, records: list[dict[str, Any]], source: str,
                   package: dict[str, Any] | None = None) -> dict[str, Any]:
    stats = equipment_group_stats(records)
    meta = dict(ROUND_META.get(round_id, {"round_id": round_id, "title": round_id}))
    if package:
        for key in ("year", "round_no", "title", "batch", "caliber_time", "kind", "kind_label", "note"):
            if package.get(key) not in (None, ""):
                meta[key] = package[key]
    meta.update({
        "round_id": round_id,
        "source": source,
        "complete": bool(records),
        "record_count": len(records),
        "values": group_counts_only(stats),
        "groups": [{"key": g["key"], "label": g["label"], "count": g["count"]}
                   for g in stats["groups"]],
        "fingerprint": stats["fingerprint"],
        "classifier": stats["classifier"],
    })
    return meta


def _package_for(round_id: str, coll: dict[str, list[dict[str, Any]]]) -> dict[str, Any] | None:
    return next((p for p in coll.get("equipment_round_packages", []) if p.get("round_id") == round_id), None)


def list_rounds(year: str | None = None) -> list[dict[str, Any]]:
    coll = wf_db.load_all()
    equipment = store.rows("equipment_calib")
    ids: list[str] = list(ROUND_META.keys())
    ids.extend(str(r.get(ROUND_FIELD)) for r in equipment if r.get(ROUND_FIELD))
    ids.extend(p.get("round_id") for p in coll["equipment_round_packages"])
    ids.extend(r.get("round_id") for r in coll["stats_references"])
    seen: set[str] = set()
    rounds: list[dict[str, Any]] = []
    for rid in ids:
        if not rid or rid in seen:
            continue
        seen.add(rid)
        records, source = _round_records(rid, equipment_rows=equipment, collections=coll)
        package = _package_for(rid, coll) if source == "equipment_round_package" else None
        summary = _round_summary(rid, records, source, package=package)
        if year and str(summary.get("year", "")) != str(year):
            continue
        rounds.append(summary)
    rounds.sort(key=lambda r: (str(r.get("year", "")), int(r.get("round_no", 0) or 0), r["round_id"]))
    return rounds


def get_round(round_id: str) -> dict[str, Any]:
    coll = wf_db.load_all()
    records, source = _round_records(round_id, collections=coll)
    if not records and round_id not in ROUND_META:
        raise WorkflowError(f"设备轮次 {round_id} 不存在", 404)
    package = _package_for(round_id, coll) if source == "equipment_round_package" else None
    summary = _round_summary(round_id, records, source, package=package)
    summary["records"] = records
    return summary


def state_bundle() -> dict[str, Any]:
    coll = wf_db.load_all()
    return {
        "generated_at": now_cn(),
        "rounds": list_rounds(),
        "references": coll["stats_references"],
        "cases": coll["review_cases"],
        "signoffs": coll["training_signoffs"],
        "transfers": coll["credential_transfers"],
        "supplementary_reviews": coll["supplementary_reviews"],
        "round_packages": coll["equipment_round_packages"],
        "reports": store.rows("annual_report"),
    }


# ── 集合/报告查找小工具 ─────────────────────────────────────────────


def _get_report_rows(db: Any, report_id: int):
    rows = wf_db.module_rows(db, "annual_report")
    report = next((r for r in rows if int(r.get("id", 0)) == int(report_id)), None)
    if report is None:
        raise WorkflowError(f"年度报告 {report_id} 不存在", 404)
    return rows, report


def _find(coll: dict[str, list[dict[str, Any]]], name: str, key: str, value: Any) -> dict[str, Any]:
    item = next((r for r in coll[name] if r.get(key) == value), None)
    if item is None:
        raise WorkflowError(f"{name} 中找不到 {key}={value}", 404)
    return item


def _event(case: dict[str, Any], type_: str, text: str, actor: str = "系统", at: str | None = None) -> None:
    case.setdefault("timeline", []).append(
        {"at": at or now_cn(), "actor": actor, "type": type_, "text": text}
    )


def _recompute_ref_obj(ref: dict[str, Any]) -> dict[str, Any]:
    snapshot = ref.get("records_snapshot") or []
    stats = equipment_group_stats(snapshot)
    frozen = {k: int(ref.get("values", {}).get(k, 0)) for k in group_counts_only(stats).keys()}
    recomputed = group_counts_only(stats)
    counts_match = frozen == recomputed
    fingerprint_match = ref.get("fingerprint") == stats["fingerprint"]
    return {
        "ref_id": ref.get("ref_id"),
        "round_id": ref.get("round_id"),
        "report_id": ref.get("report_id"),
        "matches": counts_match and fingerprint_match,
        "counts_match": counts_match,
        "fingerprint_match": fingerprint_match,
        "frozen": frozen,
        "recomputed": recomputed,
        "groups": [{"key": g["key"], "label": g["label"], "count": g["count"]} for g in stats["groups"]],
        "fingerprint": stats["fingerprint"],
        "checked_at": now_cn(),
    }


def recompute_reference(ref_id: str) -> dict[str, Any]:
    coll = wf_db.load_all()
    ref = next((r for r in coll["stats_references"] if r.get("ref_id") == ref_id), None)
    if ref is None:
        raise WorkflowError(f"统计引用 {ref_id} 不存在", 404)
    return _recompute_ref_obj(ref)


def recompute_report(report_id: int) -> dict[str, Any]:
    report = next((r for r in store.rows("annual_report") if int(r.get("id", 0)) == int(report_id)), None)
    if report is None:
        raise WorkflowError(f"年度报告 {report_id} 不存在", 404)
    ref = report.get("published_stats_ref")
    ref_source = "annual_report.published_stats_ref"
    if not ref:
        ref_id = report.get("published_ref_id") or report.get("selected_ref_id")
        coll = wf_db.load_all()
        ref = next((r for r in coll["stats_references"] if r.get("ref_id") == ref_id), None)
        ref_source = f"stats_references:{ref_id}"
    if not ref:
        raise WorkflowError("该报告尚未采用任何年报统计引用，无法复算", 409)
    check = _recompute_ref_obj(ref)
    return {
        "report_id": report_id,
        "report_year": report.get("报告年份"),
        "report_status": report.get("status"),
        "entered_round_id": ref.get("round_id"),
        "entered_round_title": ref.get("round_title"),
        "ref_id": ref.get("ref_id"),
        "ref_source": ref_source,
        "adopted_at": ref.get("adopted_at") or report.get("published_at"),
        "recompute": check,
        "matches": check["matches"],
    }


# ── 统计引用 ────────────────────────────────────────────────────────


def _upsert_reference_locked(
    coll: dict[str, list[dict[str, Any]]],
    db: Any,
    report: dict[str, Any],
    round_id: str,
    *,
    created_by: str | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    """在工作流事务内为“报告 × 轮次”创建或刷新统计引用，并挂到报告的引用清单。"""
    equipment = wf_db.module_rows(db, "equipment_calib")
    records, source = _round_records(round_id, equipment_rows=equipment, collections=coll)
    if not records:
        raise WorkflowError(f"设备轮次 {round_id} 没有完整记录，无法生成统计引用", 409)

    meta = ROUND_META.get(round_id, {})
    year = str(meta.get("year") or str(report.get("报告年份", ""))[:4])
    suffix = str(round_id).split("-")[-1]
    ref_id = f"STAT-{year}-AR{int(report['id']):02d}-{suffix}"
    stats = equipment_group_stats(records)
    now = now_cn()

    existing = next((r for r in coll["stats_references"] if r.get("ref_id") == ref_id), None)
    if existing is not None:
        existing.update({
            "round_title": meta.get("title", existing.get("round_title")),
            "caliber_time": meta.get("caliber_time", existing.get("caliber_time")),
            "classifier": stats["classifier"],
            "source": source,
            "values": group_counts_only(stats),
            "abnormal_ids": stats["values"]["abnormal_ids"],
            "groups": [{"key": g["key"], "label": g["label"], "count": g["count"]} for g in stats["groups"]],
            "record_ids": [r.get("id") for r in records],
            "records_snapshot": copy.deepcopy(records),
            "fingerprint": stats["fingerprint"],
            "note": note or existing.get("note"),
            "refreshed_at": now,
        })
        return existing

    ref: dict[str, Any] = {
        "ref_id": ref_id,
        "report_id": int(report["id"]),
        "report_year": report.get("报告年份"),
        "year": year,
        "round_id": round_id,
        "round_title": meta.get("title", round_id),
        "caliber_time": meta.get("caliber_time", now),
        "classifier": stats["classifier"],
        "source": source,
        "created_by": created_by or report.get("编制人", "年度报告编制人"),
        "created_at": now,
        "status": "可查证引用",
        "note": note or f"年度报告 {report.get('报告年份', '')} 采用设备轮次 {round_id} 的统计引用，分组数值可由同一轮记录复算。",
        "values": group_counts_only(stats),
        "abnormal_ids": stats["values"]["abnormal_ids"],
        "groups": [{"key": g["key"], "label": g["label"], "count": g["count"]} for g in stats["groups"]],
        "record_ids": [r.get("id") for r in records],
        "records_snapshot": copy.deepcopy(records),
        "fingerprint": stats["fingerprint"],
    }
    coll["stats_references"].append(ref)
    ids = report.setdefault("stats_reference_ids", [])
    if ref_id not in ids:
        ids.append(ref_id)
    return ref


def create_reference(
    report_id: int,
    round_id: str,
    *,
    created_by: str | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    with wf_db.edit() as (db, coll):
        rows, report = _get_report_rows(db, report_id)
        ref = _upsert_reference_locked(
            coll, db, report, round_id, created_by=created_by, note=note
        )
        wf_db.save_module_rows(db, "annual_report", rows)
        return copy.deepcopy(ref)


def adopt_reference(report_id: int, ref_id: str) -> dict[str, Any]:
    with wf_db.edit() as (db, coll):
        rows, report = _get_report_rows(db, report_id)
        ref = _find(coll, "stats_references", "ref_id", ref_id)
        if int(ref.get("report_id", -1)) != int(report_id):
            raise WorkflowError(f"引用 {ref_id} 不属于年度报告 {report_id}", 400)
        report["selected_ref_id"] = ref_id
        report["selected_ref_at"] = now_cn()
        wf_db.save_module_rows(db, "annual_report", rows)
        for case in coll["review_cases"]:
            if int(case.get("report_id", -1)) == int(report_id):
                _event(case, "reference_adopted",
                       f"编制人沿用可查证的年报统计引用 {ref_id}（设备轮次 {ref.get('round_id')}）作为发布采用引用",
                       actor=report.get("编制人", "编制人"))
        return {"ok": True, "message": f"已采用统计引用 {ref_id}", "report": report, "reference": ref}


# ── 审核发布：真实采用引用并冻结 ────────────────────────────────────


def publish_report(report_id: int, ref_id: str | None = None, *, actor: str = "年度报告审核发布") -> dict[str, Any]:
    with wf_db.edit() as (db, coll):
        rows, report = _get_report_rows(db, report_id)

        ref: dict[str, Any] | None = None
        if ref_id:
            ref = next((r for r in coll["stats_references"] if r.get("ref_id") == ref_id), None)
            if ref is None:
                raise WorkflowError(f"统计引用 {ref_id} 不存在", 404)
            if int(ref.get("report_id", -1)) != int(report_id):
                raise WorkflowError(f"引用 {ref_id} 不属于年度报告 {report_id}", 400)
        if ref is None:
            selected = report.get("selected_ref_id")
            ref = next((r for r in coll["stats_references"] if r.get("ref_id") == selected), None)
        if ref is None:
            refs = [r for r in coll["stats_references"] if int(r.get("report_id", -1)) == int(report_id)]
            if refs:
                ref = sorted(refs, key=lambda r: str(r.get("created_at", "")))[-1]
        if ref is None:
            raise WorkflowError(
                "年度报告审核发布必须使用年报统计引用：请先选择设备轮次并生成可查证的统计引用",
                409,
            )

        check = _recompute_ref_obj(ref)
        if not check["matches"]:
            raise WorkflowError(
                f"统计引用 {ref['ref_id']} 用同一轮设备记录复算不一致，已拒绝发布："
                f"frozen={check['frozen']} recomputed={check['recomputed']}",
                409,
            )

        frozen = copy.deepcopy(ref)
        frozen["status"] = "已采用并冻结（随年报发布）"
        frozen["adopted_at"] = now_cn()
        frozen["adopted_by"] = actor
        frozen["published_report_id"] = int(report_id)
        idx = coll["stats_references"].index(ref)
        coll["stats_references"][idx] = frozen

        report["status"] = "已发布"
        report["pending"] = False
        report["abnormal"] = False
        report["published_ref_id"] = frozen["ref_id"]
        report["published_stats_ref"] = copy.deepcopy(frozen)
        report["published_at"] = frozen["adopted_at"]
        report["adopted_round_id"] = frozen["round_id"]
        report["stats_citation"] = {
            "ref_id": frozen["ref_id"],
            "round_id": frozen["round_id"],
            "round_title": frozen.get("round_title"),
            "caliber_time": frozen.get("caliber_time"),
            "values": frozen["values"],
            "fingerprint": frozen["fingerprint"],
            "adopted_at": frozen["adopted_at"],
        }
        wf_db.save_module_rows(db, "annual_report", rows)

        for case in coll["review_cases"]:
            if int(case.get("report_id", -1)) == int(report_id):
                case["status"] = "年报已发布·核对件归档"
                _event(
                    case, "report_published",
                    f"年度报告审核发布使用年报统计引用完成真实采用：{frozen['ref_id']}，"
                    f"实际入报设备轮次 {frozen['round_id']}（合格 {frozen['values'].get('qualified')}、"
                    f"不合格 {frozen['values'].get('unqualified')}、异常 {frozen['values'].get('abnormal')}、"
                    f"已停用 {frozen['values'].get('decommissioned')}）；来源及数值已冻结",
                    actor="审核发布",
                )

        message = (
            f"年度报告已审核发布，真实采用统计引用 {frozen['ref_id']}，"
            f"实际入报设备轮次 {frozen['round_id']}；来源与数值已随报告冻结，可用已发布报告复算。"
        )
        return {"ok": True, "message": message, "report": copy.deepcopy(report),
                "reference": copy.deepcopy(frozen), "recompute": check}


# ── 外部核对案件 ────────────────────────────────────────────────────


def create_case(
    report_id: int,
    ref_id: str | None = None,
    *,
    purpose: str = "仅供引用核对",
    channel: str = "外部管理部门",
) -> dict[str, Any]:
    with wf_db.edit() as (db, coll):
        rows, report = _get_report_rows(db, report_id)
        if ref_id:
            ref = _find(coll, "stats_references", "ref_id", ref_id)
        else:
            selected = report.get("selected_ref_id")
            ref = next((r for r in coll["stats_references"] if r.get("ref_id") == selected), None)
            if ref is None:
                refs = [r for r in coll["stats_references"] if int(r.get("report_id", -1)) == report_id]
                ref = sorted(refs, key=lambda r: str(r.get("created_at", "")))[-1] if refs else None
        if ref is None:
            raise WorkflowError("外发核对前请先为该报告生成年报统计引用", 409)

        year = str(ref.get("year") or str(report.get("报告年份", ""))[:4])
        seq = len(coll["review_cases"]) + 1
        case_id = f"EXT-{year}-AR{int(report_id):02d}-{seq:02d}"
        now = now_cn()
        case = {
            "case_id": case_id,
            "report_id": int(report_id),
            "report_year": report.get("报告年份"),
            "report_title": f"{report.get('报告年份', '')}保护年报核对稿",
            "channel": channel,
            "purpose": purpose,
            "status": "已外发·待回签",
            "stage": "draft_sent",
            "created_at": now,
            "primary_ref_id": ref["ref_id"],
            "round_id": ref["round_id"],
            "signoff_ids": [],
            "returned_signoff_ids": [],
            "submissions": [{
                "submission_id": f"SUB-{case_id}-01",
                "kind": "draft_reference",
                "ref_id": ref["ref_id"],
                "round_id": ref["round_id"],
                "submitted_at": now,
                "note": "稿件连同统计引用发外部管理部门核对，双方确认仅供引用核对。",
            }],
            "calibration_updates": [],
            "joint_submissions": [],
            "supplementary_review_ids": [],
            "timeline": [{
                "at": now, "actor": report.get("编制人", "编制人"), "type": "external_sent",
                "text": f"年度报告核对稿连同统计引用 {ref['ref_id']}（轮次 {ref['round_id']}）发送{channel}，仅供引用核对",
            }],
        }
        coll["review_cases"].append(case)
        wf_db.save_module_rows(db, "annual_report", rows)
        return copy.deepcopy(case)


def _apply_signature_return_locked(coll, case, signoff_id: str | None, note: str | None, now: str) -> dict[str, Any]:
    if not signoff_id:
        signoff_id = case.get("signoff_ids", [None])[0]
    if not signoff_id:
        raise WorkflowError("该案件没有关联的培训页核对凭据，无法登记签字回送", 409)
    signoff = _find(coll, "training_signoffs", "signoff_id", signoff_id)

    if signoff_id not in case.setdefault("signoff_ids", []):
        case["signoff_ids"].append(signoff_id)
    if signoff_id not in case.setdefault("returned_signoff_ids", []):
        case["returned_signoff_ids"].append(signoff_id)

    signoff["status"] = "签字已回送"
    signoff["continuation_status"] = "回签已收悉·可继续办理"
    signoff["returned_at"] = now
    if note:
        signoff["return_note"] = note

    sub = next((s for s in case["submissions"]
                if s.get("kind") == "training_signature_return" and s.get("signoff_id") == signoff_id), None)
    if sub is None:
        case["submissions"].append({
            "submission_id": f"SUB-{case['case_id']}-SIGN-{signoff_id}",
            "kind": "training_signature_return",
            "signoff_id": signoff_id,
            "submitted_at": now,
            "note": note or "接收方把已经核对的培训页签字送回",
        })
    else:
        sub["submitted_at"] = now
        if note:
            sub["note"] = note

    case["status"] = "回签已收悉·校准更新办理中"
    case["stage"] = "signature_returned"
    _event(case, "signature_returned",
           f"接收方送回管理部门已核对的培训页签字（{signoff_id}，核对人 {signoff.get('verifier', signoff.get('verified_by'))}）；培训页凭据继续有效、可办理接续",
           actor=signoff.get("verified_by", "外部管理部门"), at=now)
    return signoff


def register_signature_return(case_id: str, signoff_id: str | None = None, note: str | None = None) -> dict[str, Any]:
    with wf_db.edit() as (db, coll):
        case = _find(coll, "review_cases", "case_id", case_id)
        now = now_cn()
        signoff = _apply_signature_return_locked(coll, case, signoff_id, note, now)
        return {"ok": True, "message": f"培训页签字 {signoff['signoff_id']} 回送已登记，可继续办理",
                "case": copy.deepcopy(case), "signoff": copy.deepcopy(signoff)}


def _apply_calibration_update_locked(coll, db, case, round_id: str, ref_id: str | None,
                                      note: str | None, now: str) -> dict[str, Any]:
    rows = wf_db.module_rows(db, "annual_report")
    report = next((r for r in rows if int(r.get("id", 0)) == int(case["report_id"])), None)
    if report is None:
        raise WorkflowError(f"案件关联的年度报告 {case['report_id']} 不存在", 404)

    if ref_id:
        ref = _find(coll, "stats_references", "ref_id", ref_id)
        if ref.get("round_id") != round_id:
            raise WorkflowError(f"引用 {ref_id} 对应轮次为 {ref.get('round_id')}，与提交轮次 {round_id} 不一致", 400)
    else:
        ref = _upsert_reference_locked(coll, db, report, round_id, note=note or f"同一稿件校准更新：设备轮次 {round_id}")
    wf_db.save_module_rows(db, "annual_report", rows)

    upd = next((u for u in case.setdefault("calibration_updates", []) if u.get("round_id") == round_id), None)
    if upd is None:
        upd = {"round_id": round_id, "ref_id": ref["ref_id"], "submitted_at": now,
               "note": note or "设备更新到另一批次，迟到的合格证明已随轮次数据补齐"}
        case["calibration_updates"].append(upd)
    else:
        upd["ref_id"] = ref["ref_id"]
        upd["submitted_at"] = now

    sub = next((s for s in case["submissions"]
                if s.get("kind") == "calibration_update" and s.get("round_id") == round_id), None)
    if sub is None:
        case["submissions"].append({
            "submission_id": f"SUB-{case['case_id']}-CAL-{round_id}",
            "kind": "calibration_update",
            "round_id": round_id,
            "ref_id": ref["ref_id"],
            "submitted_at": now,
            "note": note or "校准更新随同一稿件提交外部核对",
        })
    else:
        sub["ref_id"] = ref["ref_id"]
        sub["submitted_at"] = now

    case["round_id"] = round_id
    case["status"] = "校准更新已提交·待联合核对"
    case["stage"] = "calibration_updated"
    _event(case, "calibration_update",
           f"校准更新提交：设备轮次 {round_id}（统计引用 {ref['ref_id']}，"
           f"合格 {ref['values'].get('qualified')}/不合格 {ref['values'].get('unqualified')}/"
           f"已停用 {ref['values'].get('decommissioned')}），含迟到合格证明",
           actor=report.get("编制人", "编制人"), at=now)
    return ref


def submit_calibration_update(case_id: str, round_id: str, ref_id: str | None = None,
                             note: str | None = None) -> dict[str, Any]:
    with wf_db.edit() as (db, coll):
        case = _find(coll, "review_cases", "case_id", case_id)
        ref = _apply_calibration_update_locked(coll, db, case, round_id, ref_id, note, now_cn())
        return {"ok": True, "message": f"校准更新（轮次 {round_id}）已提交到案件 {case_id}",
                "case": copy.deepcopy(case), "reference": copy.deepcopy(ref)}


def joint_submit(case_id: str, round_id: str, signoff_id: str | None = None) -> dict[str, Any]:
    """对同一稿件一次提交：校准更新（新轮次）+ 原审核培训页回签同时送达。"""
    with wf_db.edit() as (db, coll):
        case = _find(coll, "review_cases", "case_id", case_id)
        now = now_cn()

        signoff = _apply_signature_return_locked(coll, case, signoff_id,
                                                 note="联合提交：原培训页审核回签同时送达", now=now)
        ref = _apply_calibration_update_locked(
            coll, db, case, round_id, None,
            note="联合提交：校准更新与原审核回签同时提交", now=now,
        )

        joint = next((j for j in case.setdefault("joint_submissions", [])
                      if j.get("round_id") == round_id and j.get("signoff_id") == signoff["signoff_id"]), None)
        if joint is None:
            joint = {
                "joint_id": f"JOINT-{case['case_id']}-{round_id}",
                "kind": "joint_external_submission",
                "case_id": case_id,
                "round_id": round_id,
                "ref_id": ref["ref_id"],
                "signoff_id": signoff["signoff_id"],
                "items": ["calibration_update", "training_signature_return"],
                "submitted_at": now,
                "note": "对同一稿件发外部核对：校准更新（更新后的设备轮次）和原审核回签（已核对培训页签字）同时提交。",
            }
            case["joint_submissions"].append(joint)
        else:
            joint["ref_id"] = ref["ref_id"]
            joint["submitted_at"] = now

        if not any(s.get("kind") == "joint_external_submission" and s.get("joint_id") == joint["joint_id"]
                   for s in case["submissions"]):
            case["submissions"].append({
                "submission_id": joint["joint_id"],
                "kind": "joint_external_submission",
                "round_id": round_id,
                "ref_id": ref["ref_id"],
                "signoff_id": signoff["signoff_id"],
                "submitted_at": now,
                "note": joint["note"],
            })

        case["round_id"] = round_id
        case["status"] = "联合核对已提交·待补审"
        case["stage"] = "joint_submitted"
        _event(case, "joint_submitted",
               f"同一稿件联合提交完成：校准更新 {round_id}（引用 {ref['ref_id']}）与培训页回签 "
               f"{signoff['signoff_id']} 同时提交外部管理部门",
               actor="编制人/外部核对通道", at=now)
        return {"ok": True,
                "message": f"同一稿件联合提交完成：{round_id} 校准更新与 {signoff['signoff_id']} 培训页回签同时送达",
                "case": copy.deepcopy(case), "reference": copy.deepcopy(ref),
                "signoff": copy.deepcopy(signoff), "joint": copy.deepcopy(joint)}


# ── 培训凭据转移与不同口径时点补审 ───────────────────────────────────


def transfer_signoff(
    signoff_id: str,
    target_round_id: str,
    *,
    ref_id: str | None = None,
    case_id: str | None = None,
    caliber_time: str | None = None,
) -> dict[str, Any]:
    with wf_db.edit() as (db, coll):
        signoff = _find(coll, "training_signoffs", "signoff_id", signoff_id)

        resolved_case_id = case_id or signoff.get("linked_case_id")
        case = next((c for c in coll["review_cases"] if c.get("case_id") == resolved_case_id), None)
        report_id = int(case["report_id"]) if case else 2

        equipment = wf_db.module_rows(db, "equipment_calib")
        records, source = _round_records(target_round_id, equipment_rows=equipment, collections=coll)
        if not records:
            raise WorkflowError(f"目标设备轮次 {target_round_id} 没有完整记录，不能转移培训凭据", 409)

        if ref_id:
            ref = _find(coll, "stats_references", "ref_id", ref_id)
            if ref.get("round_id") != target_round_id:
                raise WorkflowError(f"引用 {ref_id} 的轮次不是 {target_round_id}", 400)
        else:
            existing_ref = next(
                (r for r in coll["stats_references"]
                 if int(r.get("report_id", -1)) == report_id and r.get("round_id") == target_round_id),
                None,
            )
            if existing_ref is not None:
                ref = existing_ref
            else:
                report_rows = wf_db.module_rows(db, "annual_report")
                report = next((r for r in report_rows if int(r.get("id", 0)) == report_id), None)
                if report is None:
                    raise WorkflowError(f"年度报告 {report_id} 不存在", 404)
                ref = _upsert_reference_locked(
                    coll, db, report, target_round_id,
                    note=f"采用更新轮次 {target_round_id} 后，随培训凭据转移接续的统计引用",
                )
                wf_db.save_module_rows(db, "annual_report", report_rows)

        # 幂等：同一凭据转到同一轮次，直接返回既有转移与补审。
        prior = next((t for t in coll["credential_transfers"]
                      if t.get("signoff_id") == signoff_id and t.get("target_round_id") == target_round_id), None)
        if prior is not None:
            review = next((s for s in coll["supplementary_reviews"]
                           if s.get("review_id") == prior.get("supplementary_review_id")), None)
            return {"ok": True, "message": "该培训凭据已转移到目标轮次并取得补审结果（幂等返回）",
                    "transfer": copy.deepcopy(prior), "supplementary_review": copy.deepcopy(review),
                    "signoff": copy.deepcopy(signoff), "reference": copy.deepcopy(ref), "idempotent": True}

        now = now_cn()
        review_time = caliber_time or now  # 补审口径时点：默认晚于原培训页核对时点
        seq = len(coll["credential_transfers"]) + 1
        transfer_id = f"TRF-{seq:03d}"
        credential_id = f"TC-{target_round_id}-{seq:02d}"
        year = str(ref.get("year") or ROUND_META.get(target_round_id, {}).get("year", "2026"))
        suffix = str(target_round_id).split("-")[-1]
        review_id = f"SR-{year}-AR{report_id:02d}-{suffix}"
        if any(s.get("review_id") == review_id for s in coll["supplementary_reviews"]):
            review_id = f"{review_id}-T{seq:02d}"

        transfer = {
            "transfer_id": transfer_id,
            "credential_id": credential_id,
            "signoff_id": signoff_id,
            "training_id": signoff.get("training_id"),
            "training_topic": signoff.get("training_topic"),
            "source_credential": signoff.get("page_ref"),
            "source_caliber_time": signoff.get("caliber_time"),
            "source_status": signoff.get("status"),
            "from_round_id": (case or {}).get("round_id") or "EQ-2026-R1",
            "target_round_id": target_round_id,
            "target_ref_id": ref["ref_id"],
            "transferred_at": now,
            "caliber_time": review_time,
            "note": "管理部门此前已核对的培训页凭据随更新后的设备轮次转移，原核对签字继续有效。",
        }
        review = {
            "review_id": review_id,
            "type": "培训凭据跨轮次转移补审",
            "result": "补审通过",
            "status": "已出具",
            "signoff_id": signoff_id,
            "credential_id": credential_id,
            "transfer_id": transfer_id,
            "training_topic": signoff.get("training_topic"),
            "reviewer": signoff.get("verified_by", "外部管理部门"),
            "verifier": signoff.get("verifier"),
            "source_caliber_time": signoff.get("caliber_time"),
            "caliber_time": review_time,
            "target_round_id": target_round_id,
            "target_ref_id": ref["ref_id"],
            "conclusion": (
                f"原培训页（{signoff.get('page_ref')}）已经{signoff.get('verified_by')}核对签字，"
                "凭据真实有效；本次采用更新后的设备轮次，已将已复核培训凭据转移至该轮次，"
                f"按新口径时点 {review_time} 补审，结论为补审通过，培训页办理继续有效。"
            ),
            "created_at": now,
        }
        coll["credential_transfers"].append(transfer)
        coll["supplementary_reviews"].append(review)

        signoff["transfer"] = {
            "transfer_id": transfer_id,
            "credential_id": credential_id,
            "supplementary_review_id": review_id,
            "target_round_id": target_round_id,
            "target_ref_id": ref["ref_id"],
            "transferred_at": now,
            "caliber_time": review_time,
        }
        signoff["continuation_status"] = f"已转移至 {target_round_id} 并取得补审通过"

        if case is not None:
            ids = case.setdefault("supplementary_review_ids", [])
            if review_id not in ids:
                ids.append(review_id)
            case["status"] = "补审已出具·可发布"
            case["stage"] = "supplementary_reviewed"
            _event(case, "credential_transferred",
                   f"已复核培训凭据 {signoff_id} 转移至更新轮次 {target_round_id}（新凭据 {credential_id}），"
                   f"取得不同口径时点 {review_time} 的补审结果 {review_id}（补审通过）",
                   actor=signoff.get("verified_by", "外部管理部门"), at=now)

        return {"ok": True,
                "message": f"培训凭据已转移到 {target_round_id}，并取得口径时点 {review_time} 的补审通过结果 {review_id}",
                "transfer": copy.deepcopy(transfer),
                "supplementary_review": copy.deepcopy(review),
                "signoff": copy.deepcopy(signoff),
                "reference": copy.deepcopy(ref)}


def register_round_package(round_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    """运行期登记一个新的设备轮次包（完整记录可按年度使用）。"""
    with wf_db.edit() as (db, coll):
        if any(p.get("round_id") == round_id for p in coll["equipment_round_packages"]):
            raise WorkflowError(f"设备轮次包 {round_id} 已存在", 409)
        records = payload.get("records") or []
        if not records:
            raise WorkflowError("轮次包必须包含完整设备记录 records", 400)
        for r in records:
            r.setdefault(ROUND_FIELD, round_id)
            r.setdefault("年度", str(payload.get("year", "")))
        pkg = {
            "round_id": round_id,
            "year": str(payload.get("year", "")),
            "round_no": int(payload.get("round_no") or len(coll["equipment_round_packages"]) + 1),
            "title": payload.get("title") or round_id,
            "batch": payload.get("batch", ""),
            "caliber_time": payload.get("caliber_time") or now_cn(),
            "kind": payload.get("kind", "registered"),
            "kind_label": payload.get("kind_label", "登记轮次"),
            "note": payload.get("note", ""),
            "records": records,
            "created_at": now_cn(),
        }
        coll["equipment_round_packages"].append(pkg)
        summary = _round_summary(round_id, records, "equipment_round_package", package=pkg)
        return {"ok": True, "message": f"设备轮次 {round_id} 已登记，含 {len(records)} 条完整记录",
                "round": summary}
