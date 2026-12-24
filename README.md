# Life Planner

A personal yearly life planner built with Django, with a black and pink interface. Each user sees only their own data.

## Features

- **Accounts:** registration, login, password change and reset, profile photo, currency
- **Dashboard:** today's tasks and habits, goal progress, upcoming items, quick add
- **Planning:** yearly, monthly, weekly and daily planners, routines, reminders, notifications
- **Tasks and projects:** subtasks, recurring tasks, Kanban board, priority view
- **Goals:** milestones, vision board, bucket list, achievements, 365-day challenge
- **Habits:** chosen weekdays, streaks, heatmap, completion rate
- **Finance:** income, expenses, categories, budgets, savings goals, charts, CSV report
- **Wellness:** mood, sleep, fitness, water, journal, gratitude, self-care, reading
- **Life:** learning, career, travel, meals, shopping, household, important dates, notes
- **Review:** analytics and a Year in Review PDF

## Tech stack

Python, Django 5.2, SQLite (PostgreSQL in production), Bootstrap 5, Chart.js, ReportLab, Pillow, WhiteNoise, Gunicorn.

## Run locally (macOS)

You need Python 3.10 or newer, and an internet connection for Bootstrap and Chart.js.

```bash
cd LifePlanner
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Open http://127.0.0.1:8000 and create an account. Press `Control + C` to stop.

Password reset links are printed in the terminal; no email is sent.

## Admin panel (optional)

```bash
python manage.py createsuperuser
```

Then open http://127.0.0.1:8000/admin. The planner's models are not registered there, so it manages users only.

## Tests

```bash
python manage.py test
```

## Project structure

```
config/             settings, URLs, WSGI
planner/            the application
  models.py         database models
  views.py          dashboard, planners, tasks, habits, shared create/edit/delete
  stage2.py         profile, notifications, vision board
  money.py          finance
  wellness.py       health and wellness
  life.py           learning, career, travel, meals, household
  review.py         yearly view, analytics, PDF, goals, challenge
  tests.py          automated tests
  migrations/       database changes
templates/          HTML pages
static/style.css    styling
media/              uploaded images
db.sqlite3          your local data
```

## Back up your data

With the server stopped, copy `db.sqlite3` and the `media/` folder somewhere safe.

## Deploy to Render

1. Push the project to a private GitHub repository. Check `git status` first: your database, uploads and backup folders should not be listed.
2. In Render, choose **New → Blueprint** and select the repository. `render.yaml` creates the web service and database.

Environment variables are set by `render.yaml` and Render: `DATABASE_URL`, `SECRET_KEY`, `RENDER`, `RENDER_EXTERNAL_HOSTNAME`.

Free plan limits:
- The free database expires after 30 days.
- Uploaded images are lost when the service restarts or redeploys.

## Known limitations

- Simple built-in calendar instead of FullCalendar
- No drag and drop or icon set
- Task list searches by title only
- Notifications appear inside the app only
- Changing currency changes the symbol, not the amounts
- One Django app rather than several

## Troubleshooting

| Problem | Fix |
|---|---|
| `can't open file 'manage.py'` | `cd` into the `LifePlanner` folder |
| `No module named 'django'` | Run `source .venv/bin/activate`, then `pip install -r requirements.txt` |
| `no such table` or `no such column` | Run `python manage.py migrate` |
| Port already in use | Run `python manage.py runserver 8001` |
