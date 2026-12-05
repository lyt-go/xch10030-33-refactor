"""年报统计引用与外部核对工作流路由。

主路由前缀 ``/api/annual-review``，提供轮次、统计引用、核对案件、培训页签页
转移补审和年报发布复算能力；同文件的 ``alias_router`` 另挂一组贴近业务模块
路径的别名（``/api/annual_report/...``、``/api/training-page-signoffs/...``），
方便按既有资源路由习惯调用。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services import annual_review as ar

router = APIRouter(prefix="/api/annual-review", tags=["年报统计引用与外部核对"])
alias_router = APIRouter(prefix="/api", tags=["年报工作流兼容路径"])


# ── 请求模型 ─────────────────────────────────────────────────────────


class ReferenceIn(BaseModel):
    report_id: int = 2
    round_id: str
    created_by: str | None = None
    note: str | None = None


class AdoptIn(BaseModel):
    ref_id: str


class PublishIn(BaseModel):
    ref_id: str | None = None
    actor: str | None = None


class CaseIn(BaseModel):
    report_id: int
    ref_id: str | None = None
    purpose: str = "仅供引用核对"
    channel: str = "外部管理部门"


class SignReturnIn(BaseModel):
    signoff_id: str | None = None
    note: str | None = None


class CalibUpdateIn(BaseModel):
    round_id: str
    ref_id: str | None = None
    note: str | None = None


class JointIn(BaseModel):
    round_id: str
    signoff_id: str | None = None


class TransferIn(BaseModel):
    target_round_id: str
    ref_id: str | None = None
    case_id: str | None = None
    caliber_time: str | None = None


class RoundPackageIn(BaseModel):
    round_id: str
    year: str = ""
    round_no: int | None = None
    title: str | None = None
    batch: str | None = None
    caliber_time: str | None = None
    kind: str = "registered"
    kind_label: str | None = None
    note: str | None = None
    records: list[dict[str, Any]] = Field(default_factory=list)


def _handle(exc: ar.WorkflowError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=exc.message)


# ── 状态总览与设备轮次 ───────────────────────────────────────────────


@router.get("/state")
def workflow_state() -> dict[str, Any]:
    """年报核对发布台一次性状态：轮次分组、引用、案件、签页、转移、补审、报告。"""
    return ar.state_bundle()


@router.get("/rounds")
def equipment_rounds(year: str | None = None) -> dict[str, Any]:
    rounds = ar.list_rounds(year)
    return {"items": rounds, "total": len(rounds)}


@router.get("/rounds/{round_id}")
def equipment_round_detail(round_id: str) -> dict[str, Any]:
    try:
        return ar.get_round(round_id)
    except ar.WorkflowError as exc:
        raise _handle(exc)


@router.post("/rounds")
def register_round(payload: RoundPackageIn) -> dict[str, Any]:
    try:
        return ar.register_round_package(payload.round_id, payload.model_dump())
    except ar.WorkflowError as exc:
        raise _handle(exc)


# ── 年报统计引用 ─────────────────────────────────────────────────────


@router.post("/references")
def create_reference(payload: ReferenceIn) -> dict[str, Any]:
    try:
        ref = ar.create_reference(payload.report_id, payload.round_id,
                                  created_by=payload.created_by, note=payload.note)
        return {"ok": True, "message": f"已生成年报统计引用 {ref['ref_id']}", "reference": ref}
    except ar.WorkflowError as exc:
        raise _handle(exc)


@router.get("/references/{ref_id}")
def get_reference(ref_id: str) -> dict[str, Any]:
    bundle = ar.state_bundle()
    ref = next((r for r in bundle["references"] if r.get("ref_id") == ref_id), None)
    if ref is None:
        raise HTTPException(status_code=404, detail=f"统计引用 {ref_id} 不存在")
    return ref


@router.post("/references/{ref_id}/recompute")
def recompute_reference(ref_id: str) -> dict[str, Any]:
    try:
        return ar.recompute_reference(ref_id)
    except ar.WorkflowError as exc:
        raise _handle(exc)


# ── 年报发布视角 ─────────────────────────────────────────────────────


@router.get("/reports/{report_id}")
def report_publish_view(report_id: int) -> dict[str, Any]:
    try:
        recompute = ar.recompute_report(report_id)
    except ar.WorkflowError as exc:
        recompute = {"matches": False, "error": exc.message}
    bundle = ar.state_bundle()
    report = next((r for r in bundle["reports"] if int(r.get("id", 0)) == report_id), None)
    if report is None:
        raise HTTPException(status_code=404, detail=f"年度报告 {report_id} 不存在")
    cases = [c for c in bundle["cases"] if int(c.get("report_id", -1)) == report_id]
    signoff_ids = {sid for c in cases for sid in c.get("signoff_ids", [])}
    signoffs = [s for s in bundle["signoffs"] if s.get("signoff_id") in signoff_ids]
    return {
        "report": report,
        "cases": cases,
        "signoffs": signoffs,
        "transfers": [t for t in bundle["transfers"] if t.get("signoff_id") in signoff_ids],
        "supplementary_reviews": [s for s in bundle["supplementary_reviews"]
                                  if s.get("signoff_id") in signoff_ids],
        "recompute": recompute,
    }


@router.post("/reports/{report_id}/adopt")
def adopt_report_reference(report_id: int, payload: AdoptIn) -> dict[str, Any]:
    try:
        return ar.adopt_reference(report_id, payload.ref_id)
    except ar.WorkflowError as exc:
        raise _handle(exc)


@router.post("/reports/{report_id}/publish")
def publish_report(report_id: int, payload: PublishIn) -> dict[str, Any]:
    try:
        return ar.publish_report(report_id, payload.ref_id, actor=payload.actor or "年度报告审核发布")
    except ar.WorkflowError as exc:
        raise _handle(exc)


@router.post("/reports/{report_id}/recompute")
def recompute_published_report(report_id: int) -> dict[str, Any]:
    try:
        return ar.recompute_report(report_id)
    except ar.WorkflowError as exc:
        raise _handle(exc)


# ── 外部核对案件 ─────────────────────────────────────────────────────


@router.get("/cases")
def list_cases() -> dict[str, Any]:
    return {"items": ar.state_bundle()["cases"]}


@router.post("/cases")
def create_case(payload: CaseIn) -> dict[str, Any]:
    try:
        case = ar.create_case(payload.report_id, payload.ref_id,
                              purpose=payload.purpose, channel=payload.channel)
        return {"ok": True, "message": f"外部核对案件 {case['case_id']} 已建立", "case": case}
    except ar.WorkflowError as exc:
        raise _handle(exc)


@router.post("/cases/{case_id}/signature-return")
def signature_return(case_id: str, payload: SignReturnIn) -> dict[str, Any]:
    try:
        return ar.register_signature_return(case_id, payload.signoff_id, payload.note)
    except ar.WorkflowError as exc:
        raise _handle(exc)


@router.post("/cases/{case_id}/calibration-update")
def calibration_update(case_id: str, payload: CalibUpdateIn) -> dict[str, Any]:
    try:
        return ar.submit_calibration_update(case_id, payload.round_id, payload.ref_id, payload.note)
    except ar.WorkflowError as exc:
        raise _handle(exc)


@router.post("/cases/{case_id}/joint-submit")
def joint_submit(case_id: str, payload: JointIn) -> dict[str, Any]:
    try:
        return ar.joint_submit(case_id, payload.round_id, payload.signoff_id)
    except ar.WorkflowError as exc:
        raise _handle(exc)


# ── 培训页签页凭据与补审 ───────────────────────────────────────────


@router.get("/signoffs")
def list_signoffs() -> dict[str, Any]:
    return {"items": ar.state_bundle()["signoffs"]}


@router.post("/signoffs/{signoff_id}/transfer")
def transfer_signoff(signoff_id: str, payload: TransferIn) -> dict[str, Any]:
    try:
        return ar.transfer_signoff(
            signoff_id, payload.target_round_id,
            ref_id=payload.ref_id, case_id=payload.case_id, caliber_time=payload.caliber_time,
        )
    except ar.WorkflowError as exc:
        raise _handle(exc)


@router.get("/supplementary-reviews")
def list_supplementary_reviews() -> dict[str, Any]:
    return {"items": ar.state_bundle()["supplementary_reviews"]}


# ── 贴近业务模块路径的兼容别名 ───────────────────────────────────────


@alias_router.get("/annual_report/{report_id}/stats-references")
def alias_report_references(report_id: int) -> dict[str, Any]:
    bundle = ar.state_bundle()
    refs = [r for r in bundle["references"] if int(r.get("report_id", -1)) == report_id]
    report = next((r for r in bundle["reports"] if int(r.get("id", 0)) == report_id), None)
    return {"report": report, "items": refs, "total": len(refs)}


@alias_router.post("/annual_report/{report_id}/stats-reference")
def alias_create_and_adopt_reference(report_id: int, payload: ReferenceIn) -> dict[str, Any]:
    try:
        ref = ar.create_reference(report_id, payload.round_id,
                                  created_by=payload.created_by, note=payload.note)
        adopted = ar.adopt_reference(report_id, ref["ref_id"])
        return {"ok": True, "message": f"已生成并采用年报统计引用 {ref['ref_id']}",
                "reference": ref, "report": adopted["report"]}
    except ar.WorkflowError as exc:
        raise _handle(exc)


@alias_router.post("/annual_report/{report_id}/publish")
def alias_publish_report(report_id: int, payload: PublishIn) -> dict[str, Any]:
    try:
        return ar.publish_report(report_id, payload.ref_id, actor=payload.actor or "年度报告审核发布")
    except ar.WorkflowError as exc:
        raise _handle(exc)


@alias_router.post("/annual_report/{report_id}/recompute")
def alias_recompute_report(report_id: int) -> dict[str, Any]:
    try:
        return ar.recompute_report(report_id)
    except ar.WorkflowError as exc:
        raise _handle(exc)


@alias_router.get("/annual_report/{report_id}/external-review")
def alias_external_review(report_id: int) -> dict[str, Any]:
    bundle = ar.state_bundle()
    cases = [c for c in bundle["cases"] if int(c.get("report_id", -1)) == report_id]
    signoff_ids = {sid for c in cases for sid in c.get("signoff_ids", [])}
    return {
        "cases": cases,
        "signoffs": [s for s in bundle["signoffs"] if s.get("signoff_id") in signoff_ids],
        "supplementary_reviews": bundle["supplementary_reviews"],
    }


class AliasJointIn(BaseModel):
    round_id: str
    signoff_id: str | None = None
    case_id: str | None = None


@alias_router.post("/annual_report/{report_id}/external-review/joint")
def alias_joint(report_id: int, payload: AliasJointIn) -> dict[str, Any]:
    try:
        case_id = payload.case_id
        if not case_id:
            bundle = ar.state_bundle()
            case = next((c for c in bundle["cases"] if int(c.get("report_id", -1)) == report_id), None)
            if case is None:
                created = ar.create_case(report_id)
                case_id = created["case_id"]
            else:
                case_id = case["case_id"]
        return ar.joint_submit(case_id, payload.round_id, payload.signoff_id)
    except ar.WorkflowError as exc:
        raise _handle(exc)


class AliasSignReturnIn(BaseModel):
    note: str | None = None


@alias_router.post("/training-page-signoffs/{signoff_id}/return")
def alias_signoff_return(signoff_id: str, payload: AliasSignReturnIn) -> dict[str, Any]:
    bundle = ar.state_bundle()
    signoff = next((s for s in bundle["signoffs"] if s.get("signoff_id") == signoff_id), None)
    if signoff is None:
        raise HTTPException(status_code=404, detail=f"培训页凭据 {signoff_id} 不存在")
    case_id = signoff.get("linked_case_id")
    if not case_id:
        raise HTTPException(status_code=409, detail="该培训页凭据未关联外部核对案件")
    try:
        return ar.register_signature_return(case_id, signoff_id, payload.note)
    except ar.WorkflowError as exc:
        raise _handle(exc)


@alias_router.post("/training-page-signoffs/{signoff_id}/transfer")
def alias_signoff_transfer(signoff_id: str, payload: TransferIn) -> dict[str, Any]:
    try:
        return ar.transfer_signoff(
            signoff_id, payload.target_round_id,
            ref_id=payload.ref_id, case_id=payload.case_id, caliber_time=payload.caliber_time,
        )
    except ar.WorkflowError as exc:
        raise _handle(exc)
