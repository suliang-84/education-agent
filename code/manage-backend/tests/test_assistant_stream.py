"""AI 助教流式接口：SSE 事件格式（纯函数）"""
import json

from app.services.assistant import service


def test_sse_event_format():
    out = service.sse("delta", {"text": "你好"})
    assert out == 'event: delta\ndata: {"text": "你好"}\n\n'
    event, data = out.strip().split("\n")
    assert event == "event: delta" and json.loads(data[len("data: "):]) == {"text": "你好"}
