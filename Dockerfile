# syntax=docker/dockerfile:1
#
# One image for the whole app, built in stages ("multi-stage build"):
#   1. frontend  - Node builds the React app into static HTML/JS/CSS
#   2. base      - Python + backend dependencies + backend code
#   3. test      - base + pytest; the build FAILS if a test fails
#   4. runtime   - base + the built frontend; this is what gets deployed
#
# `docker build .` builds the last stage (runtime) and skips "test".
# Jenkins runs `docker build --target test .` first to run the tests.

FROM node:22-alpine AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install -r requirements.txt
COPY backend/app ./app

FROM base AS test
COPY backend/requirements-dev.txt backend/pytest.ini ./
RUN pip install -r requirements-dev.txt
COPY backend/tests ./tests
RUN pytest -q

FROM base AS runtime
COPY --from=frontend /frontend/dist ./static
# Make the code readable by the non-root user below, whatever the file
# permissions were on the machine that built the image.
RUN chmod -R a+rX /app
# Don't run as root inside the container.
RUN useradd --create-home --uid 10001 appuser
USER appuser
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
