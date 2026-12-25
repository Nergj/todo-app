"""Formal test cases of Phase 2 (TC-01 .. TC-28).

Every test method is one documented test case (see test-cases.docx).
Run with:   python -m pytest -v        or        python -m unittest -v test_cases
"""
import importlib
import os
import runpy
import sqlite3
import tempfile
import unittest

import gc
from unittest import mock

BIG = 2 ** 63  # first integer SQLite cannot store as INTEGER


class TodoCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.path = os.path.join(self.tmp.name, "test.db")
        os.environ["TODO_DB"] = self.path
        import app as app_module

        self.m = importlib.reload(app_module)
        self.m.app.config["TESTING"] = True
        self.m.app.config["PROPAGATE_EXCEPTIONS"] = False  # a crash becomes a 500 response
        self.c = self.m.app.test_client()

    def tearDown(self):
        os.environ.pop("FLASK_DEBUG", None)
        gc.collect()
        self.tmp.cleanup()

    # keep failure messages short when the checked text is a whole HTML page
    def assertIn(self, member, container, msg=None):
        if isinstance(container, str) and len(container) > 200 and member not in container:
            self.fail(f"{member!r} not found in page (page length {len(container)})")
        super().assertIn(member, container, msg)

    def assertNotIn(self, member, container, msg=None):
        if isinstance(container, str) and len(container) > 200 and member in container:
            self.fail(f"{member!r} unexpectedly found in page (page length {len(container)})")
        super().assertNotIn(member, container, msg)

    # ---- helpers
    def add(self, title="خرید کتاب", description=""):
        return self.c.post("/add", data={"title": title, "description": description})

    def rows(self):
        with sqlite3.connect(self.path) as db:
            db.row_factory = sqlite3.Row
            return db.execute("SELECT * FROM tasks ORDER BY id").fetchall()

    def page(self, url="/"):
        return self.c.get(url).get_data(as_text=True)

    def restart(self):
        """Simulate stopping and starting the application again (same database file)."""
        self.m = importlib.reload(self.m)
        self.m.app.config["TESTING"] = True
        self.m.app.config["PROPAGATE_EXCEPTIONS"] = False
        self.c = self.m.app.test_client()


