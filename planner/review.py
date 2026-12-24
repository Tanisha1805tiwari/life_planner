import calendar
import io
from xml.sax.saxutils import escape
from django.contrib.auth.decorators import login_required
from django.http import FileResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from .models import *

def picked_year(request):
    try:
        y = int(request.GET.get("y", today().year))
        return y if 2000 <= y <= 2100 else today().year
    except ValueError:
        return today().year

def collect(user, y):
    mine = lambda m: m.objects.filter(user=user)
    tasks = mine(Task).filter(due_date__year=y)
    done = mine(Task).filter(done=True, completed_on__year=y)
    money = mine(Transaction).filter(date__year=y)
    savings = sum(x.amount if x.kind == "income" else -x.amount for x in money)
    goals = mine(Goal).filter(target_date__year=y)
    achieved = [g for g in goals if g.progress == 100 or g.status == "Completed"]
    courses = mine(Course)
    books = mine(Book).filter(finished_on__year=y)
    workouts = mine(Workout).filter(date__year=y)
    habits = [(h.title, h.stats()["rate"]) for h in mine(Habit)]
    total, completed = tasks.count(), tasks.filter(done=True).count()
    stats = [("Tasks completed", f"{completed} of {total} due this year"),
             ("Goals achieved", f"{len(achieved)} of {goals.count()}"),
             ("Savings this year", savings),
             ("Average learning progress (all courses)", f"{round(sum(c.progress for c in courses) / len(courses)) if courses else 0}%"),
             ("Books finished", books.count()),
             ("Pages in finished books", sum(b.total_pages for b in books)),
             ("Workout days", len({w.date for w in workouts})),
             ("Workout minutes", sum(w.minutes for w in workouts))]
    wins = [g.title for g in achieved] + [a.title for a in mine(Achievement).filter(date__year=y)] + [f"Read {b.title}" for b in books]
    monthly = [done.filter(completed_on__month=m).count() for m in range(1, 13)]
    return {"y": y, "stats": stats, "wins": wins, "habits": habits, "savings": savings,
            "data": {"months": list(calendar.month_abbr)[1:], "tasks": monthly,
                     "habits": [h[0] for h in habits], "rates": [h[1] for h in habits]}}

@login_required
def analytics(request):
    y = picked_year(request)
    return render(request, "analytics.html", {**collect(request.user, y), "prev": y - 1, "next": y + 1})

@login_required
def pdf(request):
    y = picked_year(request)
    info, style, buf = collect(request.user, y), getSampleStyleSheet(), io.BytesIO()
    para = lambda text, kind="Normal": Paragraph(escape(str(text)), style[kind])
    flow = [para(f"Year in Review {y}", "Title"), para(request.user.get_full_name() or request.user.username), Spacer(1, 12)]
    flow += [para(f"{label}: {value}") for label, value in info["stats"]]
    flow += [para("Habit consistency (all time)", "Heading2")] + [para(f"{t}: {r}%") for t, r in info["habits"]]
    flow += [para("Accomplishments", "Heading2")] + [para(w) for w in info["wins"] or ["None recorded yet."]]
    SimpleDocTemplate(buf, title=f"Year in Review {y}").build(flow)
    buf.seek(0)
    return FileResponse(buf, as_attachment=True, filename=f"year-in-review-{y}.pdf")

@login_required
def year(request):
    y, u = picked_year(request), request.user
    months = []
    for m in range(1, 13):
        tasks = Task.objects.filter(user=u, due_date__year=y, due_date__month=m)
        plan = MonthPlan.objects.filter(user=u, date__year=y, date__month=m).first()
        months.append({"n": m, "name": calendar.month_name[m], "plan": plan,
                       "done": tasks.filter(done=True).count(), "pending": tasks.filter(done=False).count(),
                       "urgent": tasks.filter(done=False, priority=1),
                       "events": Event.objects.filter(user=u, date__year=y, date__month=m).order_by("date"),
                       "goals": Goal.objects.filter(user=u, target_date__year=y, target_date__month=m)})
    return render(request, "year.html", {"y": y, "prev": y - 1, "next": y + 1, "months": months})

@login_required
def goal(request, pk):
    g = get_object_or_404(Goal, pk=pk, user=request.user)
    return render(request, "goal.html", {"g": g, "milestones": g.milestone_set.filter(user=request.user),
                                         "tasks": g.task_set.filter(user=request.user).order_by("done", "due_date")})

@login_required
def challenge(request):
    items = list(Challenge.objects.filter(user=request.user))
    for c in items:
        c.count = c.challengelog_set.count()
        c.today = c.challengelog_set.filter(date=today()).exists()
    return render(request, "challenge.html", {"items": items})

@login_required
@require_POST
def check_challenge(request, pk):
    c = get_object_or_404(Challenge, pk=pk, user=request.user)
    if 0 <= (today() - c.start_date).days < 365:
        log, created = ChallengeLog.objects.get_or_create(challenge=c, date=today())
        if not created:
            log.delete()
    return redirect("challenge")
