import csv
from datetime import date
from django.contrib.auth.decorators import login_required
from django.db.models import Sum
from django.http import HttpResponse
from django.shortcuts import render
from .models import *

def picked_month(request):
    try:
        d = date.fromisoformat(request.GET.get("m", "") + "-01")
        if 2000 <= d.year <= 2100:
            return d
    except ValueError:
        pass
    return today().replace(day=1)

def in_month(user, d):
    return Transaction.objects.filter(user=user, date__year=d.year, date__month=d.month)

def total(qs):
    return qs.aggregate(s=Sum("amount"))["s"] or 0

@login_required
def overview(request):
    u, d = request.user, picked_month(request)
    rows = in_month(u, d)
    income, expense = total(rows.filter(kind="income")), total(rows.filter(kind="expense"))
    everything = Transaction.objects.filter(user=u)
    spent = {}
    for x in rows.filter(kind="expense").select_related("category"):
        name = x.category.title if x.category else "Uncategorised"
        spent[name] = spent.get(name, 0) + x.amount
    budgets = []
    for b in Budget.objects.filter(user=u, date=d).select_related("category"):
        qs = rows.filter(kind="expense")
        used = total(qs.filter(category=b.category) if b.category else qs)
        pct = round(100 * used / b.amount)
        budgets.append({"b": b, "name": b.category.title if b.category else "Overall", "used": used,
                        "left": b.amount - used, "pct": pct, "bar": min(pct, 100)})
    months = []
    for i in range(5, -1, -1):
        n = d.year * 12 + d.month - 1 - i
        months.append(date(n // 12, n % 12 + 1, 1))
    inc = [float(total(in_month(u, x).filter(kind="income"))) for x in months]
    out = [float(total(in_month(u, x).filter(kind="expense"))) for x in months]
    data = {"months": [x.strftime("%b %Y") for x in months], "income": inc, "expense": out,
            "savings": [round(a - b, 2) for a, b in zip(inc, out)], "cats": list(spent),
            "catv": [float(x) for x in spent.values()], "bud": [x["name"] for x in budgets], "budv": [x["pct"] for x in budgets]}
    return render(request, "money.html", {"d": d, "income": income, "expense": expense, "left": income - expense,
        "balance": total(everything.filter(kind="income")) - total(everything.filter(kind="expense")),
        "rows": rows.select_related("category").order_by("-date", "-id"), "budgets": budgets,
        "goals": SavingsGoal.objects.filter(user=u).order_by("target_date"), "data": data})

def safe(text):
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text

@login_required
def report(request):
    d = picked_month(request)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="report-{d:%Y-%m}.csv"'
    w = csv.writer(response)
    w.writerow(["Date", "Title", "Type", "Category", "Amount"])
    for x in in_month(request.user, d).select_related("category").order_by("date", "id"):
        w.writerow([x.date, safe(x.title), x.kind, safe(x.category.title) if x.category else "", x.amount])
    return response
