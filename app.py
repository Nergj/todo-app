import os
import sqlite3
import unicodedata
from datetime import datetime
from contextlib import closing
from flask import Flask, abort, g, redirect, render_template, request, url_for

DB_PATH = os.environ.get("TODO_DB", os.path.join(os.path.dirname(__file__), "todo.db"))
MAX_TITLE = 100
MAX_DESCRIPTION = 500
MAX_ID = 2 ** 63 - 1          # largest value an SQLite INTEGER column can hold
TASK_NOT_FOUND = "task-not-found"

app = Flask(__name__)


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    with sqlite3.connect(DB_PATH) as db:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                title       TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                status      TEXT NOT NULL DEFAULT 'pending',
                created_at  TEXT NOT NULL
            )
            """
        )


def has_control_chars(text, allowed=""):
    """True if text contains control characters (NUL, line breaks, ...) other than `allowed`."""
    return any(unicodedata.category(ch) == "Cc" and ch not in allowed for ch in text)


def validate(title, description):
    """Return (clean_title, clean_description, error_message)."""
    title = (title or "").strip()
    description = (description or "").strip()
    if not title:
        return title, description, "عنوان وظیفه نمی‌تواند خالی باشد."
    if len(title) > MAX_TITLE:
        return title, description, f"عنوان حداکثر {MAX_TITLE} نویسه می‌تواند باشد."
    if has_control_chars(title):
        return title, description, "عنوان نباید نویسه‌ی کنترلی (مانند خط جدید) داشته باشد."
    if not any(ch.isalnum() for ch in title):
        return title, description, "عنوان باید حداقل یک حرف یا عدد داشته باشد."
    if len(description) > MAX_DESCRIPTION:
        return title, description, f"توضیحات حداکثر {MAX_DESCRIPTION} نویسه می‌تواند باشد."
    if has_control_chars(description, allowed="\n\r\t"):
        return title, description, "توضیحات نباید نویسه‌ی کنترلی غیرمجاز داشته باشد."
    return title, description, None


def all_tasks():
    return get_db().execute("SELECT * FROM tasks ORDER BY id DESC").fetchall()


def get_task_or_404(task_id):
    """Fetch one task; a missing task is a handled error (404), not a crash."""
    if not 0 < task_id <= MAX_ID:  # ids outside SQLite's range can never exist
        abort(404, description=TASK_NOT_FOUND)
    task = get_db().execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if task is None:
        abort(404, description=TASK_NOT_FOUND)
    return task


@app.errorhandler(404)
def not_found(err):
    if err.description == TASK_NOT_FOUND:
        message = "وظیفه‌ی موردنظر وجود ندارد (ممکن است قبلاً حذف شده باشد)."
    else:
        message = "صفحه‌ی موردنظر پیدا نشد."
    return render_template("error.html", message=message), 404


@app.errorhandler(405)
def method_not_allowed(_err):
    return render_template("error.html", message="این درخواست مجاز نیست."), 405


@app.errorhandler(500)
def server_error(_err):
    # details stay in the server log; the user only sees a generic Persian message
    return render_template("error.html", message="خطای داخلی در برنامه رخ داد. لطفاً دوباره تلاش کنید."), 500


# ---------- Sprint 1: add + view ----------

@app.get("/")
def index():
    return render_template("index.html", tasks=all_tasks(), error=None, form={})


@app.post("/add")
def add():
    title, description, error = validate(
        request.form.get("title"), request.form.get("description")
    )
    if error:
        return (
            render_template(
                "index.html",
                tasks=all_tasks(),
                error=error,
                form={"title": title, "description": description},
            ),
            400,
        )
    db = get_db()
    db.execute(
        "INSERT INTO tasks (title, description, status, created_at) VALUES (?, ?, 'pending', ?)",
        (title, description, datetime.now().strftime("%Y-%m-%d %H:%M")),
    )
    db.commit()
    return redirect(url_for("index"))


# ---------- Sprint 2: edit, toggle status, delete ----------

@app.route("/edit/<int:task_id>", methods=["GET", "POST"])
def edit(task_id):
    task = get_task_or_404(task_id)
    if request.method == "GET":
        return render_template(
            "edit.html",
            task=task,
            error=None,
            form={"title": task["title"], "description": task["description"]},
        )

    title, description, error = validate(
        request.form.get("title"), request.form.get("description")
    )
    if error:
        return (
            render_template(
                "edit.html",
                task=task,
                error=error,
                form={"title": title, "description": description},
            ),
            400,
        )
    db = get_db()
    db.execute(
        "UPDATE tasks SET title = ?, description = ? WHERE id = ?",
        (title, description, task_id),
    )
    db.commit()
    return redirect(url_for("index"))


@app.post("/toggle/<int:task_id>")
def toggle(task_id):
    get_task_or_404(task_id)
    db = get_db()
    db.execute(
        "UPDATE tasks SET status = CASE status WHEN 'pending' THEN 'done' ELSE 'pending' END "
        "WHERE id = ?",
        (task_id,),
    )
    db.commit()
    return redirect(url_for("index"))


@app.post("/delete/<int:task_id>")
def delete(task_id):
    get_task_or_404(task_id)
    db = get_db()
    db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    db.commit()
    return redirect(url_for("index"))


init_db()

if __name__ == "__main__":
    # debug mode exposes the Werkzeug debugger, so it is opt-in:  FLASK_DEBUG=1 python app.py
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
