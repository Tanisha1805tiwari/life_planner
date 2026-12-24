from datetime import date, timedelta
from django.contrib.auth.decorators import login_required
from django.db.models import Avg
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from .models import *

def mine(request, model):
    return model.objects.filter(user=request.user)

@login_required
def learning(request):
    courses = mine(request, Course)
    subjects = courses.exclude(subject="").values("subject").annotate(avg=Avg("progress")).order_by("subject")
    return render(request, "learning.html", {"courses": courses, "subjects": subjects,
        "study": mine(request, Study).filter(done=False).order_by("date", "time")})

@login_required
def career(request):
    apps = mine(request, Application)
    columns = [(s, apps.filter(status=s)) for s, _ in Application._meta.get_field("status").choices]
    return render(request, "career.html", {"columns": columns, "checks": mine(request, CareerCheck).order_by("area", "done"),
        "interviews": apps.filter(interview_date__gte=today()).order_by("interview_date")})

@login_required
def travel(request):
    return render(request, "travel.html", {"trips": mine(request, Trip).order_by("start_date")})

@login_required
def trip(request, pk):
    x = get_object_or_404(Trip, pk=pk, user=request.user)
    items = mine(request, TripItem).filter(trip=x)
    return render(request, "trip.html", {"x": x, "sections": [
        ("Packing checklist", "Packing", items.filter(kind="Packing")),
        ("Itinerary", "Itinerary", items.filter(kind="Itinerary").order_by("date", "id"))]})

@login_required
def food(request):
    try:
        d = date.fromisoformat(request.GET.get("d", ""))
        if not 2000 <= d.year <= 2100:
            d = today()
    except ValueError:
        d = today()
    start = d - timedelta(d.weekday())
    meals = list(mine(request, Meal).filter(date__gte=start, date__lte=start + timedelta(6)))
    rows = [(slot, [(start + timedelta(i), [m for m in meals if m.slot == slot and m.date == start + timedelta(i)]) for i in range(7)])
            for slot, _ in Meal._meta.get_field("slot").choices]
    return render(request, "food.html", {"rows": rows, "days": [start + timedelta(i) for i in range(7)],
        "prev": start - timedelta(7), "next": start + timedelta(7)})

@login_required
def household(request):
    tasks = mine(request, Task).filter(category__iexact="Household").order_by("done", "due_date")
    return render(request, "household.html", {"tasks": tasks})

@login_required
def important(request):
    items = sorted(mine(request, SpecialDate), key=lambda x: x.next_date())
    return render(request, "important.html", {"items": items})

@login_required
@require_POST
def check(request, kind, pk):
    model = {"study": Study, "checklist": CareerCheck, "shopping": ShopItem, "tripitems": TripItem,
             "milestones": Milestone, "bucket": BucketItem}.get(kind)
    if not model:
        raise Http404
    x = get_object_or_404(model, pk=pk, user=request.user)
    x.done = not x.done
    x.save()
    url = request.POST.get("next", "")
    return redirect(url if url_has_allowed_host_and_scheme(url, {request.get_host()}) else f"/{kind}/")
