# Установка, запуск, обновление и автозапуск приложения в Windows 10/11 (PowerShell 5.1).
# Запускается двойным щелчком по .cmd рядом или так: powershell -ExecutionPolicy Bypass -File app.ps1 <действие>
# Файл хранится в UTF-8 с BOM: без него PowerShell 5.1 портит русские буквы.
param(
    [Parameter(Mandatory)]
    [ValidateSet('install', 'start', 'stop', 'update', 'autostart', 'autostart-remove', 'dev')]
    [string]$Action,
    # Чьими правами работает автозапуск; передаётся при перезапуске от имени администратора
    [string]$User = [Security.Principal.WindowsIdentity]::GetCurrent().Name
)

$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$Backend = Join-Path $Root 'backend'
$Frontend = Join-Path $Root 'frontend'
$Python = Join-Path $Backend '.venv\Scripts\python.exe'
$StopFlag = Join-Path $Root 'data\stopped'
$TaskName = 'KJ-Tools'
$env:PYTHONUTF8 = '1'
$env:UV_PYTHON = '3.12'  # рабочая версия Python; uv скачает её сам

function Write-Step([string]$Text) { Write-Host "==> $Text" -ForegroundColor Cyan }

# Программа в папке; ненулевой код возврата — ошибка с понятным названием шага
function Invoke-Tool([string]$Folder, [string]$Title, [scriptblock]$Command) {
    Write-Step $Title
    Push-Location $Folder
    try {
        & $Command
        if ($LASTEXITCODE -ne 0) { throw "Не выполнено: $Title (код $LASTEXITCODE). Причина — в сообщениях выше." }
    } finally { Pop-Location }
}

# PATH заново из реестра: только что установленные программы видны без нового окна
function Update-Path {
    $env:Path = @(
        $env:Path
        [Environment]::GetEnvironmentVariable('Path', 'Machine')
        [Environment]::GetEnvironmentVariable('Path', 'User')
        (Join-Path $env:USERPROFILE '.local\bin')
    ) -join ';'
}

# Нет программы — ставит через winget (он сам спросит согласие с условиями) или подсказывает, где взять
function Install-Program([string]$Command, [string]$Id, [string]$Url) {
    if (Get-Command $Command -ErrorAction SilentlyContinue) { return }
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        Write-Step "Установка $Id"
        & winget install --id $Id --exact --source winget
        Update-Path
    }
    if (-not (Get-Command $Command -ErrorAction SilentlyContinue)) {
        throw "Не найдена программа $Command. Установите её: $Url — и запустите этот файл ещё раз."
    }
}

function Assert-Installed {
    if (-not (Test-Path $Python)) { throw 'Приложение не установлено: сначала запустите install.cmd.' }
}

function Get-Port {
    Push-Location $Backend
    try { $port = & $Python -c 'from app.core.config import get_settings; print(get_settings().port)' }
    finally { Pop-Location }
    if ($LASTEXITCODE -ne 0) { throw 'Не читаются настройки приложения: проверьте файл .env.' }
    [int]$port
}

function Test-App([int]$Port) {
    try { (Invoke-WebRequest "http://127.0.0.1:$Port/api/meta" -UseBasicParsing -TimeoutSec 3).StatusCode -eq 200 }
    catch { $false }
}

function Wait-App([int]$Port, [int]$Seconds) {
    $deadline = (Get-Date).AddSeconds($Seconds)
    while ((Get-Date) -lt $deadline) {
        if (Test-App $Port) { return $true }
        Start-Sleep -Seconds 2
    }
    $false
}

