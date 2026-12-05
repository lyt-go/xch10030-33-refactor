"""文物修复保护档案系统 后端服务入口。

启动：uvicorn app.main:app --host 127.0.0.1 --port 8000
健康检查：GET /api/health
"""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routers import ROUTERS
from app.routers.resource import cross_router
from app.routers.annual_review import router as annual_review_router
from app.routers.annual_review import alias_router as annual_review_alias_router
from app.store import store

app = FastAPI(title="文物修复保护档案系统", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/api/health")
def health() -> dict[str, object]:
    """健康检查：确认服务已经监听、示例数据已经就绪。"""
    return {"ok": True, "app": settings.app_name, "modules": len(store.module_names())}


@app.get("/api/overview")
def overview() -> dict[str, object]:
    """运营概览：把各业务模块的待处理量汇总成看板卡片。"""
    return store.overview()


# 跨模块查询路由，prefix由main.py指定，放在 /api/{module} 之前注册
app.include_router(cross_router, prefix="/api/cross")

# 年报统计引用 / 外部核对 / 培训页签页转移工作流（含 /api/annual_report/... 兼容别名），
# 必须在资源动态路由 /api/{module} 之前注册，避免固定业务路径被动态路由抢先匹配。
app.include_router(annual_review_router)
app.include_router(annual_review_alias_router)

# 资源路由含 /api/{module}，必须放在 health / overview / cross 之后注册，
# 否则固定路径会被动态路径抢先匹配。
for module in ROUTERS:
    app.include_router(module.router)
