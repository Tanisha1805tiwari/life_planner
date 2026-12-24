from datetime import timedelta
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

def today():
    return timezone.localdate()

class Owned(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    class Meta:
        abstract = True
    def __str__(self):
        return self.title

DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
PRIORITY = [(1, "High"), (2, "Medium"), (3, "Low")]

class Project(Owned):
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    deadline = models.DateField(default=today)

    def progress(self):
        total = self.task_set.count()
        return round(100 * self.task_set.filter(done=True).count() / total) if total else 0

class Task(Owned):
    project = models.ForeignKey(Project, null=True, blank=True, on_delete=models.SET_NULL)
    goal = models.ForeignKey("Goal", null=True, blank=True, on_delete=models.SET_NULL)
    title = models.CharField(max_length=200)
    due_date = models.DateField(default=today)
    priority = models.IntegerField(choices=PRIORITY, default=2)
    repeat = models.CharField(max_length=10, blank=True, choices=[("daily", "Daily"), ("weekly", "Weekly")])
    description = models.TextField(blank=True)
    category = models.CharField(max_length=50, blank=True)
    remind_on = models.DateField(null=True, blank=True)
    started = models.BooleanField(default=False, editable=False)
    done = models.BooleanField(default=False)
    completed_on = models.DateField(null=True, editable=False)
    spawned = models.BooleanField(default=False, editable=False)

    def toggle(self):
        self.done = not self.done
        self.started = False
        self.completed_on = today() if self.done else None
        if self.done and self.repeat and not self.spawned:
            step = timedelta(days=1 if self.repeat == "daily" else 7)
            new = Task.objects.create(user=self.user, project=self.project, goal=self.goal, title=self.title, priority=self.priority,
                                repeat=self.repeat, due_date=self.due_date + step,
                description=self.description, category=self.category,
                remind_on=self.remind_on + step if self.remind_on else None)
            for s in self.subtask_set.all():
                new.subtask_set.create(title=s.title)
            self.spawned = True
        self.save()

class Goal(Owned):
    title = models.CharField(max_length=200)
    category = models.CharField(max_length=30, default="Personal", choices=[(c, c) for c in
        "Academic Career Financial Health Fitness Personal Relationships Travel Lifestyle".split()])
    target_date = models.DateField(default=today)
    description = models.TextField(blank=True)
    priority = models.IntegerField(choices=PRIORITY, default=2)
    status = models.CharField(max_length=15, default="Not started",
                              choices=[(s, s) for s in ("Not started", "In progress", "Completed", "On hold")])
    progress = models.PositiveIntegerField(default=0, validators=[MaxValueValidator(100)])
    notes = models.TextField(blank=True)

class Habit(Owned):
    title = models.CharField(max_length=100)
    monday = models.BooleanField(default=True)
    tuesday = models.BooleanField(default=True)
    wednesday = models.BooleanField(default=True)
    thursday = models.BooleanField(default=True)
    friday = models.BooleanField(default=True)
    saturday = models.BooleanField(default=True)
    sunday = models.BooleanField(default=True)
    created = models.DateField(default=today, editable=False)
    remind_at = models.TimeField(null=True, blank=True, help_text="Optional, HH:MM 24-hour")

    def scheduled(self, d):
        return getattr(self, DAYS[d.weekday()])

    def clean(self):
        if not any(getattr(self, x) for x in DAYS):
            raise ValidationError("Choose at least one day.")

    def logged(self):
        return set(self.habitlog_set.values_list("date", flat=True))

    def streak(self):
        days, d, n = self.logged(), today(), 0
        while days and d >= min(days):
            if d in days:
                n += 1
            elif d != today() and self.scheduled(d):
                break
            d -= timedelta(days=1)
        return n

    def stats(self):
        days, t = self.logged(), today()
        d = first = min(days | {self.created})
        best = run = due = hit = 0
        while d <= t:
            planned = self.scheduled(d) and (d != t or d in days)
            due += planned
            hit += planned and d in days
            if d in days:
                run += 1
            elif planned:
                run = 0
            best = max(best, run)
            d += timedelta(days=1)
        return {"current": self.streak(), "longest": best, "rate": round(100 * hit / due) if due else 0, "total": len(days)}

class HabitLog(models.Model):
    habit = models.ForeignKey(Habit, on_delete=models.CASCADE)
    date = models.DateField(default=today)
    class Meta:
        unique_together = ("habit", "date")

class Event(Owned):
    title = models.CharField(max_length=200)
    date = models.DateField(default=today)
    time = models.TimeField(null=True, blank=True, help_text="HH:MM")

class Note(Owned):
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True)
    category = models.CharField(max_length=20, default="Ideas",
                                choices=[(c, c) for c in ("Ideas", "College", "Work", "Personal", "Random thoughts")])
    tags = models.CharField(max_length=200, blank=True, help_text="Comma separated")
    pinned = models.BooleanField(default=False)

