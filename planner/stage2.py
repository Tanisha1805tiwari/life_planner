from django import forms
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from .models import *

QUOTES = ["Small steps, repeated, make a big year.", "Begin with the next ten minutes.",
          "Progress counts, even when it is quiet.", "Rest is part of the plan.",
          "Choose one thing and finish it.", "You can restart on any day.", "Make today easy to be proud of."]

def sync(user):
    t, now = today(), timezone.localtime().time()
    found = []
    for x in Task.objects.filter(user=user, done=False, remind_on__lte=t):
        found.append((f"task-{x.id}-{x.remind_on}", f"Task reminder: {x.title}"))
    for x in Task.objects.filter(user=user, done=False, due_date__lte=t):
        found.append((f"due-{x.id}-{x.due_date}", f"Task due: {x.title}"))
    for x in Event.objects.filter(user=user, date=t):
        found.append((f"event-{x.id}-{t}", f"Event today: {x.title}"))
    for x in Reminder.objects.filter(user=user, date__lte=t):
        if x.date < t or not x.time or x.time <= now:
            found.append((f"reminder-{x.id}-{x.date}", f"Reminder: {x.title}"))
    for h in Habit.objects.filter(user=user, remind_at__lte=now):
        if h.scheduled(t) and t not in h.logged():
            found.append((f"habit-{h.id}-{t}", f"Habit reminder: {h.title}"))
    for x in Study.objects.filter(user=user, done=False, date=t):
        found.append((f"study-{x.id}-{t}", f"{x.kind} today: {x.title}"))
    for x in Application.objects.filter(user=user, interview_date=t):
        found.append((f"interview-{x.id}-{t}", f"Interview today: {x.company}"))
    for x in SpecialDate.objects.filter(user=user):
        if x.next_date() == t:
            found.append((f"date-{x.id}-{t}", f"{x.kind} today: {x.title}"))
    for key, title in found:
        Notification.objects.get_or_create(user=user, key=key, defaults={"title": title})

def header(request):
    if not request.user.is_authenticated:
        return {}
    sync(request.user)
    me, _ = Profile.objects.get_or_create(user=request.user)
    return {"me": me, "quote": QUOTES[today().toordinal() % len(QUOTES)],
            "unread": Notification.objects.filter(user=request.user, read=False).count()}

class AccountForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "email"]

class ProfileForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ["photo", "bio", "currency"]
        widgets = {"photo": forms.FileInput}

class VisionForm(forms.ModelForm):
    class Meta:
        model = VisionItem
        exclude = ["user"]
        widgets = {"image": forms.FileInput}

@login_required
def profile(request):
    me, _ = Profile.objects.get_or_create(user=request.user)
    post, files = request.POST or None, request.FILES or None
    a = AccountForm(post, instance=request.user)
    p = ProfileForm(post, files, instance=me)
    if post and all([a.is_valid(), p.is_valid()]):
        a.save()
        p.save()
        return redirect("profile")
    return render(request, "profile.html", {"a": a, "p": p})

@login_required
def notifications(request):
    mine = Notification.objects.filter(user=request.user)
    if request.method == "POST":
        mine.update(read=True)
        return redirect("notifications")
    return render(request, "notifications.html", {"items": mine.order_by("read", "-created")[:100]})

@login_required
def vision(request):
    q = request.GET.get("category", "")
    items = VisionItem.objects.filter(user=request.user).order_by("position", "id")
    return render(request, "vision.html", {"items": items.filter(category=q) if q else items, "q": q,
        "categories": [c for c, _ in VisionItem._meta.get_field("category").choices]})

@login_required
def vision_edit(request, pk=None):
    item = get_object_or_404(VisionItem, pk=pk, user=request.user) if pk else VisionItem(
        user=request.user, position=VisionItem.objects.filter(user=request.user).count())
    form = VisionForm(request.POST or None, request.FILES or None, instance=item)
    if form.is_valid():
        form.save()
        return redirect("vision")
    return render(request, "form.html", {"form": form, "title": "Vision board item"})

@login_required
@require_POST
def vision_action(request, pk):
    items = list(VisionItem.objects.filter(user=request.user).order_by("position", "id"))
    item = get_object_or_404(VisionItem, pk=pk, user=request.user)
    i, do = items.index(item), request.POST.get("do")
    if do == "delete":
        item.image.delete(save=False)
        item.delete()
    elif do in ("earlier", "later"):
        j = max(0, min(len(items) - 1, i + (-1 if do == "earlier" else 1)))
        items[i], items[j] = items[j], items[i]
        for n, x in enumerate(items):
            VisionItem.objects.filter(pk=x.pk).update(position=n)
    return redirect("vision")

@login_required
def image(request, what, pk):
    model, field = {"profile": (Profile, "photo"), "vision": (VisionItem, "image")}.get(what, (None, None))
    if not model:
        raise Http404
    f = getattr(get_object_or_404(model, pk=pk, user=request.user), field)
    if not f:
        raise Http404
    try:
        return FileResponse(f.open("rb"))
    except FileNotFoundError:
        raise Http404
