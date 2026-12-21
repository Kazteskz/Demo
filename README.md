# Инструменты КЖ

Веб-приложение для инженеров-энергетиков: обработка кабельных журналов (КЖ), словарей шкафов и
спецификаций в Excel. Бэкенд — FastAPI (Python), фронтенд — React + Vite. В рабочем режиме один процесс
бэкенда отдаёт и API (`/api/...`), и собранный фронтенд.

## Что нужно установить

| Что | Версия | Зачем |
|---|---|---|
| Python | 3.12 или новее | бэкенд |
| [uv](https://docs.astral.sh/uv/) | любая свежая | зависимости и запуск бэкенда |
| Node.js | 22 (см. `frontend/.nvmrc`) | сборка фронтенда |
| Git | любая | получить код |

Установка uv:

```bash
# macOS / Linux
curl -LsSf https://astral.sh/uv/install.sh | sh
# Windows (PowerShell)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
# если установщик недоступен
python3 -m pip install --user uv
```

Если после установки `zsh: command not found: uv`, папки с uv нет в PATH. После `pip install --user` на macOS
uv лежит в `~/Library/Python/3.12/bin`:

```bash
echo 'export PATH="$HOME/Library/Python/3.12/bin:$PATH"' >> ~/.zshrc
source ~/.zshrc
```

Node 22 проще всего поставить через [nvm](https://github.com/nvm-sh/nvm) (`nvm install && nvm use` в папке
`frontend`) или установщиком с nodejs.org.

## Установка зависимостей

```bash
git clone https://github.com/Kazteskz/Demo.git
cd Demo

# бэкенд: создаёт backend/.venv и ставит пакеты по uv.lock
cd backend
uv sync              # для разработки (с pytest, ruff, pyright)
# uv sync --no-dev   # на сервере: только то, что нужно для работы

# фронтенд: ставит пакеты по package-lock.json
cd ../frontend
npm ci
```

## Локальный запуск (разработка)

Нужны два терминала.

```bash
# 1. бэкенд с автоперезагрузкой — http://localhost:8000, документация API на /docs
cd backend
uv run fastapi dev app/main.py

# 2. фронтенд с горячей перезагрузкой — http://localhost:5173
cd frontend
npm run dev
```

Открывать в браузере адрес Vite (`http://localhost:5173`): запросы к `/api` он сам перенаправляет на бэкенд.

Проверки перед коммитом:

```bash
cd backend  && uv run pytest && uv run pyright && uv run lint-imports && uv run ruff check .
cd frontend && npm run lint && npm test && npm run build
```

После изменения API бэкенда обновите типы фронтенда: `cd frontend && npm run gen:api`.

## Запуск на сервере (офисный ПК в локальной сети)

### 1. Сборка

```bash
cd Demo
git pull

cd backend && uv sync --no-dev
cd ../frontend && npm ci && npm run build   # результат — frontend/dist
```

Node.js нужен только для сборки. Можно собрать `frontend/dist` на другой машине и скопировать папку на сервер —
тогда на сервере достаточно Python и uv.

### 2. Запуск

```bash
cd backend
uv run python -m app.serve              # или с ключами: --port 8080, --host 192.168.1.20
```

После старта в терминале выводятся точные адреса для пользователей сети, например:

```
  Приложение «Инструменты» запущено. Откройте в браузере:
    http://192.168.1.20:8000
    http://localhost:8000
    http://OFFICE-PC:8000  (по имени ПК, если работает в вашей сети)
```

Первый адрес — IP сервера в локальной сети, его и рассылайте коллегам. Если IP сервера меняется (DHCP), попросите
администратора закрепить его. Если `frontend/dist` нет, бэкенд запустится, но будет отдавать только API.

Убедитесь, что в брандмауэре сервера открыт входящий TCP-порт 8000 (или тот, что указан в `--port`).

### 3. Настройки

Настройки читаются из переменных окружения с префиксом `APP_` или из файла `.env` в корне репозитория
(в git не попадает):

```dotenv
APP_APP_NAME=Инструменты КЖ        # название в интерфейсе
APP_DATA_DIR=/srv/kj-tools/data    # где хранить задания и базу; по умолчанию ./data
APP_PORT=8000                      # порт для python -m app.serve
APP_HOST=0.0.0.0                   # 0.0.0.0 — доступ со всей локальной сети
```

В `data/` лежат загруженные файлы и результаты заданий (`data/jobs/<id>/`). Эту папку стоит включить в
резервное копирование.

### 4. Автозапуск

Готовых скриптов службы в `scripts/` пока нет. Пока их нет — вручную:

**Linux (systemd)** — файл `/etc/systemd/system/kj-tools.service`:

```ini
[Unit]
Description=Инструменты КЖ
After=network.target

[Service]
User=kjtools
WorkingDirectory=/opt/Demo/backend
ExecStart=/home/kjtools/.local/bin/uv run --no-dev python -m app.serve
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now kj-tools
journalctl -u kj-tools -f      # логи, в том числе адреса после запуска
```

Пути (`/opt/Demo`, пользователь, путь к `uv` — см. `which uv`) замените на свои.

**Windows** — проще всего через [NSSM](https://nssm.cc/):

```powershell
nssm install KjTools "C:\Users\<пользователь>\.local\bin\uv.exe" "run --no-dev python -m app.serve"
nssm set KjTools AppDirectory "C:\Demo\backend"
nssm start KjTools
```

### Обновление

```bash
git pull
cd backend && uv sync --no-dev
cd ../frontend && npm ci && npm run build
# перезапустить службу: sudo systemctl restart kj-tools  /  nssm restart KjTools
```

## Запуск в Docker (Synology NAS и другие серверы)

`Dockerfile` в корне собирает один образ: фронтенд собирается внутри, в образ попадают только бэкенд и
`frontend/dist`. Данные — в томе `/app/data`.

```bash
scripts/build_nas_image.sh              # образ linux/arm64 (DS423) → dist-nas/kj-tools.tar + папка проекта
scripts/build_nas_image.sh linux/amd64  # для NAS/серверов на Intel/AMD
```

Пошаговая установка на Synology через Container Manager: [deploy/nas/README.md](deploy/nas/README.md).
