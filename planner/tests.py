from django.contrib.auth.models import User
from django.test import TestCase
from .models import Goal, Habit, Note, Task, Transaction

class SmokeTests(TestCase):
    def test_pages_actions_and_privacy(self):
        a = User.objects.create_user("a", password="x")
        b = User.objects.create_user("b", password="x")
        task = Task.objects.create(user=a, title="t", repeat="daily")
        habit = Habit.objects.create(user=a, title="h")
        Goal.objects.create(user=a, title="g")
        note = Note.objects.create(user=a, title="secret")
        Transaction.objects.create(user=a, title="m", amount=5)
        self.client.force_login(a)
        for url in ["/", "/calendar/", "/tasks/", "/tasks/new/", "/goals/new/", f"/notes/{note.id}/", "/finance/"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.client.post(f"/task/{task.id}/toggle/")
        self.assertEqual(Task.objects.count(), 2)
        self.client.post(f"/habit/{habit.id}/check/")
        self.assertEqual(habit.streak(), 1)
        self.client.post("/tasks/new/", {"title": "q", "due_date": "2026-12-24", "priority": 2, "next": "/"})
        self.assertEqual(Task.objects.count(), 3)
        self.client.force_login(b)
        self.assertEqual(self.client.get(f"/notes/{note.id}/").status_code, 404)
        self.client.logout()
        for url in ["/register/", "/accounts/login/", "/accounts/password_reset/"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)

class StageOneTests(TestCase):
    def test_planners_projects_privacy(self):
        from .models import DayPlan, Project, Routine
        a = User.objects.create_user("a", password="x")
        b = User.objects.create_user("b", password="x")
        p = Project.objects.create(user=a, title="p")
        t = Task.objects.create(user=a, title="t", project=p)
        r = Routine.objects.create(user=a, title="r")
        Habit.objects.create(user=a, title="h")
        self.client.force_login(a)
        self.client.post(f"/task/{t.id}/subtask/", {"title": "s"})
        self.client.post(f"/routine/{r.id}/check/")
        self.client.post("/day/?d=2026-12-25", {"priority_1": "x", "water_glasses": 2})
        self.client.post("/week/", {"goals": "g"})
        self.assertEqual(DayPlan.objects.get().priority_1, "x")
        for url in ["/day/", "/week/", f"/project/{p.id}/", "/projects/", "/blocks/new/", "/routines/", "/day/?d=bad"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.client.force_login(b)
        self.assertEqual(self.client.get(f"/project/{p.id}/").status_code, 404)
        self.client.post("/tasks/new/", {"title": "z", "due_date": "2026-12-25", "priority": 2, "project": p.id})
        self.assertEqual(p.task_set.count(), 1)

class StageOneBTests(TestCase):
    def test_board_month_heatmap(self):
        from .models import MonthPlan
        a = User.objects.create_user("a", password="x")
        t = Task.objects.create(user=a, title="t", remind_on="2026-01-01")
        h = Habit.objects.create(user=a, title="h")
        self.client.force_login(a)
        self.client.post(f"/task/{t.id}/move/", {"to": "doing"})
        t.refresh_from_db()
        self.assertTrue(t.started)
        self.client.post(f"/task/{t.id}/move/", {"to": "done"})
        t.refresh_from_db()
        self.assertTrue(t.done)
        self.client.post("/calendar/?y=2026&m=12", {"goals": "g"})
        self.assertEqual(MonthPlan.objects.get().goals, "g")
        self.client.post(f"/habit/{h.id}/check/")
        self.assertEqual(h.stats()["longest"], 1)
        for url in ["/", "/board/", "/board/?view=priority", f"/habit/{h.id}/", "/habits/", "/habits/new/", "/calendar/"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.client.force_login(User.objects.create_user("b", password="x"))
        self.assertEqual(self.client.get(f"/habit/{h.id}/").status_code, 404)

class StageTwoTests(TestCase):
    def test_profile_notifications_vision(self):
        import io, tempfile
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.test import override_settings
        from .models import Notification, Reminder, VisionItem
        a = User.objects.create_user("a", password="x")
        b = User.objects.create_user("b", password="x")
        Reminder.objects.create(user=a, title="r", date="2026-01-01")
        buf = io.BytesIO()
        Image.new("RGB", (2, 2)).save(buf, "PNG")
        with tempfile.TemporaryDirectory() as tmp, override_settings(MEDIA_ROOT=tmp):
            self.client.force_login(a)
            self.client.post("/vision/new/", {"title": "v", "category": "Travel",
                "image": SimpleUploadedFile("v.png", buf.getvalue(), "image/png")})
            item = VisionItem.objects.get()
            self.client.post("/profile/", {"first_name": "A", "currency": "$"})
            for url in ["/", "/profile/", "/notifications/", "/vision/", "/reminders/", "/reminders/new/", f"/image/vision/{item.id}/"]:
                self.assertEqual(self.client.get(url).status_code, 200, url)
            self.assertEqual(Notification.objects.filter(user=a).count(), 1)
            self.client.force_login(b)
            self.assertEqual(self.client.get(f"/image/vision/{item.id}/").status_code, 404)

class StageThreeTests(TestCase):
    def test_money(self):
        from .models import Budget, Category, SavingsGoal
        a = User.objects.create_user("a", password="x")
        b = User.objects.create_user("b", password="x")
        c = Category.objects.create(user=a, title="Food")
        self.client.force_login(a)
        self.client.post("/finance/new/", {"title": "=x", "kind": "expense", "amount": "40", "date": "2026-12-05", "category": c.id})
        for _ in range(2):
            self.client.post("/budgets/new/", {"title": "b", "category": c.id, "date": "2026-12-20", "amount": "80"})
        self.assertEqual(Budget.objects.count(), 1)
        self.client.post("/savings/new/", {"title": "s", "target": "100", "saved": "25", "target_date": "2027-01-01"})
        self.assertEqual(SavingsGoal.objects.get().percent(), 25)
        page = self.client.get("/money/?m=2026-12")
        self.assertEqual(page.context["budgets"][0]["pct"], 50)
        self.assertIn("'=x", self.client.get("/money/report.csv?m=2026-12").content.decode())
        for url in ["/money/?m=bad", "/categories/", "/budgets/", "/savings/"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.client.force_login(b)
        self.client.post("/finance/new/", {"title": "y", "kind": "expense", "amount": "1", "date": "2026-12-05", "category": c.id})
        self.assertEqual(c.transaction_set.count(), 1)
        self.assertNotIn("=x", self.client.get("/money/report.csv?m=2026-12").content.decode())

class StageFourTests(TestCase):
    def test_wellness(self):
        from .models import Book, DayPlan, Mood, SelfCare, Sleep, today
        a = User.objects.create_user("a", password="x")
        self.client.force_login(a)
        d = today().isoformat()
        for _ in range(2):
            self.client.post("/mood/new/", {"date": d, "mood": 4})
        self.assertEqual(Mood.objects.count(), 1)
        self.client.post("/sleep/new/", {"date": d, "bedtime": "23:00", "wake_time": "06:30", "quality": 4})
        self.assertEqual(Sleep.objects.get().hours(), 7.5)
        self.client.post("/fitness/new/", {"date": d, "title": "walk", "minutes": 30})
        self.client.post("/journal/new/", {"date": d, "title": "j", "body": "sunshine"})
        self.client.post("/reading/new/", {"title": "b", "total_pages": 10, "pages_read": 10})
        self.assertIsNotNone(Book.objects.get().finished_on)
        c = SelfCare.objects.create(user=a, title="c")
        self.client.post(f"/wellness/care/{c.id}/")
        self.client.post("/wellness/", {"water": "1"})
        self.client.post("/wellness/", {"gratitude": "tea"})
        self.assertEqual((DayPlan.objects.get().water_glasses, DayPlan.objects.get().gratitude), (1, "tea"))
        for url in ["/wellness/", "/mood/?q=x", "/sleep/", "/journal/?q=sun", "/fitness/", "/reading/", "/selfcare/"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.client.force_login(User.objects.create_user("b", password="x"))
        self.assertEqual(self.client.post(f"/wellness/care/{c.id}/").status_code, 404)
        self.assertNotContains(self.client.get("/journal/"), "sunshine")

class StageFiveTests(TestCase):
    def test_life_pages(self):
        from .models import Course, Meal, Recipe, ShopItem, Study, Trip, TripItem, today
        a = User.objects.create_user("a", password="x")
        b = User.objects.create_user("b", password="x")
        self.client.force_login(a)
        d = today().isoformat()
        post = self.client.post
        post("/courses/new/", {"title": "c", "kind": "Course", "subject": "AI", "progress": 40})
        post("/study/new/", {"title": "exam", "kind": "Exam", "course": Course.objects.get().id, "date": d})
        post("/applications/new/", {"title": "dev", "company": "Acme", "kind": "Job", "status": "Applied", "interview_date": d})
        post("/checklist/new/", {"title": "cv", "area": "Resume"})
        post("/trips/new/", {"title": "goa", "destination": "Goa", "start_date": d, "end_date": d, "budget": 10})
        trip = Trip.objects.get()
        post("/tripitems/new/", {"trip": trip.id, "title": "hat", "kind": "Packing"})
        post("/recipes/new/", {"title": "r", "ingredients": "rice"})
        post("/meals/new/", {"title": "m", "date": d, "slot": "Lunch", "recipe": Recipe.objects.get().id})
        post("/shopping/new/", {"title": "milk", "list_name": "Grocery"})
        post("/dates/new/", {"title": "bday", "kind": "Birthday", "date": "2000-02-29"})
        for kind, model in (("study", Study), ("shopping", ShopItem), ("tripitems", TripItem)):
            post(f"/check/{kind}/{model.objects.get().id}/")
            self.assertTrue(model.objects.get().done, kind)
        self.assertEqual(Meal.objects.count(), 1)
        urls = ["/", "/day/", "/learning/", "/career/", "/travel/", f"/trip/{trip.id}/", "/food/", "/household/",
                "/important/", "/shopping/", "/tripitems/", "/courses/", "/dates/", "/notifications/"]
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.client.force_login(b)
        self.assertEqual(self.client.get(f"/trip/{trip.id}/").status_code, 404)
        post("/tripitems/new/", {"trip": trip.id, "title": "bad", "kind": "Packing"})
        self.assertEqual(TripItem.objects.count(), 1)

class StageSixTests(TestCase):
    def test_review(self):
        from .models import BucketItem, Challenge, Goal, Milestone, today
        a = User.objects.create_user("a", password="x")
        self.assertContains(self.client.get("/"), "Create account")
        self.client.force_login(a)
        g = Goal.objects.create(user=a, title="<b>g & co", progress=100)
        post = self.client.post
        post("/milestones/new/", {"goal": g.id, "title": "m"})
        post("/bucket/new/", {"title": "x"})
        post("/challenges/new/", {"title": "c", "start_date": today().isoformat()})
        post(f"/challenge/{Challenge.objects.get().id}/check/")
        post(f"/check/milestones/{Milestone.objects.get().id}/")
        post(f"/check/bucket/{BucketItem.objects.get().id}/")
        self.assertTrue(BucketItem.objects.get().done)
        for url in ["/year/", "/analytics/", f"/goal/{g.id}/", "/challenge/", "/bucket/", "/achievements/", "/goals/", "/notes/?q=a", "/analytics/?y=bad"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        pdf = b"".join(self.client.get("/analytics/report.pdf").streaming_content)
        self.assertTrue(pdf.startswith(b"%PDF"))
        self.client.force_login(User.objects.create_user("b", password="x"))
        self.assertEqual(self.client.get(f"/goal/{g.id}/").status_code, 404)
