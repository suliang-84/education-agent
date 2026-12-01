from fastapi import APIRouter

from app.api.v1.admin.users import router as users_router
from app.api.v1.admin.cognitive import router as cognitive_router
from app.api.v1.admin.questions import router as questions_router
from app.api.v1.admin.training import router as training_router
from app.api.v1.admin.wrong_book import router as wrong_book_router
from app.api.v1.admin.labs import router as labs_router
from app.api.v1.admin.exam_grading import router as exam_grading_router

router = APIRouter()
router.include_router(users_router, tags=["用户管理"])
router.include_router(cognitive_router, tags=["五力测试题"])
router.include_router(questions_router, tags=["题库管理"])
router.include_router(training_router, tags=["训练配置"])
router.include_router(wrong_book_router, tags=["错题识别监控"])
router.include_router(labs_router, tags=["实验管理"])
router.include_router(exam_grading_router, tags=["试卷批改配置"])