# Задача автозапуска этой папки: у копии для разработки своей задачи нет, чужую она не трогает
function Get-AppTask {
    $serve = "`"$(Join-Path $PSScriptRoot 'serve.cmd')`""
    Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue |
        Where-Object { "$($_.Actions.Arguments)".IndexOf($serve, [StringComparison]::OrdinalIgnoreCase) -ge 0 }
}

function Test-TaskRunning { "$((Get-AppTask).State)" -eq 'Running' }

# Запущенный из этой папки сервер. Процессов два: python.exe из .venv и настоящий Python, который он запускает.
# Сервер, запущенный задачей, виден только администратору: остальным Windows не показывает путь и команду
function Get-AppProcess {
    $all = Get-CimInstance Win32_Process -Filter "Name = 'python.exe'"
    $own = @($all | Where-Object { $_.ExecutablePath -eq $Python -and $_.CommandLine -match 'app\.serve' })
    $own + @($all | Where-Object { $own.ProcessId -contains $_.ParentProcessId })
}

# Останавливает сервер; запущенный задачей — с запросом прав администратора. Не вышло — ошибка, сервер работает дальше
function Stop-App {
    New-Item -ItemType Directory -Force (Split-Path $StopFlag) | Out-Null
    New-Item -ItemType File -Force $StopFlag | Out-Null
    try {
        Get-AppProcess | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
        if ((Test-TaskRunning) -and -not (Test-Admin)) { Invoke-Elevated 'stop' }
        # Задача заканчивается чуть позже своего процесса
        $deadline = (Get-Date).AddSeconds(15)
        while ((Get-AppProcess) -or (Test-TaskRunning)) {
            if ((Get-Date) -gt $deadline) { throw 'процесс не завершился' }
            Start-Sleep -Milliseconds 500
        }
    } catch {
        # Без пометки «остановлено»: иначе после сбоя или перезагрузки приложение не поднялось бы
        Remove-Item $StopFlag -Force -ErrorAction SilentlyContinue
        throw ("Приложение не остановлено и работает в прежней версии ($($_.Exception.Message)). " +
            'Запустите этот файл ещё раз и подтвердите запрос прав администратора.')
    }
}

function Install-App {
    Install-Program 'uv' 'astral-sh.uv' 'https://docs.astral.sh/uv/getting-started/installation/'
    Install-Program 'node' 'OpenJS.NodeJS.22' 'https://nodejs.org/en/download (версия 22, Windows Installer)'
    $node = [version]((& node --version).TrimStart('v'))
    if ($node -lt [version]'22.13') { throw "Node.js $node устарел: нужна версия 22.13 или новее, https://nodejs.org" }
    # Без изменения uv.lock и package-lock.json: версии пакетов — как у разработчика
    Invoke-Tool $Backend 'Пакеты бэкенда' { uv sync --frozen }
    # npm.cmd, а не npm: npm.ps1 запрещён политикой выполнения по умолчанию
    Invoke-Tool $Frontend 'Пакеты фронтенда' { npm.cmd ci }
    Invoke-Tool $Frontend 'Сборка фронтенда' { npm.cmd run build }
}

function Start-App {
    Assert-Installed
    $port = Get-Port
    Remove-Item $StopFlag -Force -ErrorAction SilentlyContinue
    if (Test-App $port) {
        Write-Host "Уже запущено: http://localhost:$port"
        return
    }
    if (-not (Get-AppTask)) {
        # Без автозапуска приложение работает, пока открыто это окно
        Invoke-Tool $Backend 'Запуск (остановить — Ctrl+C или закрыть окно)' { & $Python -m app.serve }
        return
    }
    # Без прав администратора задачу может быть нельзя запустить: тогда она сама стартует в течение минуты
    Start-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    Write-Step 'Жду запуска (до полутора минут)'
    if (-not (Wait-App $port 90)) { throw "Не запустилось. Причина — в конце файла $Root\data\logs\app.log" }
    Write-Host "Работает: http://localhost:$port, с других ПК — http://${env:COMPUTERNAME}:$port"
}

function Test-Admin {
    ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
        [Security.Principal.WindowsBuiltInRole]::Administrator)
}

# Выполняет действие (по умолчанию — это же) с запросом прав администратора и ждёт его окончания
function Invoke-Elevated([string]$Name = $Action) {
    Write-Step 'Нужны права администратора: подтвердите запрос Windows'
    $line = "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" $Name -User `"$User`""
    $process = Start-Process powershell.exe -Verb RunAs -ArgumentList $line -Wait -PassThru
    if ($process.ExitCode -ne 0) { throw 'Не выполнено: ошибка показана в окне администратора.' }
}

