# Ride Share

A Django + DRF backend for a ride-hailing service. Riders request trips, drivers
report their GPS location, and the nearest available driver is matched
automatically using PostGIS geospatial queries.

## Features

- **Accounts** — JWT-based registration/login (`djangorestframework-simplejwt`),
  with `rider` / `driver` / `admin` roles on a custom user model.
- **Driver location tracking** — drivers push lat/lng updates; stored as a
  PostGIS `PointField` with a timestamp.
- **Trip lifecycle** — request → matched → driver arriving → in progress →
  completed/cancelled, enforced by an explicit state machine
  (`trips/services.py`).
- **Geospatial matching** — on request, the closest available driver within a
  3km radius is matched and marked unavailable, using `Distance`/`D` from
  `django.contrib.gis`.
- **Celery** configured for background/async work (broker via Redis).

## Tech stack

- Python 3.13, Django 5.x, Django REST Framework
- PostgreSQL + PostGIS (via `django.contrib.gis`)
- Redis + Celery
- `uv` for dependency management
- `psycopg` (binary) as the Postgres driver

## Getting it running

### 1. Prerequisites

- [uv](https://docs.astral.sh/uv/) installed
- Docker (for Postgres/PostGIS + Redis)

### 2. Clone and install dependencies

```bash
git clone <repo-url>
cd ride-share
uv sync
```

This creates `.venv` and installs everything pinned in `uv.lock`.

### 3. Start Postgres (PostGIS) and Redis

```bash
docker compose up -d
```

This brings up:
- `postgis/postgis:16-3.4` on host port `5433`
- `redis:7` on host port `6379`

### 4. Configure environment variables

```bash
cp .env.example .env
```

Fill in `.env`:

```
DB_NAME=rideshare
DB_USER=rideshare
DB_PASSWORD=<pick one>
DB_HOST=localhost
DB_PORT=5433            # matches the docker-compose port mapping
DJANGO_SECRET_KEY=<generate one>
CELERY_BROKER_URL=redis://localhost:6379/0
```

`DB_NAME`/`DB_USER`/`DB_PASSWORD` must match what you pass to
`docker compose up` (they seed `POSTGRES_DB`/`POSTGRES_USER`/`POSTGRES_PASSWORD`).

Generate a secret key quickly with:

```bash
uv run python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

### 5. Run migrations

```bash
uv run manage.py migrate
```

### 6. Create an admin user (optional)

```bash
uv run manage.py createsuperuser
```

### 7. Run the server

```bash
uv run manage.py runserver
```

API is now at `http://localhost:8000/`. Django admin at `/admin/`.

### 8. (Optional) Run Celery worker

```bash
uv run celery -A config worker -l info
```

## Running tests

```bash
uv run manage.py test
```

## API overview

All endpoints are under `/api/`. Authenticated endpoints expect
`Authorization: Bearer <access_token>`.

### Accounts (`/api/accounts/`)

| Method | Path          | Description                          |
|--------|---------------|---------------------------------------|
| POST   | `register/`   | Create a user (`role`: rider/driver)  |
| POST   | `login/`      | Obtain JWT access/refresh tokens      |
| POST   | `refresh/`    | Refresh an access token               |
| GET    | `me/`         | Current authenticated user            |

### Drivers (`/api/drivers/`)

| Method | Path         | Description                                  |
|--------|--------------|-----------------------------------------------|
| POST   | `location/`  | Driver reports current lat/lng (driver role only) |

### Trips (`/api/trips/`)

| Method | Path                      | Description                                             |
|--------|---------------------------|-----------------------------------------------------------|
| GET    | `trips/`                  | List trips for the current rider/driver                   |
| POST   | `trips/`                  | Request a trip (rider role only); auto-matches a driver   |
| POST   | `trips/<id>/transition/`  | Move a trip to a new status (validated against allowed transitions) |

## Project layout

```
accounts/   Custom User model, JWT auth views
drivers/    Driver model, location updates, nearby-driver geo query
trips/      Trip model, request/match/transition flow, state machine
config/     Django settings, URL routing, Celery app
```
