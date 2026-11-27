"""错题原图文件：只认签名链接（见 services/wrong_files.py）。<img> 带不了登录头，所以靠签名 + 有效期保护"""
from datetime import UTC, datetime

from fastapi import APIRouter, Query
from fastapi.responses import FileResponse

from app.core.config import get_settings
from app.core.exceptions import AppException
from app.services import wrong_files

router = APIRouter()
MEDIA = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}


@router.get("/{key:path}", summary="读取错题原图（签名链接）", include_in_schema=False)
async def read_file(key: str, exp: int = Query(...), sig: str = Query(...)):
    if not wrong_files.verify(key, exp, sig, datetime.now(UTC), get_settings().JWT_SECRET_KEY):
        raise AppException("链接无效或已过期，请刷新页面", 403)
    path = wrong_files.file_path(key)
    if not path:
        raise AppException("图片不存在", 404)
    return FileResponse(path, media_type=MEDIA[key.rsplit(".", 1)[-1]], headers={"Cache-Control": "private, max-age=300", "X-Content-Type-Options": "nosniff"})
