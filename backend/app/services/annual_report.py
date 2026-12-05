"""年度报告领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。

“审核发布”动作被重写为**真实采用年报统计引用**：必须选定一条锁定设备轮次的
统计引用（请求可带 ``ref_id``，否则取报告上的 ``selected_ref_id`` / 最新引用），
发布时把该轮的来源与分组数值冻结进报告行，并可用同一轮设备记录复算。
其余动作仍走基类状态流转。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService


class AnnualReportService(BaseModuleService):
    MODULE = "annual_report"
    ENTITY = "保护年报"
    OPERATION_TERM = "开始编制"
    ACTION_HOLD = None
    LIST_FIELDS = ["报告年份", "保护项目", "完成数量", "投入资金", "取得成果", "编制人", "编制日期", "备注说明"]
    REQUIRED_FIELDS = ["报告年份", "保护项目", "完成数量"]
    STATUS_ORDER = ["编制中", "已编制", "已审核", "已发布", "已存档"]
    ACTION_RULES = {"开始编制": "已编制", "完成编制": "已审核", "审核发布": "已发布", "存档备案": "已存档"}
    NEGATIVE_ACTIONS = []

    def run_action(
        self,
        entry_id: int,
        action: str,
        payload: Any | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        if action == "审核发布":
            # 延迟导入，避免服务注册表与工作流模块之间的循环导入。
            from app.services import annual_review

            ref_id = getattr(payload, "ref_id", None) if payload is not None else None
            try:
                result = annual_review.publish_report(entry_id, ref_id=ref_id)
            except annual_review.WorkflowError as exc:
                return None, exc.message
            return result["report"], result["message"]
        return super().run_action(entry_id, action, payload)
