"""职镜 API - FastAPI 应用入口"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .dashboard import router as dashboard_router
from .analysis import router as analysis_router
from .skills import router as skills_router
from .evaluate import router as evaluate_router

app = FastAPI(
    title="职镜 API",
    description="基于真实招聘数据的交互式薪资分析与职业评估平台",
    version="0.1.0",
    docs_url="/docs",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(dashboard_router, prefix="/dashboard", tags=["驾驶舱"])
app.include_router(analysis_router, prefix="/analysis", tags=["多维分析"])
app.include_router(skills_router, prefix="/skills", tags=["技能网络"])
app.include_router(evaluate_router, prefix="/evaluate", tags=["薪资评估器"])


@app.get("/")
def root():
    return {"message": "职镜 API 服务运行中", "docs": "/docs"}


@app.get("/health")
def health():
    return {"status": "ok"}
