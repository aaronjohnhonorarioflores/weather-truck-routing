# Single-image build: compile the React app, then serve it from Django +
# gunicorn behind one URL (no separate frontend host, no CORS).

# ---- Stage 1: build the React frontend ----
FROM node:20-alpine AS frontend
WORKDIR /fe
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm install
COPY frontend/ ./
# Empty base => the app calls the API same-origin (relative /api/...).
ENV VITE_API_BASE=""
RUN npm run build

# ---- Stage 2: Django backend serving the built app ----
FROM python:3.12-slim AS app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/ .
# Built SPA from stage 1; WhiteNoise serves it at the site root.
COPY --from=frontend /fe/dist ./frontend_dist

ENV DJANGO_SETTINGS_MODULE=config.settings \
    DJANGO_DEBUG=false \
    FRONTEND_DIST=/app/frontend_dist
RUN mkdir -p /app/staticfiles

# Render (and most hosts) inject $PORT; default to 8000 for local `docker run`.
CMD gunicorn config.wsgi --bind 0.0.0.0:${PORT:-8000} --workers 2 --timeout 120