class TestCreateAndValidation(TodoCase):
    def test_TC_01_create_task_with_title_and_description(self):
        """TC-01: ایجاد وظیفه با عنوان و توضیحات معتبر (EP)"""
        res = self.add("خرید کتاب", "کتاب مهندسی نرم‌افزار")
        self.assertEqual(res.status_code, 302)
        r = self.rows()
        self.assertEqual(len(r), 1)
        self.assertEqual((r[0]["title"], r[0]["description"], r[0]["status"]), ("خرید کتاب", "کتاب مهندسی نرم‌افزار", "pending"))
        self.assertTrue(r[0]["created_at"])
        body = self.page()
        self.assertIn("خرید کتاب", body)
        self.assertIn("انجام‌نشده", body)

    def test_TC_02_create_task_with_title_only(self):
        """TC-02: ایجاد وظیفه فقط با عنوان؛ توضیحات اختیاری خالی (EP)"""
        self.assertEqual(self.add("فقط عنوان", "").status_code, 302)
        self.assertEqual(self.rows()[0]["description"], "")

    def test_TC_03_title_length_1_accepted(self):
        """TC-03: عنوان با ۱ نویسه، حداقل طول مجاز (BVA)"""
        self.assertEqual(self.add("الف").status_code, 302)
        self.assertEqual(len(self.rows()), 1)

    def test_TC_04_title_length_100_accepted(self):
        """TC-04: عنوان با ۱۰۰ نویسه، حداکثر طول مجاز (BVA)"""
        self.assertEqual(self.add("x" * 100).status_code, 302)
        self.assertEqual(len(self.rows()[0]["title"]), 100)

    def test_TC_05_title_length_101_rejected(self):
        """TC-05: عنوان با ۱۰۱ نویسه، یک واحد بیش از حداکثر (BVA)"""
        res = self.add("x" * 101)
        self.assertEqual(res.status_code, 400)
        self.assertIn("حداکثر", res.get_data(as_text=True))
        self.assertEqual(len(self.rows()), 0)

    def test_TC_06_empty_title_rejected(self):
        """TC-06: عنوان خالی با ۰ نویسه، یک واحد کمتر از حداقل (BVA)"""
        res = self.add("")
        self.assertEqual(res.status_code, 400)
        self.assertIn("نمی‌تواند خالی باشد", res.get_data(as_text=True))
        self.assertEqual(len(self.rows()), 0)

    def test_TC_07_whitespace_only_title_rejected(self):
        """TC-07: عنوان فقط شامل فاصله (EP کلاس نامعتبر)"""
        self.assertEqual(self.add("     ").status_code, 400)
        self.assertEqual(len(self.rows()), 0)

    def test_TC_08_symbols_only_title_rejected(self):
        """TC-08: عنوان فقط شامل علامت‌ها و بدون حرف یا عدد (EP کلاس نامعتبر)"""
        self.assertEqual(self.add("!!! ???").status_code, 400)
        self.assertEqual(len(self.rows()), 0)

    def test_TC_09_description_length_500_accepted(self):
        """TC-09: توضیحات با ۵۰۰ نویسه، حداکثر طول مجاز (BVA)"""
        self.assertEqual(self.add("عنوان", "d" * 500).status_code, 302)
        self.assertEqual(len(self.rows()[0]["description"]), 500)

    def test_TC_10_description_length_501_rejected(self):
        """TC-10: توضیحات با ۵۰۱ نویسه، یک واحد بیش از حداکثر (BVA)"""
        self.assertEqual(self.add("عنوان", "d" * 501).status_code, 400)
        self.assertEqual(len(self.rows()), 0)

    def test_TC_26_control_character_in_title_rejected(self):
        """TC-26: عنوان یا توضیحات حاوی نویسه‌ی کنترلی (NUL یا خط جدید در عنوان) (EP کلاس نامعتبر)"""
        for bad in ("ab\x00cd", "ab\ncd"):
            self.assertEqual(self.add(bad).status_code, 400, repr(bad))
        self.assertEqual(self.add("عنوان", "ab\x00cd").status_code, 400)
        self.assertEqual(len(self.rows()), 0)

    def test_TC_29_multiline_description_accepted(self):
        """TC-29: توضیحات چندخطی (خط جدید مجاز است) ذخیره می‌شود (EP کلاس معتبر)"""
        self.assertEqual(self.add("عنوان", "خط اول\r\nخط دوم\tبا تب").status_code, 302)
        self.assertEqual(len(self.rows()), 1)
        self.assertEqual(self.c.post("/edit/1", data={"title": "عنوان", "description": "الف\nب"}).status_code, 302)

    def test_TC_24_html_and_sql_input_stored_as_plain_text(self):
        """TC-24: ورودی HTML و SQL به‌صورت متن ساده ذخیره و نمایش داده می‌شود (EP)"""
        xss = "<script>alert(1)</script>"
        sqli = "x'); DROP TABLE tasks;--"
        self.assertEqual(self.add(xss, "<b>bold</b>").status_code, 302)
        self.assertEqual(self.add(sqli).status_code, 302)
        body = self.page()
        self.assertNotIn(xss, body)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", body)
        self.assertEqual([r["title"] for r in self.rows()], [xss, sqli])  # table still exists


