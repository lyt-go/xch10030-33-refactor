"""设备校准领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。"""
from __future__ import annotations

from app.services.base import BaseModuleService


class EquipmentCalibService(BaseModuleService):
    MODULE = "equipment_calib"
    ENTITY = "计量档案"
    OPERATION_TERM = "送检校准"
    ACTION_HOLD = None
    LIST_FIELDS = ["设备名称", "设备型号", "校准参数", "校准结果", "校准单位", "校准人", "校准日期", "备注说明", "年度", "轮次编号", "校准批次", "证明编号"]
    REQUIRED_FIELDS = ["设备名称", "设备型号", "校准参数"]
    STATUS_ORDER = ["待校准", "已校准", "合格", "不合格", "已停用"]
    ACTION_RULES = {"送检校准": "已校准", "记录结果": "合格", "判定合格": "不合格", "判定不合格": "已停用"}
    NEGATIVE_ACTIONS = []
