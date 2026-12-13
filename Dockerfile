# syntax=docker/dockerfile:1

# ---- Stage 1: build the React app (Node is only needed at build time) ----
FROM node:24-slim AS web
WORKDIR /web
# Copy only the dependency manifests first: this layer (npm ci) is cached and
# reused until package*.json changes, so code edits rebuild in seconds.
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

# ---- Stage 2: Python runtime serving the API + built UI ----
FROM python:3.13-slim AS app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_ROOT_USER_ACTION=ignore
WORKDIR /app

COPY requirements.txt requirements.lock ./
RUN pip install -r requirements.txt -c requirements.lock

COPY campus_nav/ campus_nav/
COPY data/ data/
COPY examples/ examples/
COPY route.py schedule.py ./
# Only the static build output comes from stage 1; node_modules stays behind.
COPY --from=web /web/dist web/dist

# Don't run as root inside the container.
RUN useradd --create-home --uid 10001 appuser
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health', timeout=2)"
CMD ["uvicorn", "campus_nav.api:app", "--host", "0.0.0.0", "--port", "8000"]