class Category(Owned):
    title = models.CharField("name", max_length=50)

class Transaction(Owned):
    category = models.ForeignKey(Category, null=True, blank=True, on_delete=models.SET_NULL, help_text="For expenses")
    title = models.CharField(max_length=200)
    kind = models.CharField(max_length=7, choices=[("income", "Income"), ("expense", "Expense")], default="expense")
    amount = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    date = models.DateField(default=today)

class Subtask(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE)
    title = models.CharField(max_length=200)
    done = models.BooleanField(default=False)

class TimeBlock(Owned):
    title = models.CharField(max_length=200)
    date = models.DateField(default=today)
    start = models.TimeField(help_text="HH:MM, 24-hour")
    end = models.TimeField(help_text="HH:MM, 24-hour")
    kind = models.CharField(max_length=20, default="Work", choices=[(k, k) for k in ("Work", "Study", "Appointment", "Personal")])

    def clean(self):
        if self.start and self.end and self.end <= self.start:
            raise ValidationError("End time must be after start time.")

class Routine(Owned):
    title = models.CharField(max_length=100)
    steps = models.TextField(blank=True, help_text="One step per line")

class RoutineLog(models.Model):
    routine = models.ForeignKey(Routine, on_delete=models.CASCADE)
    date = models.DateField()
    class Meta:
        unique_together = ("routine", "date")