function Install-Autostart {
    Assert-Installed
    if (-not (Test-Admin)) { Invoke-Elevated; return }
    $port = Get-Port

    Write-Step "Задача «$TaskName»: запуск вместе с Windows, без входа в систему, права — $User"
    $serve = Join-Path $PSScriptRoot 'serve.cmd'
    $run = New-ScheduledTaskAction -Execute $env:ComSpec -Argument "/d /c `"`"$serve`"`""
    # Второй триггер раз в минуту поднимает приложение после сбоя; пока оно работает, он ничего не делает
    $triggers = @(
        New-ScheduledTaskTrigger -AtStartup
        New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 1)
    )
    $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) `
        -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
    # S4U: работает без входа пользователя, пароль нигде не хранится
    $principal = New-ScheduledTaskPrincipal -UserId $User -LogonType S4U -RunLevel Limited
    Register-ScheduledTask -TaskName $TaskName -Action $run -Trigger $triggers -Settings $settings `
        -Principal $principal -Force | Out-Null

    Write-Step "Брандмауэр: входящий TCP-порт $port (сети «Домен» и «Частная»)"
    Get-NetFirewallRule -DisplayName $TaskName -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    New-NetFirewallRule -DisplayName $TaskName -Direction Inbound -Action Allow -Protocol TCP -LocalPort $port `
        -Profile Domain, Private | Out-Null
    if (Get-NetConnectionProfile | Where-Object NetworkCategory -eq 'Public') {
        Write-Warning ('Сеть помечена как «Общедоступная»: с других ПК приложение не откроется. Если это офисная ' +
            'сеть, выберите «Частная» в «Параметры > Сеть и Интернет > Свойства».')
    }
    Start-App
}

function Remove-Autostart {
    if (-not (Get-AppTask) -and (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue)) {
        throw 'Автозапуск настроен для другой папки: запустите autostart-remove.cmd в ней.'
    }
    if (-not (Test-Admin)) { Invoke-Elevated; return }
    Stop-App
    if (Get-AppTask) { Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false }
    Get-NetFirewallRule -DisplayName $TaskName -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    Remove-Item $StopFlag -Force -ErrorAction SilentlyContinue
    Write-Host 'Автозапуск и правило брандмауэра удалены. Программа и данные остались на месте.'
}

function Update-App {
    Assert-Installed
    Install-Program 'git' 'Git.Git' 'https://git-scm.com/download/win'
    # Сначала код: если его не получить, работающее приложение не трогаем
    Invoke-Tool $Root 'Новая версия из GitHub' { git pull --ff-only }
    $version = & git -C $Root log -1 --format='%h (%cd)' --date=format:'%d.%m.%Y %H:%M'
    # Остановить обязательно: Windows не даёт заменить файлы работающей программы
    $port = Get-Port
    $wasRunning = Test-App $port
    Stop-App
    $stopped = Get-Date
    Install-App
    Write-Step "Установлена версия $version"
    if (Get-AppTask) {
        Start-App
        Assert-Restarted $port $stopped
        Write-Host "Работает новая версия: $version" -ForegroundColor Green
    } elseif ($wasRunning) { Start-App } else { Remove-Item $StopFlag -Force }
}

# Ошибка, если порт занимает процесс, запущенный раньше $Since: файлы новые, а у пользователей прежняя версия
function Assert-Restarted([int]$Port, [datetime]$Since) {
    $id = (Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue |
        Select-Object -First 1).OwningProcess
    # Время запуска, в отличие от пути, видно и без прав администратора
    $server = if ($id) { Get-CimInstance Win32_Process -Filter "ProcessId = $id" }
    if (-not $server -or $server.CreationDate -lt $Since) {
        throw 'Файлы обновлены, но пользователи видят прежнюю версию: приложение не перезапустилось. Перезагрузите ПК.'
    }
}

# Два окна: бэкенд и фронтенд с автоперезагрузкой. Порт 8001: 8000 может быть занят рабочим приложением
function Start-Dev {
    Assert-Installed
    $env:API_PROXY = 'http://127.0.0.1:8001'
    Start-Process cmd.exe -WorkingDirectory $Backend -ArgumentList '/k uv run fastapi dev app/main.py --port 8001'
    Start-Process cmd.exe -WorkingDirectory $Frontend -ArgumentList '/k npm run dev'
    Write-Host 'Открылись два окна. Адрес для браузера — в окне фронтенда, обычно http://localhost:5173'
}

try {
    Update-Path
    switch ($Action) {
        'install' {
            if (Test-Path $Python) { Stop-App }
            Install-App
            Remove-Item $StopFlag -Force -ErrorAction SilentlyContinue
            Write-Host 'Готово. Запуск — start.cmd, автозапуск вместе с Windows — autostart.cmd.' -ForegroundColor Green
        }
        'start' { Start-App }
        'stop' { Stop-App; Write-Host 'Остановлено. Запустить снова — start.cmd.' }
        'update' { Update-App }
        'autostart' { Install-Autostart }
        'autostart-remove' { Remove-Autostart }
        'dev' { Start-Dev }
    }
} catch {
    Write-Host "ОШИБКА: $($_.Exception.Message)" -ForegroundColor Red
    # Окно администратора закрывается само: даём прочитать ошибку
    if ($PSBoundParameters.ContainsKey('User') -and -not $env:CI) { Read-Host 'Нажмите Enter' | Out-Null }
    exit 1
}
