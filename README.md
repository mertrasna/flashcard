# Vokabelbuch

A flashcard app for learning German vocabulary, built for a German class.
Live at **[app.mertrasna.com](https://app.mertrasna.com)**.

- **Levels A1 to C2, 8 chapters each**, following the class textbook. Chapter
  words are shared by everyone and managed by admins (add, edit, or CSV import).
- **Personal decks**: anyone can make their own private decks, with the same
  word fields and CSV import.
- **Spaced repetition** like Anki, using [FSRS](https://github.com/open-spaced-repetition/py-fsrs):
  answer Again / Hard / Good / Easy and each word comes back just before you'd forget it.
  Everyone has their own schedule, even for shared chapter words.
- German grammar on the cards: articles coloured by gender (**der** / **die** / **das**),
  plurals, Präteritum and Partizip II, example sentences.
- Email + password or Google sign-in. Works on phones.

## Tech

| Part | What |
|---|---|
| Backend | Python, FastAPI, SQLAlchemy, Alembic migrations |
| Frontend | React + Vite, served by the backend from one container |
| Database | PostgreSQL |
| Hosting | Azure Container Apps + Azure Database for PostgreSQL, created with Terraform |
| CI/CD | Jenkins: tests run inside a Docker build, then every push to `main` deploys |

```
backend/    FastAPI app and tests
frontend/   React app
infra/      Terraform for Azure
jenkins/    the Jenkins server's own Docker setup
docs/       how-to guides
```

## Run it locally

You need Docker.

```bash
cp .env.example .env     # set a local database password
docker compose up --build
```

Then open http://localhost:8000. Run the tests with `docker build --target test .`.

## Docs

- [Run locally](docs/LOCAL.md)
- [Deploy to Azure](docs/AZURE.md) and [set up Jenkins](docs/JENKINS.md)
- [Login and admins](docs/AUTH.md)
- [Levels, chapters, personal decks and CSV import](docs/CONTENT.md)
- [How spaced repetition works](docs/STUDY.md)
- [Database migrations](docs/MIGRATIONS.md)
