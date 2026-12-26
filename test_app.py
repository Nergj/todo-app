import importlib
import os
import tempfile
import gc
import pytest


@pytest.fixture()
def client():
    tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    path = os.path.join(tmp.name, "test.db")
    os.environ["TODO_DB"] = path
    os.environ["TODO_DB"] = path
    import app as app_module

    importlib.reload(app_module)
    app_module.app.config["TESTING"] = True
    yield app_module.app.test_client(), app_module, path
    gc.collect()
    tmp.cleanup()


def add_task(c, title="خرید کتاب", description=""):
    return c.post("/add", data={"title": title, "description": description})


def rows(app_module):
    import sqlite3

    with sqlite3.connect(app_module.DB_PATH) as db:
        db.row_factory = sqlite3.Row
        return db.execute("SELECT * FROM tasks ORDER BY id").fetchall()


# ---------------- Sprint 1 (regression) ----------------

def test_empty_list_message(client):
    c, _, _ = client
    res = c.get("/")
    assert res.status_code == 200
    assert "هنوز وظیفه‌ای ثبت نشده است" in res.get_data(as_text=True)


def test_add_and_view_task(client):
    c, _, _ = client
    res = c.post("/add", data={"title": "خرید کتاب", "description": "کتاب مهندسی نرم‌افزار"}, follow_redirects=True)
    body = res.get_data(as_text=True)
    assert "خرید کتاب" in body and "کتاب مهندسی نرم‌افزار" in body
    assert "انجام‌نشده" in body


def test_description_is_optional(client):
    c, _, _ = client
    res = c.post("/add", data={"title": "فقط عنوان"}, follow_redirects=True)
    assert "فقط عنوان" in res.get_data(as_text=True)


@pytest.mark.parametrize("bad_title", ["", "   ", "!!!", "x" * 101])
def test_invalid_title_rejected(client, bad_title):
    c, _, _ = client
    res = c.post("/add", data={"title": bad_title})
    assert res.status_code == 400
    assert "<li" not in c.get("/").get_data(as_text=True)


def test_persistence_after_restart(client):
    c, app_module, path = client
    c.post("/add", data={"title": "ماندگار"})
    importlib.reload(app_module)  # simulates restarting the application
    app_module.app.config["TESTING"] = True
    res = app_module.app.test_client().get("/")
    assert "ماندگار" in res.get_data(as_text=True)


# ---------------- Sprint 2: edit ----------------

def test_edit_page_prefilled(client):
    c, _, _ = client
    add_task(c, "عنوان قدیمی", "توضیح قدیمی")
    res = c.get("/edit/1")
    body = res.get_data(as_text=True)
    assert res.status_code == 200
    assert "عنوان قدیمی" in body and "توضیح قدیمی" in body


def test_edit_title_and_description(client):
    c, app_module, _ = client
    add_task(c, "قدیمی", "قدیمی")
    res = c.post("/edit/1", data={"title": "جدید", "description": "توضیح جدید"}, follow_redirects=True)
    body = res.get_data(as_text=True)
    assert "جدید" in body and "توضیح جدید" in body and "قدیمی" not in body
    r = rows(app_module)[0]
    assert (r["title"], r["description"]) == ("جدید", "توضیح جدید")


def test_edit_keeps_id_status_and_created_at(client):
    c, app_module, _ = client
    add_task(c, "الف")
    c.post("/toggle/1")
    before = rows(app_module)[0]
    c.post("/edit/1", data={"title": "ب"})
    after = rows(app_module)[0]
    assert after["id"] == before["id"]
    assert after["status"] == "done"
    assert after["created_at"] == before["created_at"]


@pytest.mark.parametrize("bad_title", ["", "   ", "!!!", "x" * 101])
def test_edit_invalid_title_rejected_and_not_saved(client, bad_title):
    c, app_module, _ = client
    add_task(c, "سالم", "توضیح")
    res = c.post("/edit/1", data={"title": bad_title, "description": "تغییر"})
    assert res.status_code == 400
    r = rows(app_module)[0]
    assert (r["title"], r["description"]) == ("سالم", "توضیح")


def test_edit_description_too_long_rejected(client):
    c, _, _ = client
    add_task(c, "سالم")
    res = c.post("/edit/1", data={"title": "سالم", "description": "x" * 501})
    assert res.status_code == 400


def test_edit_can_clear_description(client):
    c, app_module, _ = client
    add_task(c, "سالم", "توضیح")
    c.post("/edit/1", data={"title": "سالم", "description": ""})
    assert rows(app_module)[0]["description"] == ""


# ---------------- Sprint 2: toggle status ----------------

def test_toggle_pending_to_done_and_back(client):
    c, app_module, _ = client
    add_task(c)
    assert rows(app_module)[0]["status"] == "pending"
    c.post("/toggle/1")
    assert rows(app_module)[0]["status"] == "done"
    body = c.get("/").get_data(as_text=True)
    assert "انجام‌شده" in body
    c.post("/toggle/1")
    assert rows(app_module)[0]["status"] == "pending"


