import os
import pathlib
import tempfile

from fastapi.testclient import TestClient

from ytsys.dashboard import create_app

with tempfile.TemporaryDirectory() as td:
    td = pathlib.Path(td)
    os.environ.pop("YT_ALLOWED_HOSTS", None)
    app = create_app(td / "t.db", td / "PAUSE", td / "b", require_login=False)
    assert TestClient(app, base_url="http://192.168.1.50:8000").get("/ai").status_code == 403
    print("1 ok: an unknown address is refused by default")
    os.environ["YT_ALLOWED_HOSTS"] = "192.168.1.50"
    app = create_app(td / "t.db", td / "PAUSE", td / "b", require_login=False)
    assert TestClient(app, base_url="http://192.168.1.50:8000").get("/ai").status_code == 200
    assert TestClient(app, base_url="http://192.168.1.99:8000").get("/ai").status_code == 403
    print("2 ok: only the listed address is accepted")
print("ALL HOST CHECKS PASSED")
