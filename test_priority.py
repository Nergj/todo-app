import importlib
import sqlite3

import pytest


@pytest.fixture()
def load(tmp_path, monkeypatch):
    path = str(tmp_path / "test.db")
    monkeypatch.setenv("TODO_DB", path)

    def _load():
        import app
        return importlib.reload(app).app.test_client()

    return _load, path


def priorities(path):
    db = sqlite3.connect(path)
    result = [r[0] for r in db.execute("SELECT priority FROM tasks ORDER BY id")]
    db.close()
    return result


def test_default_is_medium(load):
    start, path = load
    start().post("/add", data={"title": "a"})
    assert priorities(path) == ["Medium"]


@pytest.mark.parametrize("value", ["Low", "Medium", "High"])
def test_add_each_priority(load, value):
    start, path = load
    client = start()
    client.post("/add", data={"title": "a", "priority": value})
    assert priorities(path) == [value]
    assert value in client.get("/").get_data(as_text=True)


def test_edit_priority(load):
    start, path = load
    client = start()
    client.post("/add", data={"title": "a"})
    client.post("/edit/1", data={"title": "a", "priority": "High"})
    assert priorities(path) == ["High"]
    assert 'priority-high">زیاد</span>' in client.get("/").get_data(as_text=True)


def test_invalid_priority_rejected(load):
    start, path = load
    res = start().post("/add", data={"title": "a", "priority": "Urgent"})
    assert res.status_code == 400
    assert priorities(path) == []


def test_migration_keeps_old_tasks(load):
    start, path = load
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, "
               "description TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'pending', "
               "created_at TEXT NOT NULL)")
    db.execute("INSERT INTO tasks (title, created_at) VALUES ('old', '2026-01-01 10:00')")
    db.commit()
    db.close()
    assert "old" in start().get("/").get_data(as_text=True)
    assert priorities(path) == ["Medium"]
    