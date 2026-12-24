from datetime import timedelta
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from .models import *

@login_required
def overview(request):
    u, t = request.user, today()
    if request.method == "POST":
        plan, _ = DayPlan.objects.get_or_create(user=u, date=t)
        if "water" in request.POST:
            step = -1 if request.POST["water"] == "-1" else 1
            plan.water_glasses = max(0, min(50, plan.water_glasses + step))
        elif "gratitude" in request.POST:
            plan.gratitude = request.POST["gratitude"]
        plan.save()
        return redirect("wellness")
    days = [t - timedelta(i) for i in range(13, -1, -1)]
    since = {"user": u, "date__gte": days[0], "date__lte": t}
    moods = {x.date: x.mood for x in Mood.objects.filter(**since)}
    sleeps = {x.date: x.hours() for x in Sleep.objects.filter(**since)}
    water = {x.date: x.water_glasses for x in DayPlan.objects.filter(**since)}
    minutes = {}
    for x in Workout.objects.filter(**since):
        minutes[x.date] = minutes.get(x.date, 0) + x.minutes
    done = set(SelfCareLog.objects.filter(activity__user=u, date=t).values_list("activity_id", flat=True))
    care = list(SelfCare.objects.filter(user=u))
    for c in care:
        c.done = c.id in done
    books = Book.objects.filter(user=u)
    week = [d for d in days[-7:] if d in sleeps]
    stats = [("Avg sleep, 7 days", f"{round(sum(sleeps[d] for d in week) / len(week), 1)} h" if week else "No data"),
             ("Workout minutes, 7 days", sum(minutes.get(d, 0) for d in days[-7:])),
             ("Water today", f"{water.get(t, 0)} glasses"),
             ("Books finished this year", books.filter(finished_on__year=t.year).count())]
    data = {"days": [d.strftime("%d %b") for d in days], "mood": [moods.get(d) for d in days],
            "sleep": [sleeps.get(d) for d in days], "workout": [minutes.get(d, 0) for d in days],
            "water": [water.get(d, 0) for d in days]}
    return render(request, "wellness.html", {"stats": stats, "care": care, "data": data,
        "books": books.filter(finished_on=None), "plan": DayPlan.objects.filter(user=u, date=t).first(),
        "thanks": DayPlan.objects.filter(user=u).exclude(gratitude="").order_by("-date")[:10]})

@login_required
@require_POST
def check_care(request, pk):
    activity = get_object_or_404(SelfCare, pk=pk, user=request.user)
    log, created = SelfCareLog.objects.get_or_create(activity=activity, date=today())
    if not created:
        log.delete()
    return redirect("wellness")
