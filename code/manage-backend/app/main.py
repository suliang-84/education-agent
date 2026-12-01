import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.config import get_settings
from app.core.exceptions import AppException, app_exception_handler, generic_exception_handler
from app.core.logger import setup_logger
from app.core.middleware import RequestLogMiddleware
from app.core.redis import close_redis, get_redis

settings = get_settings()


WARNING_SCAN_DELAY_SEC = 60            # 启动后等一会儿再首次扫描，避免拖慢启动
WARNING_SCAN_INTERVAL_SEC = 6 * 3600   # 之后每 6 小时扫描一次全部学生的画像预警


async def _warning_scan_loop():
    """后台定时刷新全部学生的画像预警（学生列表的预警标记靠它保持最新）；出错只记日志，不影响服务"""
    from loguru import logger

    from app.core.database import AsyncSessionLocal
    from app.services import profile_warning_service

    await asyncio.sleep(WARNING_SCAN_DELAY_SEC)
    while True:
        try:
            async with AsyncSessionLocal() as db:
                logger.info("画像预警扫描完成：{}", await profile_warning_service.scan_all(db))
        except asyncio.CancelledError:
            raise
        except Exception:   # noqa: BLE001
            logger.exception("画像预警扫描失败")
        await asyncio.sleep(WARNING_SCAN_INTERVAL_SEC)


WRONG_CLEANUP_DELAY_SEC = 120
WRONG_CLEANUP_INTERVAL_SEC = 6 * 3600   # 每 6 小时清一次未确认 / 已放弃的外部错题（含原图）


async def _wrong_cleanup_loop():
    """定时清理错题录入里没人确认的半成品和它们的原图；出错只记日志，不影响服务"""
    from loguru import logger

    from app.core.database import AsyncSessionLocal
    from app.services import wrong_cleanup

    await asyncio.sleep(WRONG_CLEANUP_DELAY_SEC)
    while True:
        try:
            async with AsyncSessionLocal() as db:
                await wrong_cleanup.purge_stale(db)
        except asyncio.CancelledError:
            raise
        except Exception:   # noqa: BLE001
            logger.exception("错题自动清理失败")
        await asyncio.sleep(WRONG_CLEANUP_INTERVAL_SEC)


EXAM_SWEEP_DELAY_SEC = 90
EXAM_SWEEP_INTERVAL_SEC = 5 * 60      # 每 5 分钟把处理超过 10 分钟的试卷（服务重启 / 任务中断）置为失败，学生可重试


async def _exam_sweep_loop():
    """试卷批改的超时恢复；出错只记日志，不影响服务"""
    from loguru import logger

    from app.services import exam_runner

    await asyncio.sleep(EXAM_SWEEP_DELAY_SEC)
    while True:
        try:
            await exam_runner.sweep_stuck()
        except asyncio.CancelledError:
            raise
        except Exception:   # noqa: BLE001
            logger.exception("试卷批改超时恢复失败")
        await asyncio.sleep(EXAM_SWEEP_INTERVAL_SEC)


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logger()
    await get_redis()  # 预热连接
    scan_task = asyncio.create_task(_warning_scan_loop())
    cleanup_task = asyncio.create_task(_wrong_cleanup_loop())
    exam_task = asyncio.create_task(_exam_sweep_loop())
    yield
    scan_task.cancel()
    cleanup_task.cancel()
    exam_task.cancel()
    await close_redis()


app = FastAPI(
    title="MESH Admin Backend",
    description="MESH AI助教平台后台管理系统",
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 请求日志中间件
app.add_middleware(RequestLogMiddleware)

# 异常处理器
app.add_exception_handler(AppException, app_exception_handler)
app.add_exception_handler(Exception, generic_exception_handler)


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"code": exc.status_code, "msg": exc.detail, "data": None},
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    # 取第一条错误的中文化提示
    errors = exc.errors()
    first = errors[0] if errors else {}
    field = ".".join(str(loc) for loc in first.get("loc", [])[1:])
    msg = f"参数错误：{field} — {first.get('msg', '')}" if field else "请求参数错误"
    return JSONResponse(
        status_code=422,
        content={"code": 422, "msg": msg, "data": None},
    )

# 注册路由
from app.api.v1.admin import router as admin_router  # noqa: E402
from app.api.v1.miniapp import router as miniapp_router  # noqa: E402
from app.api.v1.wrong_book import router as wrong_book_router  # noqa: E402
from app.api.v1.labs import router as labs_router  # noqa: E402
from app.api.v1.exam_grading import router as exam_grading_router  # noqa: E402
from app.api.v1.files import router as files_router  # noqa: E402
from app.api.v1.web_auth import router as web_auth_router  # noqa: E402

# 用户上传的文件（AI 助教图片提问）：文件名是随机 UUID，不可枚举；目录已被 .gitignore 忽略
UPLOAD_DIR = Path(__file__).resolve().parent.parent / "uploads"
(UPLOAD_DIR / "assistant").mkdir(parents=True, exist_ok=True)


@app.get("/uploads/wrong_book/{rest:path}", include_in_schema=False)
async def _block_wrong_book_public(rest: str):
    """错题原图不再公开：早期放在 uploads 下的旧文件也不能直接访问，必须走签名链接"""
    return JSONResponse(status_code=404, content={"code": 404, "msg": "Not Found", "data": None})


app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")

app.include_router(admin_router, prefix="/api/v1/admin")
app.include_router(miniapp_router, prefix="/api/v1")
app.include_router(wrong_book_router, prefix="/api/v1/wrong-book", tags=["错题本（学生/家长）"])
app.include_router(labs_router, prefix="/api/v1/labs", tags=["实验室（学生/家长）"])
app.include_router(exam_grading_router, prefix="/api/v1/exam-grading", tags=["试卷批改（学生）"])
app.include_router(web_auth_router, prefix="/api/v1/web-auth")
app.include_router(files_router, prefix="/api/v1/files")


@app.get("/health", tags=["健康检查"])
async def health():
    from app.core.response import ok

    return ok({"status": "healthy"})
