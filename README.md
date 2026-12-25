# Инструменты КЖ

Веб-приложение для инженеров-энергетиков: обработка кабельных журналов (КЖ), словарей шкафов и
спецификаций в Excel. Бэкенд — FastAPI (Python), фронтенд — React + Vite. В рабочем режиме один процесс
бэкенда отдаёт и API (`/api/...`), и собранный фронтенд.

## Запуск на Windows 10/11

Приложение работает прямо в Windows, Docker не нужен. Коллеги открывают его в браузере по локальной сети,
на их компьютеры ничего ставить не надо.

### Шаг 1. Поставьте программы

Нужен интернет. Если программа уже стоит, пропустите её.

1. **Git** — [git-scm.com/download/win](https://git-scm.com/download/win). Во всех окнах установщика оставьте значения по
   умолчанию.
2. **Node.js 22** — [nodejs.org/en/download](https://nodejs.org/en/download): выберите версию 22 и Windows Installer (.msi).
3. **uv** — нажмите `Win+R`, введите `cmd`, Enter и вставьте команду:

   ```bat
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```

Python отдельно не нужен: uv скачает его сам. Закройте «Командную строку» и откройте новую, чтобы она увидела
программы. Проверка — каждая команда должна показать номер версии (Node — не ниже 22.13):

```bat
git --version
node --version
uv --version
```

### Шаг 2. Скачайте проект

```bat
git clone https://github.com/Kazteskz/Demo.git C:\KJ\app
```

Папка — на локальном диске, не в OneDrive и не на сетевом диске. Если репозиторий закрытый, Git откроет окно входа в
GitHub.

### Шаг 3. Установите и запустите

Откройте в проводнике `C:\KJ\app\scripts\windows`.

1. Дважды щёлкните `install.cmd`. Первый раз — несколько минут. В конце должно быть «Готово».
2. Дважды щёлкните `start.cmd`. Если Windows спросит про доступ к сети, разрешите его для частных сетей.
3. Откройте в браузере `http://localhost:8000`.

Приложение работает, пока открыто окно `start.cmd`. Чтобы остановить его, закройте окно.

### Шаг 4. Включите автозапуск и доступ для коллег

Дважды щёлкните `autostart.cmd` и подтвердите запрос прав администратора. Приложение будет запускаться вместе с Windows, без
входа в систему и без окна, и подниматься само после сбоя. Порт 8000 откроется в брандмауэре.

Адрес для коллег — `http://<IP этого ПК>:8000`. IP показывает команда `ipconfig`, строка «IPv4-адрес». Попросите
администратора сети закрепить его и отключите на ПК спящий режим.

Входа по паролю нет: приложение откроет любой, кто есть в этой сети.

### Файлы в `scripts\windows`

| Файл | Что делает |
|---|---|
| `install.cmd` | ставит пакеты и собирает фронтенд; можно запускать повторно |
| `start.cmd` | запускает; без автозапуска — пока открыто окно |
| `stop.cmd` | останавливает до следующего `start.cmd`, в том числе после перезагрузки |
| `update.cmd` | получает новую версию из GitHub, собирает и перезапускает |
| `autostart.cmd` | автозапуск и правило брандмауэра (нужен администратор) |
| `autostart-remove.cmd` | убирает и то, и другое; программа и данные остаются |
| `dev.cmd` | режим разработки: два окна, бэкенд на порту 8001, фронтенд на 5173 |

Настройки (порт, название) — файл `.env` в корне, см. [«Настройки»](#3-настройки). После смены `APP_PORT` запустите
`autostart.cmd` ещё раз: он откроет новый порт.

### Что перенести отдельно

В git этого нет, копируйте сами (флешка, сетевая папка):

- `data\` — задания и результаты. Нужна, только если нужны старые задания.
- `docs\` — ТЗ и примеры. Нужна для разработки: без неё часть тестов пропускается.
- Шрифт `isocpeur.ttf` для «Оформления А3». Если на ПК стоит AutoCAD, он найдётся сам, иначе положите его в
  `data\fonts`. Без него PDF строится похожим шрифтом.

### Разработка на том же ПК

Держите две копии: `C:\KJ\app` — рабочая, `C:\KJ\dev` — для разработки. Иначе незаконченная правка попадёт к коллегам
при первом перезапуске.

```bat
git clone https://github.com/Kazteskz/Demo.git C:\KJ\dev
C:\KJ\dev\scripts\windows\install.cmd
C:\KJ\dev\scripts\windows\dev.cmd
```

Откройте `http://localhost:5173`: правки видны сразу. Данные у копий свои. Автозапуск включайте только в рабочей.

### Если не работает

- **На этом ПК открывается, с других нет.** Сеть помечена как «Общедоступная» — выберите «Частная» в «Параметры > Сеть и
  Интернет > Свойства». Ещё в брандмауэре может остаться запрещающее правило для `python.exe`: удалите его.
- **Не запускается.** Причина — в конце файла `data\logs\app.log`. «address already in use» или 10048: порт занят, задайте
  другой в `.env`: `APP_PORT=8080`.
- **`install.cmd` не скачивает пакеты.** Скорее всего, мешает прокси или антивирус в офисной сети: передайте администратору
  текст ошибки.
- **PowerShell пишет, что выполнение сценариев отключено, на команду `npm`.** Пишите `npm.cmd` (например, `npm.cmd test`) или
  работайте в «Командной строке». На `.cmd`-файлы из `scripts\windows` это ограничение не действует.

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

Для Windows есть готовые скрипты: [«Запуск на Windows 10/11»](#запуск-на-windows-1011). Ниже — то же вручную и для Linux.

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

**Windows** — двойным щелчком по `scripts\windows\autostart.cmd`, см. [«Запуск на Windows 10/11»](#запуск-на-windows-1011).

### Обновление

```bash
git pull
cd backend && uv sync --no-dev
cd ../frontend && npm ci && npm run build
# перезапустить службу: sudo systemctl restart kj-tools
# Windows: всё это делает scripts\windows\update.cmd
```

## Запуск в Docker (Synology NAS и другие серверы)

`Dockerfile` в корне собирает один образ: фронтенд собирается внутри, в образ попадают только бэкенд и
`frontend/dist`. Данные — в томе `/app/data`.

```bash
scripts/build_nas_image.sh              # образ linux/arm64 (DS423) → dist-nas/kj-tools.tar + папка проекта
scripts/build_nas_image.sh linux/amd64  # для NAS/серверов на Intel/AMD
```

Пошаговая установка на Synology через Container Manager: [deploy/nas/README.md](deploy/nas/README.md).
