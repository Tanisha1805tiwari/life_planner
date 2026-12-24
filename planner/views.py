import calendar
from datetime import date, timedelta
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.db.models import Avg, Q, Sum
from django.forms import DateInput, modelform_factory
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from .models import *

KINDS = {"tasks": Task, "goals": Goal, "habits": Habit, "events": Event, "notes": Note, "finance": Transaction,
         "projects": Project, "routines": Routine, "blocks": TimeBlock, "reminders": Reminder,
         "categories": Category, "budgets": Budget, "savings": SavingsGoal,
         "mood": Mood, "sleep": Sleep, "journal": Journal, "fitness": Workout, "selfcare": SelfCare, "reading": Book,
         "courses": Course, "study": Study, "applications": Application, "checklist": CareerCheck, "trips": Trip,
         "tripitems": TripItem, "recipes": Recipe, "meals": Meal, "shopping": ShopItem, "dates": SpecialDate,
         "milestones": Milestone, "bucket": BucketItem, "achievements": Achievement, "challenges": Challenge}

def model_for(kind):
    if kind not in KINDS:
        raise Http404
    return KINDS[kind]

def back(request, default="dashboard"):
    url = request.POST.get("next", "")
    return redirect(url if url_has_allowed_host_and_scheme(url, {request.get_host()}) else default)

def register(request):
    form = UserCreationForm(request.POST or None)
    if form.is_valid():
        login(request, form.save())
        return redirect("dashboard")
    return render(request, "form.html", {"form": form, "title": "Create your account"})

def dashboard(request):
    if not request.user.is_authenticated:
        return render(request, "welcome.html")
    u, t = request.user, today()
    mine = lambda m: m.objects.filter(user=u)
    tasks, goals = mine(Task), mine(Goal).filter(target_date__year=t.year)
    habits = [h for h in mine(Habit) if h.scheduled(t)]
    done_ids = set(HabitLog.objects.filter(habit__user=u, date=t).values_list("habit_id", flat=True))
    for h in habits:
        h.done, h.days = h.id in done_ids, h.streak()
    week = [t - timedelta(days=t.weekday()) + timedelta(days=i) for i in range(7)]
    last7 = [t - timedelta(days=i) for i in range(6, -1, -1)]
    money = lambda k: mine(Transaction).filter(kind=k, date__year=t.year, date__month=t.month).aggregate(s=Sum("amount"))["s"] or 0
    progress = round(goals.aggregate(a=Avg("progress"))["a"] or 0)
    events = mine(Event).filter(date__gte=t).order_by("date", "time")
    stats = [("Yearly goals", goals.count()), ("Completed goals", goals.filter(progress=100).count()),
             ("Pending tasks", tasks.filter(done=False).count()), ("Habits today", f"{sum(h.id in done_ids for h in habits)}/{len(habits)}"),
             ("Upcoming events", events.count()), ("Days left this year", (date(t.year, 12, 31) - t).days),
             ("Goal progress", f"{progress}%")]
    return render(request, "dashboard.html", {
        "reminders": tasks.filter(done=False, remind_on__lte=t), "t": t, "stats": stats, "habits": habits, "goals": goals.order_by("target_date"),
        "due": tasks.filter(done=False, due_date__lte=t).order_by("priority", "due_date"),
        "deadlines": tasks.filter(done=False, due_date__gt=t).order_by("due_date")[:5],
        "events": events[:5], "notes": mine(Note).order_by("-pinned", "-id")[:4],
        "wins": tasks.filter(done=True).order_by("-completed_on", "-id")[:5],
        "week": [(d, tasks.filter(due_date=d).count() + mine(Event).filter(date=d).count()) for d in week],
        "labels": [d.strftime("%a") for d in last7],
        "checks": [HabitLog.objects.filter(habit__user=u, date=d).count() for d in last7],
        "income": money("income"), "expense": money("expense"), "balance": money("income") - money("expense")})

