"""
FastAPI 应用入口
"""
import sys
import logging
from pathlib import Path

# 最先配置根日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)

PROJECT_ROOT = Path(__file__).parent.parent.resolve()
sys.path.insert(0, str(PROJECT_ROOT))

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError

from backend.config import config
from backend.api import router as api_router
from backend.utils.logger import setup_logger, cleanup_old_logs

logger = setup_logger("app")

app = FastAPI(
    title="Enterprise RAG Matcher",
    description="B2B 客户需求与产品智能匹配系统",
    version="1.0.0",
    debug=config.API_DEBUG,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    logger.error(f"验证错误: {exc}")
    return JSONResponse(status_code=422, content={"detail": exc.errors()})


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    logger.error(f"未处理异常: {exc}", exc_info=True)
    return JSONResponse(status_code=500, content={"detail": "服务器内部错误"})


app.include_router(api_router, prefix="/api")


@app.on_event("startup")
async def startup_event():
    """应用启动时清理旧日志"""
    cleanup_old_logs()


@app.get("/")
async def root():
    return {"name": "Enterprise RAG Matcher", "version": "1.0.0", "status": "running"}


@app.get("/health")
async def health_check():
    return {"status": "healthy"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:app", host=config.API_HOST, port=config.API_PORT, reload=config.API_DEBUG)
