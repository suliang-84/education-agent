"""错题原图：私有存储 + 签名链接（纯函数，不碰数据库）

原图可能带姓名、学校等个人信息，所以不放在公开静态目录（/uploads），而是放在 PRIVATE_ROOT 下，
接口返回的是**带签名和有效期的临时地址**：/api/v1/files/wrong_book/xxxx.jpg?exp=…&sig=…
- 谁能拿到地址：由返回图片的接口决定（学生本人 / 绑定的家长 / 管理员），文件接口本身只验签名，因为 <img> 带不了登录头；
- 签名 = HMAC-SHA256(密钥, "key|exp")，改文件名、改过期时间、换密钥都会验不过；
- 默认 30 分钟有效，过期后重新请求接口会拿到新地址。
"""
import hashlib
import hmac
import re
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode

PRIVATE_ROOT = Path(__file__).resolve().parents[2] / "private_uploads"
DIR = "wrong_book"
EXAM_DIR = "exam_grading"          # 试卷批改的页图，同一套私有存储与签名机制
DEFAULT_TTL = 30 * 60
URL_PREFIX = "/api/v1/files/"
_KEY_RE = re.compile(rf"^({DIR}|{EXAM_DIR})/[0-9a-f]{{32}}\.(jpg|png|webp)$")


def normalize_key(path: str | None) -> str | None:
    """库里存的图片路径 → 受信的相对 key；不合规（路径穿越、未知目录 / 扩展名）一律返回 None。
    兼容早期存成 /uploads/wrong_book/xxx 的写法"""
    if not path:
        return None
    key = path[len("/uploads/"):] if path.startswith("/uploads/") else path
    return key if _KEY_RE.match(key) else None


def _sig(key: str, exp: int, secret: str) -> str:
    return hmac.new(secret.encode(), f"{key}|{exp}".encode(), hashlib.sha256).hexdigest()


def signed_url(key: str, now: datetime, secret: str, ttl_seconds: int = DEFAULT_TTL) -> str:
    exp = int((now + timedelta(seconds=ttl_seconds)).timestamp())
    return f"{URL_PREFIX}{key}?{urlencode({'exp': exp, 'sig': _sig(key, exp, secret)})}"


def verify(key: str, exp: int, sig: str, now: datetime, secret: str) -> bool:
    if not _KEY_RE.match(key) or exp < int(now.timestamp()):
        return False
    return hmac.compare_digest(_sig(key, exp, secret), sig or "")


def signed_url_for(path: str | None, now: datetime, secret: str, ttl_seconds: int = DEFAULT_TTL) -> str | None:
    """库里的图片路径 → 临时地址；没有图片 / 路径不合规返回 None"""
    key = normalize_key(path)
    return signed_url(key, now, secret, ttl_seconds) if key else None


def file_path(key: str) -> Path | None:
    """key → 磁盘文件；先找私有目录，再兼容早期放在 uploads 下的旧文件；不存在返回 None"""
    for root in (PRIVATE_ROOT, Path(__file__).resolve().parents[2] / "uploads"):
        p = root / key
        if p.is_file():
            return p
    return None


def url(path: str | None) -> str | None:
    """接口返回图片时用：库里的路径 → 当前时刻起 30 分钟有效的临时地址"""
    from datetime import UTC

    from app.core.config import get_settings
    return signed_url_for(path, datetime.now(UTC), get_settings().JWT_SECRET_KEY)


def new_name(ext: str, directory: str = DIR) -> str:
    import uuid
    return f"{directory}/{uuid.uuid4().hex}.{ext}"


def delete_file(path: str | None) -> bool:
    """物理删除原图（私有目录和旧位置都找）；返回是否删掉了文件"""
    key = normalize_key(path)
    if key and key.startswith(f"{EXAM_DIR}/"):
        return False        # 试卷页图被试卷和多道入本的错题共用，错题本的清理不能删；页图的生命周期跟随试卷
    p = file_path(key) if key else None
    if not p:
        return False
    p.unlink(missing_ok=True)
    return True
