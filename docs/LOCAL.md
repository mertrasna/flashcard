# Run it on your laptop

You need Docker Desktop running.

```bash
cd ~/Developer/flashcard
cp .env.example .env          # then edit .env and set your own local password
docker compose up --build
```

Open http://localhost:8000, sign up with any email and password (8+ characters), then
pick a level and a chapter, press **Study** and click a card to flip it. To add words
you need an admin account: see [AUTH.md](AUTH.md) for Google sign-in with
`ADMIN_EMAIL`, or make yourself admin directly in the local database:

```bash
docker compose exec db psql -U flashcard flashcard \
  -c "UPDATE users SET role = 'admin' WHERE email = 'you@example.com'"
```

Then log out and in again. [CONTENT.md](CONTENT.md) explains words and CSV import.
Google sign-in needs a few values in `.env` first; see [AUTH.md](AUTH.md).

What just happened:

- `db`: a Postgres 16 container. Its data lives in a Docker volume called `pgdata`,
  so it survives restarts.
- `app`: built from the `Dockerfile`. On startup it runs any new database migrations
  ([MIGRATIONS.md](MIGRATIONS.md)), then serves the API at `/api/...` and the React page at `/`.
- `depends_on ... service_healthy` makes the app wait until Postgres is ready.

Useful commands:

```bash
docker compose logs -f app       # watch the app's log
docker compose down              # stop (keeps data)
docker compose down -v           # stop AND delete the database data
curl localhost:8000/api/health   # {"status":"ok"} means app + database are fine
open http://localhost:8000/docs  # FastAPI's automatic, clickable API docs
```

## Run the tests

The tests use an in-memory SQLite database, so they need no Postgres:

```bash
docker build --target test .     # exactly what Jenkins runs
```

Or without Docker:

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
pytest
```

## Work on the frontend with live reload

Rebuilding the Docker image for every CSS change is slow. Instead:

```bash
docker compose up db -d                      # just the database
cd backend && source .venv/bin/activate
DATABASE_URL="postgresql+psycopg://flashcard:<your .env password>@localhost:5432/flashcard" \
  COOKIE_SECURE=false uvicorn app.main:app --reload   # backend on :8000

# in another terminal
cd frontend && npm install && npm run dev    # frontend on :5173, /api is forwarded to :8000
```

Open http://localhost:5173. Edits to `frontend/src` show up instantly.
Commit `frontend/package-lock.json` whenever it changes; the Docker build uses it.