class DayPlan(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    date = models.DateField()
    priority_1 = models.CharField(max_length=200, blank=True)
    priority_2 = models.CharField(max_length=200, blank=True)
    priority_3 = models.CharField(max_length=200, blank=True)
    water_glasses = models.PositiveSmallIntegerField(default=0)
    meals = models.TextField(blank=True)
    gratitude = models.TextField(blank=True)
    reflection = models.TextField(blank=True)
    class Meta:
        unique_together = ("user", "date")

class WeekPlan(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    date = models.DateField()
    goals = models.TextField(blank=True)
    priorities = models.TextField(blank=True)
    review = models.TextField(blank=True)
    class Meta:
        unique_together = ("user", "date")

class MonthPlan(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    date = models.DateField()
    goals = models.TextField(blank=True)
    achievements = models.TextField(blank=True)
    reflection = models.TextField(blank=True)
    class Meta:
        unique_together = ("user", "date")

def small_image(f):
    if f.size > 5 * 1024 * 1024:
        raise ValidationError("Image must be 5 MB or smaller.")

class Profile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    photo = models.ImageField(upload_to="profiles/", blank=True, validators=[small_image])
    bio = models.TextField(blank=True)
    currency = models.CharField(max_length=5, default="₹")

class Reminder(Owned):
    title = models.CharField(max_length=200)
    date = models.DateField(default=today)
    time = models.TimeField(null=True, blank=True, help_text="HH:MM, 24-hour")

class Notification(Owned):
    title = models.CharField(max_length=250)
    key = models.CharField(max_length=80)
    created = models.DateTimeField(auto_now_add=True)
    read = models.BooleanField(default=False)
    class Meta:
        unique_together = ("user", "key")

class VisionItem(Owned):
    title = models.CharField(max_length=150)
    category = models.CharField(max_length=30, default="Personal", choices=Goal._meta.get_field("category").choices)
    image = models.ImageField(upload_to="vision/", blank=True, validators=[small_image])
    quote = models.CharField(max_length=300, blank=True)
    description = models.TextField(blank=True)
    position = models.PositiveIntegerField(default=0, editable=False)

class Budget(Owned):
    title = models.CharField(max_length=100, default="Monthly budget")
    category = models.ForeignKey(Category, null=True, blank=True, on_delete=models.CASCADE,
                                 help_text="Leave empty for an overall budget")
    date = models.DateField("month", default=today, help_text="Any day in the month")
    amount = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(1)])

    def clean(self):
        if self.date:
            self.date = self.date.replace(day=1)
            if Budget.objects.filter(user_id=self.user_id, category=self.category, date=self.date).exclude(pk=self.pk).exists():
                raise ValidationError("A budget for this month and category already exists. Edit that one.")

class SavingsGoal(Owned):
    title = models.CharField(max_length=100)
    target = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(1)])
    saved = models.DecimalField(max_digits=12, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    target_date = models.DateField(default=today)

    def percent(self):
        return min(100, round(100 * self.saved / self.target))

class Dated(Owned):
    date = models.DateField(default=today)
    class Meta:
        abstract = True

    def one_per_day(self):
        if type(self).objects.filter(user_id=self.user_id, date=self.date).exclude(pk=self.pk).exists():
            raise ValidationError("There is already an entry for this date. Edit that one.")

class Mood(Dated):
    mood = models.IntegerField(choices=[(5, "Great"), (4, "Good"), (3, "Okay"), (2, "Low"), (1, "Very low")], default=3)
    note = models.TextField(blank=True)
    def clean(self):
        self.one_per_day()
    @property
    def title(self):
        return f"{self.date:%d %b %Y}: {self.get_mood_display()}"

class Sleep(Dated):
    bedtime = models.TimeField(help_text="HH:MM, 24-hour")
    wake_time = models.TimeField(help_text="HH:MM, 24-hour")
    quality = models.IntegerField(choices=[(5, "Excellent"), (4, "Good"), (3, "Fair"), (2, "Poor"), (1, "Very poor")], default=3)
    def clean(self):
        self.one_per_day()
    def hours(self):
        minutes = (self.wake_time.hour - self.bedtime.hour) * 60 + self.wake_time.minute - self.bedtime.minute
        return round((minutes % 1440) / 60, 1)
    @property
    def title(self):
        return f"{self.date:%d %b %Y}: {self.hours()} hours"

class Journal(Dated):
    title = models.CharField(max_length=200)
    body = models.TextField()

class Workout(Dated):
    title = models.CharField("activity", max_length=100)
    minutes = models.PositiveIntegerField(validators=[MaxValueValidator(1440)])
    notes = models.TextField(blank=True)

class SelfCare(Owned):
    title = models.CharField("activity", max_length=100)

class SelfCareLog(models.Model):
    activity = models.ForeignKey(SelfCare, on_delete=models.CASCADE)
    date = models.DateField()
    class Meta:
        unique_together = ("activity", "date")

class Book(Owned):
    title = models.CharField(max_length=200)
    author = models.CharField(max_length=100, blank=True)
    total_pages = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    pages_read = models.PositiveIntegerField(default=0)
    finished_on = models.DateField(null=True, editable=False)

    def clean(self):
        if self.total_pages and self.pages_read is not None and self.pages_read > self.total_pages:
            raise ValidationError("Pages read cannot exceed total pages.")

    def save(self, *args, **kwargs):
        done = self.pages_read >= self.total_pages
        self.finished_on = (self.finished_on or today()) if done else None
        super().save(*args, **kwargs)

    def percent(self):
        return round(100 * self.pages_read / self.total_pages)

def pick(*names):
    return [(n, n) for n in names]

class Course(Owned):
    title = models.CharField(max_length=200)
    kind = models.CharField(max_length=20, choices=pick("Course", "Certification", "Skill"), default="Course")
    subject = models.CharField(max_length=80, blank=True)
    progress = models.PositiveIntegerField(default=0, validators=[MaxValueValidator(100)])
    notes = models.TextField(blank=True)

class Study(Owned):
    title = models.CharField(max_length=200)
    kind = models.CharField(max_length=20, choices=pick("Study session", "Assignment", "Exam"), default="Study session")
    course = models.ForeignKey(Course, null=True, blank=True, on_delete=models.SET_NULL)
    date = models.DateField(default=today)
    time = models.TimeField(null=True, blank=True, help_text="HH:MM, 24-hour")
    done = models.BooleanField(default=False)

class Application(Owned):
    title = models.CharField("role", max_length=200)
    company = models.CharField(max_length=150)
    kind = models.CharField(max_length=12, choices=pick("Internship", "Job"), default="Internship")
    status = models.CharField(max_length=15, choices=pick("Wishlist", "Applied", "Interview", "Offer", "Rejected"), default="Applied")
    applied_on = models.DateField(null=True, blank=True)
    interview_date = models.DateField(null=True, blank=True)
    company_details = models.TextField(blank=True)
    preparation = models.TextField("interview preparation", blank=True)

class CareerCheck(Owned):
    title = models.CharField(max_length=200)
    area = models.CharField(max_length=10, choices=pick("Resume", "Portfolio"), default="Resume")
    done = models.BooleanField(default=False)

class Trip(Owned):
    title = models.CharField("trip name", max_length=200)
    destination = models.CharField(max_length=200)
    start_date = models.DateField(default=today)
    end_date = models.DateField(default=today)
    budget = models.DecimalField(max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    bookings = models.TextField("booking information", blank=True)

    def clean(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError("End date cannot be before start date.")

class TripItem(Owned):
    trip = models.ForeignKey(Trip, on_delete=models.CASCADE)
    title = models.CharField(max_length=200)
    kind = models.CharField(max_length=10, choices=pick("Packing", "Itinerary"), default="Packing")
    date = models.DateField(null=True, blank=True)
    done = models.BooleanField(default=False)

class Recipe(Owned):
    title = models.CharField(max_length=200)
    ingredients = models.TextField()
    method = models.TextField(blank=True)

class Meal(Owned):
    title = models.CharField(max_length=200)
    date = models.DateField(default=today)
    slot = models.CharField(max_length=10, choices=pick("Breakfast", "Lunch", "Snacks", "Dinner"), default="Breakfast")
    recipe = models.ForeignKey(Recipe, null=True, blank=True, on_delete=models.SET_NULL)

class ShopItem(Owned):
    title = models.CharField("item", max_length=200)
    list_name = models.CharField("list", max_length=10, choices=pick("Grocery", "Pantry", "Wishlist"), default="Grocery")
    quantity = models.CharField(max_length=50, blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)])
    done = models.BooleanField("bought or in stock", default=False)

class SpecialDate(Owned):
    title = models.CharField(max_length=200)
    kind = models.CharField(max_length=12, choices=pick("Birthday", "Anniversary", "Other"), default="Birthday")
    date = models.DateField()

    def next_date(self):
        t = today()
        for year in (t.year, t.year + 1):
            try:
                d = self.date.replace(year=year)
            except ValueError:
                d = self.date.replace(year=year, day=28)
            if d >= t:
                return d

class Milestone(Owned):
    goal = models.ForeignKey(Goal, on_delete=models.CASCADE)
    title = models.CharField(max_length=200)
    done = models.BooleanField(default=False)

class BucketItem(Owned):
    title = models.CharField(max_length=200)
    done = models.BooleanField(default=False)

class Achievement(Owned):
    title = models.CharField(max_length=200)
    date = models.DateField(default=today)
    notes = models.TextField(blank=True)

class Challenge(Owned):
    title = models.CharField(max_length=200)
    start_date = models.DateField(default=today)

    def day_number(self):
        return max(0, min(365, (today() - self.start_date).days + 1))

class ChallengeLog(models.Model):
    challenge = models.ForeignKey(Challenge, on_delete=models.CASCADE)
    date = models.DateField()
    class Meta:
        unique_together = ("challenge", "date")
