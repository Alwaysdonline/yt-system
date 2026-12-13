import pathlib
import tempfile
import threading
import time

from fastapi.testclient import TestClient

from ytsys import taskqueue as q
from ytsys.dashboard import create_app
from ytsys.db import connect, migrate
from ytsys.llm import LLMUnavailable, trim_history

calls = []
gate = threading.Event()
gate.set()


def fake(messages, kind="fast"):
    calls.append((kind, list(messages)))
    gate.wait(10)
    if messages[-1]["content"] == "boom":
        raise LLMUnavailable("local model not reachable: test")
    return {"text": "<b>hi</b> reply", "model": "fake-" + kind, "prompt_tokens": 50,
            "gen_tokens": 20, "tokens_per_s": 8.0, "load_s": 0.0, "total_s": 2.5, "num_ctx": 4096}


H = {"X-YT": "1"}


def wait_done(c, cid, timeout=5):
    end = time.time() + timeout
    while time.time() < end:
        j = c.get("/api/chat/%d/status" % cid, headers=H).json()["job"]
        if j and j["status"] != "running":
            return j
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def msgs_of(c, cid):
    return c.get("/api/chat/%d" % cid, headers=H).json()["messages"]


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
    assert ">AI<" in c.get("/").text and "<b>hi</b> reply" not in r.text
    print("1 ok: AI page loads with the activity feed and is in the menu")

    r = c.post("/api/chat", json={"message": "hello", "model": "fast"}, headers=H)
    j = r.json()
    assert r.status_code == 200 and j["conversation_id"] == 1 and j["job_id"] and "assistant" not in j
    assert wait_done(c, 1)["status"] == "done"
    m = msgs_of(c, 1)
    assert [x["role"] for x in m] == ["user", "assistant"] and m[1]["tokens_per_s"] == 8.0
    assert m[1]["model"] == "fake-fast"
    assert c.get("/api/chat/conversations", headers=H).json()["conversations"][0]["title"] == "hello"
    print("2 ok: sending returns at once; the reply is saved later with its token and speed numbers")

    c.post("/api/chat", json={"conversation_id": 1, "message": "again", "model": "fast"}, headers=H)
    wait_done(c, 1)
    assert len(calls[-1][1]) == 3
    c.post("/api/chat", json={"conversation_id": 1, "message": "think", "model": "deep"}, headers=H)
    wait_done(c, 1)
    assert calls[-1][0] == "deep" and msgs_of(c, 1)[-1]["model"] == "fake-deep"
    print("3 ok: history is sent, and the Fast/Deep switch picks the model")

    gate.clear()
    assert c.post("/api/chat", json={"conversation_id": 1, "message": "slow one", "model": "deep"},
                  headers=H).status_code == 200
    time.sleep(1.2)
    reloaded = TestClient(app, base_url="http://127.0.0.1")
    s = reloaded.get("/api/chat/1/status", headers=H).json()
    assert s["job"]["status"] == "running" and s["job"]["elapsed"] >= 1 and s["busy_conversation"] == 1
    m = msgs_of(reloaded, 1)
    assert m[-1]["role"] == "user" and m[-1]["content"] == "slow one"
    print("4 ok: after a reload mid-reply, the server still reports the running job and its elapsed time")

    assert c.post("/api/chat", json={"message": "other", "model": "fast"}, headers=H).status_code == 409
    assert c.delete("/api/chat/1", headers=H).status_code == 409
    assert len(c.get("/api/chat/conversations", headers=H).json()["conversations"]) == 1
    print("5 ok: a second message and a delete are refused while the model is busy")

    gate.set()
    assert wait_done(reloaded, 1)["status"] == "done"
    assert msgs_of(reloaded, 1)[-1]["role"] == "assistant"
    print("6 ok: when it finishes, the reply is in the saved conversation")

    c.post("/api/chat", json={"conversation_id": 1, "message": "boom", "model": "fast"}, headers=H)
    done = wait_done(c, 1)
    assert done["status"] == "failed" and "not reachable" in done["error"]
    assert msgs_of(c, 1)[-1]["role"] == "user"
    r = c.post("/api/chat", json={"conversation_id": 1, "message": "ok again", "model": "fast"}, headers=H)
    assert r.status_code == 200 and wait_done(c, 1)["status"] == "done"
    print("7 ok: a model failure is recorded with a clear error, nothing is lost, the next message works")

    con = connect(db)
    con.execute("INSERT INTO chat_jobs(conversation_id, model_kind) VALUES(1,'fast')")
    con.close()
    create_app(db, td / "PAUSE", td / "b", llm_chat=fake, require_login=False)
    con = connect(db)
    row = con.execute("SELECT status, error FROM chat_jobs ORDER BY id DESC LIMIT 1").fetchone()
    con.close()
    assert row[0] == "interrupted" and "restarted" in row[1]
    print("8 ok: a job left running by a server restart is marked interrupted")

    con = connect(db)
    con.execute("INSERT INTO chat_jobs(conversation_id, model_kind, started_at) "
                "VALUES(1,'fast', datetime('now','-40 minutes'))")
    con.close()
    r = c.post("/api/chat", json={"conversation_id": 1, "message": "after stale", "model": "fast"}, headers=H)
    assert r.status_code == 200 and wait_done(c, 1)["status"] == "done"
    con = connect(db)
    old = con.execute("SELECT status FROM chat_jobs WHERE started_at < datetime('now','-30 minutes')").fetchone()
    con.close()
    assert old[0] == "failed"
    print("9 ok: a job stuck for over 30 minutes is cleared, so chat cannot stay blocked")

    assert c.post("/api/chat", json={"message": "x", "model": "fast"}).status_code == 403
    bad = TestClient(app, base_url="http://evil.example")
    assert bad.get("/ai").status_code == 403
    assert bad.get("/api/chat/1/status", headers=H).status_code == 403
    assert c.delete("/api/chat/1").status_code == 403
    print("10 ok: requests without the header or from another host name are refused")

    assert c.post("/api/chat", json={"message": "x", "model": "huge"}, headers=H).status_code == 400
    assert c.post("/api/chat", json={"message": "   ", "model": "fast"}, headers=H).status_code == 400
    assert c.post("/api/chat", json={"message": "x" * 4001, "model": "fast"}, headers=H).status_code == 400
    print("11 ok: unknown model, empty message and oversized message are refused")

    ev = c.get("/api/activity", headers=H).json()["events"]
    assert ev and ev[0]["event"] == "enqueued"
    assert c.delete("/api/chat/1", headers=H).status_code == 200
    assert c.delete("/api/chat/1", headers=H).status_code == 404
    con = connect(db)
    left = con.execute("SELECT (SELECT COUNT(*) FROM chat_messages), (SELECT COUNT(*) FROM chat_jobs)").fetchone()
    con.close()
    assert tuple(left) == (0, 0)
    print("12 ok: activity feed works; deleting removes the messages and jobs")

msgs = [{"role": "user", "content": "x" * 100} for _ in range(100)]
kept = trim_history(msgs)
assert 1 <= len(kept) <= 61 and kept[-1] is msgs[-1]
assert len(trim_history([{"role": "user", "content": "y" * 9000}])) == 1
print("13 ok: long histories are trimmed to fit the context window")
print("ALL AI PAGE CHECKS PASSED")
