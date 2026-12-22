# Образ приложения для Docker (Synology Container Manager и любой Linux-сервер): фронтенд собирается
# на первом этапе, в итоговый образ попадают только Python-бэкенд и готовый frontend/dist.
# Сборка под NAS: scripts/build_nas_image.sh, инструкция — deploy/nas/README.md.

# --- Этап 1: сборка фронтенда (Node нужен только здесь) ---
FROM node:22-slim AS frontend
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# --- Этап 2: рабочий образ ---
FROM python:3.12-slim

# tzdata — чтобы «сегодняшняя дата» в формах совпадала с местным временем (часовой пояс — переменная TZ);
# fonts-liberation — замена Arial тех же размеров для просмотра схем DXF
RUN apt-get update \
    && apt-get install -y --no-install-recommends tzdata fonts-liberation \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH=/opt/venv/bin:$PATH

# Раскладка как в репозитории (/app/backend, /app/frontend/dist, /app/data): пути по умолчанию из config.py
WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend/app ./app
COPY --from=frontend /src/frontend/dist /app/frontend/dist

# Задания, база и шрифт ISOCPEUR (data/fonts) — снаружи, в томе: переживают обновление образа
VOLUME /app/data
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/meta', timeout=4)"

CMD ["python", "-m", "app.serve", "--host", "0.0.0.0", "--port", "8000"]
