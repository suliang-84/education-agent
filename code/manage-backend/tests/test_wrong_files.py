"""错题原图的签名链接与路径安全（纯函数）"""
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import pytest

from app.services import wrong_files as wf

SECRET = "unit-test-secret"
KEY = "wrong_book/" + "a" * 32 + ".jpg"
NOW = datetime(2026, 11, 27, 10, 0, tzinfo=UTC)


def _parts(url):
    u = urlparse(url)
    q = parse_qs(u.query)
    return u.path, int(q["exp"][0]), q["sig"][0]


def test_normalize_accepts_new_and_legacy_paths():
    assert wf.normalize_key(KEY) == KEY
    assert wf.normalize_key("/uploads/" + KEY) == KEY
    assert wf.normalize_key(None) is None and wf.normalize_key("") is None


@pytest.mark.parametrize("bad", ["../../etc/passwd", "wrong_book/../x.jpg", "wrong_book/abc.jpg", "other/" + "a" * 32 + ".jpg",
                                 "wrong_book/" + "a" * 32 + ".exe", "wrong_book/" + "A" * 32 + ".jpg", "/etc/passwd"])
def test_normalize_rejects_unsafe_or_unknown_keys(bad):
    assert wf.normalize_key(bad) is None


def test_signed_url_roundtrip():
    url = wf.signed_url(KEY, NOW, SECRET)
    path, exp, sig = _parts(url)
    assert path == f"/api/v1/files/{KEY}"
    assert wf.verify(KEY, exp, sig, NOW + timedelta(minutes=5), SECRET)


def test_default_ttl_is_30_minutes():
    _, exp, _ = _parts(wf.signed_url(KEY, NOW, SECRET))
    assert exp == int((NOW + timedelta(minutes=30)).timestamp())


def test_expired_link_is_rejected():
    _, exp, sig = _parts(wf.signed_url(KEY, NOW, SECRET, ttl_seconds=600))
    assert not wf.verify(KEY, exp, sig, NOW + timedelta(minutes=11), SECRET)


def test_tampering_is_rejected():
    _, exp, sig = _parts(wf.signed_url(KEY, NOW, SECRET))
    other = "wrong_book/" + "b" * 32 + ".jpg"
    assert not wf.verify(other, exp, sig, NOW, SECRET)                 # 换文件
    assert not wf.verify(KEY, exp + 3600, sig, NOW, SECRET)            # 改过期时间
    assert not wf.verify(KEY, exp, sig[:-1] + ("0" if sig[-1] != "0" else "1"), NOW, SECRET)   # 改签名
    assert not wf.verify(KEY, exp, sig, NOW, "another-secret")         # 密钥不同


def test_signed_url_for_unsafe_path_is_none():
    assert wf.signed_url_for("../x", NOW, SECRET) is None
    assert wf.signed_url_for(None, NOW, SECRET) is None
    assert wf.signed_url_for("/uploads/" + KEY, NOW, SECRET).startswith("/api/v1/files/wrong_book/")
