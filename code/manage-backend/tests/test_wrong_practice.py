from types import SimpleNamespace

from app.services import wrong_practice as wp


def test_difficulty_ratio_prefers_origin():
    r = wp.difficulty_ratio(["EASY", "MEDIUM", "HARD", "MEDIUM", None], "MEDIUM")
    assert r == {"EASY": 1.0, "MEDIUM": 3.0, "HARD": 1.0}
    assert wp.difficulty_ratio([], "EASY") == {}


def test_question_payload_has_no_answer():
    q = SimpleNamespace(id=7, question_type="SINGLE_CHOICE", difficulty="EASY", stem="下列正确的是（ ）\nA. 甲\nB. 乙",
                        answer={"type": "SINGLE_CHOICE", "correct": "B"})
    p = wp.question_payload(2, q)
    assert p["index"] == 2 and p["question_id"] == 7 and p["answer_mode"] == "single"
    assert [o["key"] for o in p["options"]] == ["A", "B"]
    assert "correct" not in str(p) and "answer" not in p


def test_constants():
    assert wp.PRACTICE_SIZE == 3 and wp.PRACTICE_WEIGHT == 0.7


def test_split_kps_ids_and_names():
    assert wp.split_kps([160, "余角", " 补角 ", 160, "余角", True, None]) == ([160], ["余角", "补角"])
    assert wp.split_kps(None) == ([], [])