class TestView(TodoCase):
    def test_TC_11_view_empty_list(self):
        """TC-11: نمایش فهرست وقتی هیچ وظیفه‌ای ثبت نشده (EP حالت خالی)"""
        res = self.c.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertIn("هنوز وظیفه‌ای ثبت نشده است", res.get_data(as_text=True))

    def test_TC_12_view_several_tasks_newest_first(self):
        """TC-12: نمایش چند وظیفه؛ جدیدترین بالا، همراه وضعیت و زمان (EP حالت غیرخالی)"""
        for t in ("وظیفه-اول", "وظیفه-دوم", "وظیفه-سوم"):
            self.add(t)
        body = self.page()
        pos = [body.index(t) for t in ("وظیفه-سوم", "وظیفه-دوم", "وظیفه-اول")]
        self.assertEqual(pos, sorted(pos))
        self.assertEqual(body.count("انجام‌نشده"), 3)
        self.assertIn(self.rows()[0]["created_at"], body)


class TestEditToggleDelete(TodoCase):
    def test_TC_13_edit_valid(self):
        """TC-13: ویرایش عنوان و توضیحات با مقدار معتبر؛ شناسه، وضعیت و زمان ایجاد ثابت می‌ماند (EP)"""
        self.add("قدیمی", "قدیمی")
        self.c.post("/toggle/1")
        before = self.rows()[0]
        res = self.c.post("/edit/1", data={"title": "جدید", "description": "توضیح جدید"})
        self.assertEqual(res.status_code, 302)
        after = self.rows()[0]
        self.assertEqual((after["title"], after["description"]), ("جدید", "توضیح جدید"))
        self.assertEqual((after["id"], after["status"], after["created_at"]),
                         (before["id"], before["status"], before["created_at"]))

    def test_TC_14_edit_with_empty_title_rejected(self):
        """TC-14: ویرایش با عنوان خالی رد می‌شود و داده‌ی قبلی ذخیره می‌ماند (EP کلاس نامعتبر)"""
        self.add("سالم", "توضیح")
        res = self.c.post("/edit/1", data={"title": "  ", "description": "تغییر"})
        self.assertEqual(res.status_code, 400)
        r = self.rows()[0]
        self.assertEqual((r["title"], r["description"]), ("سالم", "توضیح"))

    def test_TC_15_edit_title_length_101_rejected(self):
        """TC-15: ویرایش با عنوان ۱۰۱ نویسه رد می‌شود (BVA)"""
        self.add("سالم")
        self.assertEqual(self.c.post("/edit/1", data={"title": "x" * 101}).status_code, 400)
        self.assertEqual(self.rows()[0]["title"], "سالم")

    def test_TC_16_toggle_pending_to_done(self):
        """TC-16: تغییر وضعیت از «انجام‌نشده» به «انجام‌شده» (EP)"""
        self.add()
        self.assertEqual(self.c.post("/toggle/1").status_code, 302)
        self.assertEqual(self.rows()[0]["status"], "done")
        self.assertIn("انجام‌شده", self.page())

    def test_TC_17_toggle_done_to_pending(self):
        """TC-17: تغییر وضعیت بازگشتی از «انجام‌شده» به «انجام‌نشده» (EP)"""
        self.add()
        self.c.post("/toggle/1")
        self.c.post("/toggle/1")
        self.assertEqual(self.rows()[0]["status"], "pending")

    def test_TC_18_delete_existing_task(self):
        """TC-18: حذف وظیفه‌ی موجود؛ سایر وظایف دست‌نخورده می‌مانند (EP)"""
        self.add("یک")
        self.add("دو")
        self.assertEqual(self.c.post("/delete/1").status_code, 302)
        self.assertEqual([r["title"] for r in self.rows()], ["دو"])

    def test_TC_20_delete_with_get_not_allowed(self):
        """TC-20: حذف با روش GET مجاز نیست (EP کلاس روش نامعتبر)"""
        self.add()
        self.assertEqual(self.c.get("/delete/1").status_code, 405)
        self.assertEqual(len(self.rows()), 1)