def test_toggle_only_affects_target_task(client):
    c, app_module, _ = client
    add_task(c, "یک")
    add_task(c, "دو")
    c.post("/toggle/2")
    st = {r["id"]: r["status"] for r in rows(app_module)}
    assert st == {1: "pending", 2: "done"}


# ---------------- Sprint 2: delete ----------------

def test_delete_task(client):
    c, app_module, _ = client
    add_task(c, "یک")
    add_task(c, "دو")
    res = c.post("/delete/1", follow_redirects=True)
    assert res.status_code == 200
    assert [r["title"] for r in rows(app_module)] == ["دو"]


def test_delete_last_task_shows_empty_message(client):
    c, _, _ = client
    add_task(c)
    res = c.post("/delete/1", follow_redirects=True)
    assert "هنوز وظیفه‌ای ثبت نشده است" in res.get_data(as_text=True)


def test_delete_requires_post(client):
    c, app_module, _ = client
    add_task(c)
    assert c.get("/delete/1").status_code == 405
    assert len(rows(app_module)) == 1


# ---------------- Sprint 2: invalid conditions ----------------

@pytest.mark.parametrize(
    "method,url,data",
    [
        ("get", "/edit/999", None),
        ("post", "/edit/999", {"title": "x1"}),
        ("post", "/toggle/999", None),
        ("post", "/delete/999", None),
    ],
)
def test_missing_task_returns_404(client, method, url, data):
    c, _, _ = client
    res = getattr(c, method)(url, data=data)
    assert res.status_code == 404
    assert "وجود ندارد" in res.get_data(as_text=True)


def test_deleted_task_cannot_be_edited(client):
    c, _, _ = client
    add_task(c)
    c.post("/delete/1")
    assert c.post("/edit/1", data={"title": "دوباره"}).status_code == 404


def test_ids_not_reused_after_delete(client):
    c, app_module, _ = client
    add_task(c, "یک")
    c.post("/delete/1")
    add_task(c, "دو")
    assert rows(app_module)[0]["id"] == 2


# ---------------- Sprint 2: persistence of changes ----------------

def test_edit_toggle_delete_persist_after_restart(client):
    c, app_module, _ = client
    add_task(c, "الف")
    add_task(c, "ب")
    add_task(c, "ج")
    c.post("/edit/1", data={"title": "الف‌ویرایش‌شده", "description": "توضیح"})
    c.post("/toggle/2")
    c.post("/delete/3")

    importlib.reload(app_module)  # simulates restarting the application
    app_module.app.config["TESTING"] = True
    r = {t["id"]: t for t in rows(app_module)}
    assert set(r) == {1, 2}
    assert r[1]["title"] == "الف‌ویرایش‌شده" and r[1]["description"] == "توضیح"
    assert r[2]["status"] == "done"
    body = app_module.app.test_client().get("/").get_data(as_text=True)
    assert "الف‌ویرایش‌شده" in body


# ---------------- Sprint 2: retrospective action (limits defined once) ----------------

def test_form_maxlength_matches_server_limits(client):
    """Sprint 1 had maxlength=200 in the form but 100 on the server; keep them in sync."""
    c, app_module, _ = client
    add_task(c)
    for url in ("/", "/edit/1"):
        body = c.get(url).get_data(as_text=True)
        assert f'name="title" maxlength="{app_module.MAX_TITLE}"' in body
        assert f'maxlength="{app_module.MAX_DESCRIPTION}"' in body


# ---------------- Phase 3: task priority ----------------

@pytest.mark.parametrize("priority", ["Low", "Medium", "High"])
def test_add_with_priority(client, priority):
    c, app_module, _ = client
    c.post("/add", data={"title": "کار", "priority": priority})
    assert rows(app_module)[0]["priority"] == priority


def test_default_priority_is_medium(client):
    c, app_module, _ = client
    add_task(c)
    assert rows(app_module)[0]["priority"] == "Medium"


def test_edit_priority(client):
    c, app_module, _ = client
    add_task(c)
    c.post("/edit/1", data={"title": "کار", "priority": "High"})
    assert rows(app_module)[0]["priority"] == "High"
    body = c.get("/edit/1").get_data(as_text=True)
    assert 'value="High" selected' in body


def test_priority_shown_in_list(client):
    c, _, _ = client
    c.post("/add", data={"title": "کار", "priority": "High"})
    assert "priority-high" in c.get("/").get_data(as_text=True)


def test_invalid_priority_rejected(client):
    c, app_module, _ = client
    res = c.post("/add", data={"title": "کار", "priority": "Urgent"})
    assert res.status_code == 400
    assert len(rows(app_module)) == 0


def test_old_tasks_get_medium_after_migration(client):
    import sqlite3

    _, app_module, path = client
    with sqlite3.connect(path) as db:
        db.execute("DROP TABLE tasks")
        db.execute(
            "CREATE TABLE tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, "
            "description TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'pending', "
            "created_at TEXT NOT NULL)"
        )
        db.execute("INSERT INTO tasks (title, created_at) VALUES ('قدیمی', '2026-01-01 10:00')")
    app_module.init_db()
    r = rows(app_module)[0]
    assert (r["title"], r["priority"]) == ("قدیمی", "Medium")