@login_required
def month(request):
    t = today()
    try:
        y, m = int(request.GET.get("y", t.year)), int(request.GET.get("m", t.month))
        date(y, m, 1)
    except ValueError:
        y, m = t.year, t.month
    tasks = Task.objects.filter(user=request.user, due_date__year=y, due_date__month=m)
    events = Event.objects.filter(user=request.user, date__year=y, date__month=m)
    weeks = [[(d, [x for x in events if x.date.day == d] + [x for x in tasks if x.due_date.day == d]) for d in w]
             for w in calendar.monthcalendar(y, m)]
    form, saved = plan_form(request, MonthPlan, date(y, m, 1))
    if saved:
        return redirect(request.get_full_path())
    return render(request, "calendar.html", {"form": form, "completed": tasks.filter(done=True).count(),
        "pending": tasks.filter(done=False).count(),"weeks": weeks, "y": y, "m": m, "name": calendar.month_name[m],
        "months": list(enumerate(calendar.month_abbr))[1:], "prev": y - 1, "next": y + 1})

@login_required
def item_list(request, kind):
    model = model_for(kind)
    q = request.GET.get("q", "")
    items = model.objects.filter(user=request.user).order_by("-id")
    if q:
        fields = {f.name for f in model._meta.fields}
        match = Q()
        for name in ("title", "body", "note", "author", "tags", "category"):
            if name == "category" and model is not Note:
                continue
            if name in fields:
                match |= Q(**{name + "__icontains": q})
        items = items.filter(match) if match else items.none()
    if model is Note:
        items = items.order_by("-pinned", "-id")
    return render(request, "list.html", {"items": items, "kind": kind, "q": q})

@login_required
def edit(request, kind, pk=None):
    model = model_for(kind)
    item = get_object_or_404(model, pk=pk, user=request.user) if pk else model(user=request.user)
    widgets = {f.name: DateInput(attrs={"type": "date"}, format="%Y-%m-%d")
               for f in model._meta.fields if f.get_internal_type() == "DateField" and f.editable}
    Form = modelform_factory(model, exclude=["user"] + (["done"] if model is Task else []), widgets=widgets)
    form = Form(request.POST or None, instance=item, initial=None if pk else request.GET.dict())
    if "project" in form.fields:
        form.fields["project"].queryset = Project.objects.filter(user=request.user)
    if "category" in form.fields and model in (Transaction, Budget):
        form.fields["category"].queryset = Category.objects.filter(user=request.user)
    for name, field in form.fields.items():
        related = getattr(getattr(field, "queryset", None), "model", None)
        if related and issubclass(related, Owned):
            field.queryset = related.objects.filter(user=request.user)
    if form.is_valid():
        form.save()
        return back(request, f"/{kind}/")
    return render(request, "form.html", {"form": form, "title": ("Edit " if pk else "Add to ") + kind})

@login_required
@require_POST
def delete(request, kind, pk):
    get_object_or_404(model_for(kind), pk=pk, user=request.user).delete()
    return redirect("list", kind)

@login_required
@require_POST
def toggle_task(request, pk):
    get_object_or_404(Task, pk=pk, user=request.user).toggle()
    return back(request)

@login_required
@require_POST
def check_habit(request, pk):
    habit = get_object_or_404(Habit, pk=pk, user=request.user)
    log, created = HabitLog.objects.get_or_create(habit=habit, date=today())
    if not created:
        log.delete()
    return back(request)

def picked(request):
    try:
        d = date.fromisoformat(request.GET.get("d", ""))
        return d if 2000 <= d.year <= 2100 else today()
    except ValueError:
        return today()

def plan_form(request, model, d):
    plan = model.objects.filter(user=request.user, date=d).first() or model(user=request.user, date=d)
    form = modelform_factory(model, exclude=["user", "date"])(request.POST or None, instance=plan)
    saved = form.is_valid()
    if saved:
        form.save()
    return form, saved

