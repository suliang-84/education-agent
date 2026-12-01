"""试卷页图沿用错题原图的私有存储与签名链接：exam_grading/ 目录也能签名、验签"""
from datetime import UTC, datetime, timedelta

from app.services import wrong_files

SECRET = "test-secret"
NOW = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)


def test_new_name_supports_exam_dir_and_keeps_wrong_book_default():
    assert wrong_files.new_name("jpg").startswith("wrong_book/")
    name = wrong_files.new_name("png", wrong_files.EXAM_DIR)
    assert name.startswith("exam_grading/") and name.endswith(".png")
    assert wrong_files.normalize_key(name) == name


def test_exam_key_signs_and_verifies():
    key = wrong_files.new_name("jpg", wrong_files.EXAM_DIR)
    url = wrong_files.signed_url(key, NOW, SECRET)
    assert url.startswith(f"/api/v1/files/{key}?")
    exp = int((NOW + timedelta(seconds=wrong_files.DEFAULT_TTL)).timestamp())
    sig = wrong_files._sig(key, exp, SECRET)
    assert wrong_files.verify(key, exp, sig, NOW, SECRET)
    assert not wrong_files.verify(key, exp, sig, NOW + timedelta(hours=1), SECRET)      # 过期
    assert not wrong_files.verify(key, exp, "bad", NOW, SECRET)                         # 签名不对


def test_rejects_unknown_dir_and_path_traversal():
    assert wrong_files.normalize_key("other/" + "a" * 32 + ".jpg") is None
    assert wrong_files.normalize_key("exam_grading/../" + "a" * 32 + ".jpg") is None


def test_delete_file_never_removes_exam_pages_but_still_removes_wrong_book_images():
    """试卷页图被多道入本的错题共用，错题本的清理任务误删会让试卷和错题同时看不到图；错题原图照常能删"""
    exam_key = wrong_files.new_name("png", wrong_files.EXAM_DIR)
    book_key = wrong_files.new_name("png")
    for key in (exam_key, book_key):
        f = wrong_files.PRIVATE_ROOT / key
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"x")
    try:
        assert wrong_files.delete_file(exam_key) is False and (wrong_files.PRIVATE_ROOT / exam_key).is_file()
        assert wrong_files.delete_file(book_key) is True and not (wrong_files.PRIVATE_ROOT / book_key).exists()
    finally:
        (wrong_files.PRIVATE_ROOT / exam_key).unlink(missing_ok=True)
        (wrong_files.PRIVATE_ROOT / book_key).unlink(missing_ok=True)
