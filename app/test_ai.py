import pathlib
import tempfile

from fastapi.testclient import TestClient

from ytsys import taskqueue as q
from ytsys.dashboard import create_app
from ytsys.db import connect, migrate
from ytsys.llm import LLMUnavailable, trim_history

calls = []


def fake(messages, kind="fast"):
    calls.append((kind, list(messages)))
    if kind == "deep" and messages[-1]["content"] == "boom":
        raise LLMUnavailable("local model not reachable: test")
    return {"text": "<b>hi</b> reply", "model": "fake-" + kind, "prompt_tokens": 50,
            "gen_tokens": 20, "tokens_per_s": 8.0, "load_s": 0.0, "total_s": 2.5, "num_ctx": 4096}


H = {"X-YT": "1"}
with tempfile.TemporaryDirectory() as td:
    td = pathlib.Path(td)
    db = td / "t.db"
    con = connect(db)
    migrate(con)
    q.enqueue(con, "script", "write_script")
    con.close()
    app = create_app(db, td / "PAUSE", td / "b", llm_chat=fake, require_login=False)
    c = TestClient(app, base_url="http://127.0.0.1")

    r = c.get("/ai")
    assert r.status_code == 200 and "Local model server" in r.text and "enqueued" in r.text
    assert ">AI<" in c.get("/").text
    print("1 ok: AI page loads, shows the activity feed, and is in the menu")

    r = c.post("/api/chat", json={"message": "hello", "model": "fast"}, headers=H)
    assert r.status_code == 200 and r.json()["conversation_id"] == 1
    assert r.json()["assistant"]["model"] == "fake-fast"
    msgs = c.get("/api/chat/1", headers=H).json()["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant"] and msgs[1]["tokens_per_s"] == 8.0
    assert c.get("/api/chat/conversations", headers=H).json()["conversations"][0]["title"] == "hello"
    print("2 ok: a chat turn is saved with its token and speed numbers")

    c.post("/api/chat", json={"conversation_id": 1, "message": "again", "model": "fast"}, headers=H)
    assert len(calls[-1][1]) == 3
    r = c.post("/api/chat", json={"conversation_id": 1, "message": "think", "model": "deep"}, headers=H)
    assert r.json()["assistant"]["model"] == "fake-deep" and calls[-1][0] == "deep"
    print("3 ok: history is sent, and the Fast/Deep switch picks the model")

    assert c.post("/api/chat", json={"message": "x", "model": "fast"}).status_code == 403
    bad = TestClient(app, base_url="http://evil.example")
    assert bad.get("/ai").status_code == 403
    assert bad.get("/api/chat/conversations", headers=H).status_code == 403
    assert c.delete("/api/chat/1").status_code == 403
    print("4 ok: requests without the header or from another host name are refused")

    assert c.post("/api/chat", json={"message": "x", "model": "huge"}, headers=H).status_code == 400
    assert c.post("/api/chat", json={"message": "   ", "model": "fast"}, headers=H).status_code == 400
    assert c.post("/api/chat", json={"message": "x" * 4001, "model": "fast"}, headers=H).status_code == 400
    print("5 ok: unknown model, empty message and oversized message are refused")

    r = c.post("/api/chat", json={"conversation_id": 1, "message": "boom", "model": "deep"}, headers=H)
    assert r.status_code == 503 and r.json()["conversation_id"] == 1 and "not reachable" in r.json()["detail"]
    msgs = c.get("/api/chat/1", headers=H).json()["messages"]
    assert len(msgs) == 7 and msgs[-1]["role"] == "user"
    print("6 ok: if the model is down, the user gets a clear error and nothing is lost")

    assert "<b>hi</b> reply" not in c.get("/ai").text
    print("7 ok: chat text is never put into the page as HTML on the server")

    assert c.delete("/api/chat/1", headers=H).status_code == 200
    assert c.delete("/api/chat/1", headers=H).status_code == 404
    con = connect(db)
    left = con.execute("SELECT COUNT(*) FROM chat_messages WHERE conversation_id=1").fetchone()[0]
    con.close()
    assert left == 0
    print("8 ok: deleting a conversation removes all its messages")

    ev = c.get("/api/activity", headers=H).json()["events"]
    assert ev and ev[0]["event"] == "enqueued"
    print("9 ok: activity endpoint returns task events")

msgs = [{"role": "user", "content": "x" * 100} for _ in range(100)]
kept = trim_history(msgs)
assert 1 <= len(kept) <= 61 and kept[-1] is msgs[-1]
assert len(trim_history([{"role": "user", "content": "y" * 9000}])) == 1
print("10 ok: long histories are trimmed to fit the context window")
print("ALL AI PAGE CHECKS PASSED")
