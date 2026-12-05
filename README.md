# 文物修复保护档案系统

文物修复师、检测分析师和保护规划师共同管理可移动文物的检测评估、修复方案和预防性保护记录，核验修复效果后按年度汇总保护成果报告。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 文物登记 | `artifact_register` | 藏品档案 | 藏品编号、藏品名称、年代 |
| 病害评估 | `damage_assess` | 评估记录 | 关联藏品、病害类型、病害程度 |
| 材料分析 | `material_analysis` | 分析报告 | 分析样品、分析方法、成分结果 |
| 修复方案 | `restore_plan` | 方案文档 | 关联藏品、修复目标、修复工艺 |
| 修复实施 | `restore_process` | 实施记录 | 关联方案、操作步骤、使用材料 |
| 修复验收 | `restore_accept` | 验收记录 | 关联方案、验收项目、验收标准 |
| 环境监控 | `env_monitor` | 环境记录 | 监测区域、温度、湿度 |
| 虫霉防治 | `pest_control` | 防治记录 | 监测区域、虫害种类、霉变程度 |
| 展览筹划 | `exhibit_plan` | 展览项目 | 展览名称、展览主题、借展文物 |
| 外借管理 | `loan_out` | 借展档案 | 藏品编号、借用单位、借展项目 |
| 运输记录 | `transport_record` | 运输档案 | 运输任务、文物清单、运输方式 |
| 保险管理 | `insurance_policy` | 保单档案 | 关联文物、保险公司、保险金额 |
| 数字化项目 | `digitize_project` | 采集任务 | 关联藏品、采集方式、分辨率 |
| 技艺培训 | `skill_training` | 培训记录 | 培训主题、培训对象、培训讲师 |
| 学术成果 | `research_pub` | 研究成果 | 成果标题、研究领域、作者 |
| 年度报告 | `annual_report` | 保护年报 | 报告年份、保护项目、完成数量 |
| 设备校准 | `equipment_calib` | 计量档案 | 设备名称、设备型号、校准参数 |
| 标准管理 | `standard_reg` | 标准文献 | 标准编号、标准名称、发布机构 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 综合管理统计重构与年报统计引用

设备校准状态分组统一收敛到 `backend/app/services/equipment_stats.py`
（唯一口径 `equipment_group_stats`）：公开字段 `total / qualified / unqualified /
pending / abnormal` 的计数口径与旧版完全一致，中文状态名不变；`已停用` 固定进入
`decommissioned` 分组，绝不计入合格；新增 `calibrated / decommissioned / groups /
rounds / fingerprint` 为兼容追加字段。综合看板 `GET /api/cross/management` 支持
`round_id` 参数，按同一轮设备记录复算各组；`GET /api/cross/equipment-rounds`
列出前期初稿轮 `EQ-2026-R1`、补齐更新轮 `EQ-2026-R2` 与 2025 冻结轮
`EQ-2025-R1`，每轮均有完整记录与分组指纹。

年报“统计引用 + 外部核对 + 签页接续 + 冻结发布”工作流在
`app/services/annual_review.py`、`app/workflow_db.py` 与
`app/routers/annual_review.py`，前端入口为左侧导航「年报核对发布」
（`/annual-review`）以及「年度报告」页上方的核对发布台
（`/annual_report`，下方仍为共享工作台）。主要接口：

| 接口 | 作用 |
| --- | --- |
| `GET /api/annual-review/state` | 轮次分组、统计引用、核对案件、培训签页、转移与补审的完整状态 |
| `POST /api/annual-review/references` `{report_id, round_id}` | 为报告×轮次生成可查证统计引用（快照+指纹）；另有别名 `POST /api/annual_report/{id}/stats-reference`（生成并采用） |
| `POST /api/annual-review/references/{ref_id}/recompute` | 用引用内同一轮记录复算合格/不合格/异常分组 |
| `POST /api/annual-review/cases/{case_id}/signature-return` | 登记外部管理部门已核对培训页签字回送 |
| `POST /api/annual-review/cases/{case_id}/calibration-update` | 对同一稿件提交更新设备轮次（含迟到合格证明） |
| `POST /api/annual-review/cases/{case_id}/joint-submit` | 校准更新与原审核培训页回签同时提交 |
| `POST /api/annual-review/signoffs/{signoff_id}/transfer` | 已复核培训凭据转移到更新轮次，出具不同口径时点补审 |
| `POST /api/annual-review/reports/{id}/adopt` | 编制人沿用指定统计引用作为发布采用引用 |
| `POST /api/annual-review/reports/{id}/publish` | 审核发布真实采用引用：复算通过后冻结来源与数值、报告置「已发布」 |
| `POST /api/annual-review/reports/{id}/recompute` | 用已发布报告冻结的引用复算，核对实际入报轮次与各组数值 |

兼容别名挂在 `/api/annual_report/{id}/...` 与 `/api/training-page-signoffs/{id}/...`；
通用动作 `POST /api/annual_report/{id}/actions` 的 `审核发布` 同样必须携带/已选定
统计引用（可在 body 带 `ref_id`），未选用引用时返回 `ok:false`。已发布的 2025
年报（id=1）保留 `STAT-2025-AR01-FROZEN` 冻结引用，后续任何轮次校准都不改变其数值。

场景初始数据由 `app/seed.py`（两轮 2026 设备记录、年报指针）与
`app/workflow_db.py`（R1 引用、2025 冻结引用、外部核对案件 `EXT-2026-AR02`、
待回送培训页凭据 `TS-2026-TR01-P1`）在首次启动时落库；工作流集合存于同一
SQLite 的 `workflow_collections` 表，不改变 18 个业务模块的枚举与健康口径。