class TestInvalidOperations(TodoCase):
    def check_missing(self, task_id):
        calls = [self.c.get(f"/edit/{task_id}"),
                 self.c.post(f"/edit/{task_id}", data={"title": "x1"}),
                 self.c.post(f"/toggle/{task_id}"),
                 self.c.post(f"/delete/{task_id}")]
        for res in calls:
            self.assertEqual(res.status_code, 404)
            self.assertIn("وظیفه‌ی موردنظر وجود ندارد", res.get_data(as_text=True))

    def test_TC_19_operations_on_missing_task(self):
        """TC-19: ویرایش، تغییر وضعیت و حذف وظیفه‌ی ناموجود (شناسه ۹۹۹) (EP)"""
        self.add()
        self.check_missing(999)
        self.assertEqual(len(self.rows()), 1)

    def test_TC_21_id_boundaries_zero_and_max(self):
        """TC-21: شناسه‌های حدی ۰ و بزرگ‌ترین عدد قابل‌ذخیره در SQLite (BVA)"""
        self.add()
        self.check_missing(0)
        self.check_missing(BIG - 1)

    def test_TC_22_id_beyond_database_range(self):
        """TC-22: شناسه‌ی بزرگ‌تر از بازه‌ی SQLite (۲^۶۳) نباید خطای سرور بدهد (BVA)"""
        self.add()
        self.check_missing(BIG)
        self.check_missing(BIG * 10)

    def test_TC_25_unknown_url_has_correct_message(self):
        """TC-25: آدرس ناموجود پیام «صفحه پیدا نشد» می‌دهد، نه پیام وظیفه (EP)"""
        res = self.c.get("/abc")
        body = res.get_data(as_text=True)
        self.assertEqual(res.status_code, 404)
        self.assertIn("صفحه‌ی موردنظر پیدا نشد", body)
        self.assertNotIn("وظیفه‌ی موردنظر", body)

    def test_TC_28_unexpected_error_shows_persian_page(self):
        """TC-28: خطای غیرمنتظره‌ی سرور، صفحه‌ی خطای فارسی نشان می‌دهد (EP)"""
        with mock.patch.object(self.m, "all_tasks", side_effect=RuntimeError("boom")):
            res = self.c.get("/")
        body = res.get_data(as_text=True)
        self.assertEqual(res.status_code, 500)
        self.assertIn('lang="fa"', body)
        self.assertIn("خطای داخلی", body)
        self.assertNotIn("boom", body)  # internal details are not leaked

    def test_TC_27_debug_mode_off_by_default(self):
        """TC-27: اجرای مستقیم برنامه، حالت debug را به‌طور پیش‌فرض فعال نمی‌کند (EP)"""
        def launched_debug_flag():
            seen = {}
            with mock.patch("flask.Flask.run", lambda self_, *a, **kw: seen.update(kw)):
                runpy.run_path(self.m.__file__, run_name="__main__")
            return seen.get("debug")

        os.environ.pop("FLASK_DEBUG", None)
        self.assertFalse(launched_debug_flag())
        os.environ["FLASK_DEBUG"] = "1"
        self.assertTrue(launched_debug_flag())  # developer can still opt in explicitly


class TestPersistence(TodoCase):
    def test_TC_23_changes_survive_restart(self):
        """TC-23: ماندگاری ایجاد، ویرایش، تغییر وضعیت و حذف پس از اجرای مجدد برنامه (EP)"""
        self.add("الف")
        self.add("ب")
        self.add("ج")
        self.c.post("/edit/1", data={"title": "الف‌ویرایش‌شده", "description": "توضیح"})
        self.c.post("/toggle/2")
        self.c.post("/delete/3")
        self.restart()
        r = {t["id"]: t for t in self.rows()}
        self.assertEqual(set(r), {1, 2})
        self.assertEqual((r[1]["title"], r[1]["description"]), ("الف‌ویرایش‌شده", "توضیح"))
        self.assertEqual(r[2]["status"], "done")
        body = self.page()
        self.assertIn("الف‌ویرایش‌شده", body)
        self.assertNotIn(">ج<", body)


if __name__ == "__main__":
    unittest.main(verbosity=2)