@login_required
def day(request):
    d, u = picked(request), request.user
    form, saved = plan_form(request, DayPlan, d)
    if saved:
        return redirect(request.get_full_path())
    done = set(RoutineLog.objects.filter(routine__user=u, date=d).values_list("routine_id", flat=True))
    routines = list(Routine.objects.filter(user=u))
    for r in routines:
        r.done = r.id in done
    return render(request, "day.html", {"d": d, "prev": d - timedelta(1), "next": d + timedelta(1), "form": form,
        "blocks": TimeBlock.objects.filter(user=u, date=d).order_by("start"),
        "tasks": Task.objects.filter(user=u, due_date=d).order_by("done", "priority"),
        "events": Event.objects.filter(user=u, date=d).order_by("time"), "routines": routines,
        "study": Study.objects.filter(user=u, date=d), "meals": Meal.objects.filter(user=u, date=d),
        "interviews": Application.objects.filter(user=u, interview_date=d)})

@login_required
def week(request):
    d, u = picked(request), request.user
    start = d - timedelta(d.weekday())
    form, saved = plan_form(request, WeekPlan, start)
    if saved:
        return redirect(request.get_full_path())
    days = [start + timedelta(i) for i in range(7)]
    columns = [(x, [*Event.objects.filter(user=u, date=x), *TimeBlock.objects.filter(user=u, date=x).order_by("start"),
                    *Task.objects.filter(user=u, due_date=x)]) for x in days]
    habits = []
    for h in Habit.objects.filter(user=u):
        done = set(h.habitlog_set.filter(date__in=days).values_list("date", flat=True))
        habits.append((h, [x in done for x in days]))
    return render(request, "week.html", {"start": start, "prev": start - timedelta(7), "next": start + timedelta(7),
        "columns": columns, "habits": habits, "form": form})

@login_required
def project(request, pk):
    p = get_object_or_404(Project, pk=pk, user=request.user)
    return render(request, "project.html", {"p": p, "tasks": p.task_set.order_by("done", "due_date")})

@login_required
@require_POST
def add_subtask(request, pk):
    task = get_object_or_404(Task, pk=pk, user=request.user)
    title = request.POST.get("title", "").strip()[:200]
    if title:
        task.subtask_set.create(title=title)
    return back(request)

@login_required
@require_POST
def toggle_subtask(request, pk):
    s = get_object_or_404(Subtask, pk=pk, task__user=request.user)
    s.done = not s.done
    s.save()
    return back(request)

@login_required
@require_POST
def check_routine(request, pk):
    routine = get_object_or_404(Routine, pk=pk, user=request.user)
    log, created = RoutineLog.objects.get_or_create(routine=routine, date=picked(request))
    if not created:
        log.delete()
    return back(request)

@login_required
def board(request):
    tasks = Task.objects.filter(user=request.user).order_by("priority", "due_date")
    if request.GET.get("view") == "priority":
        columns = [(label, tasks.filter(done=False, priority=n)) for n, label in PRIORITY]
    else:
        columns = [("To do", tasks.filter(done=False, started=False)), ("In progress", tasks.filter(done=False, started=True)),
                   ("Done", tasks.filter(done=True))]
    return render(request, "board.html", {"columns": columns})

@login_required
@require_POST
def move_task(request, pk):
    task = get_object_or_404(Task, pk=pk, user=request.user)
    target = request.POST.get("to")
    if target in ("todo", "doing", "done"):
        if task.done != (target == "done"):
            task.toggle()
        task.started = target == "doing"
        task.save()
    return back(request)

@login_required
def habit(request, pk):
    h = get_object_or_404(Habit, pk=pk, user=request.user)
    t, days = today(), h.logged()
    start = t - timedelta(days=t.weekday() + 7 * 25)
    cells = [(x, x in days) for x in (start + timedelta(i) for i in range((t - start).days + 1))]
    return render(request, "habit.html", {"h": h, "s": h.stats(), "cells": cells})
