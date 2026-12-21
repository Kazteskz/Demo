#!/usr/bin/env bash
# Сборка Docker-образа для Synology NAS и упаковка всего нужного для установки в папку dist-nas/.
# Запуск из корня репозитория: scripts/build_nas_image.sh [платформа]
# Платформа по умолчанию linux/arm64 (DS423 и другие NAS на ARM); для NAS на Intel/AMD — linux/amd64.
set -euo pipefail

PLATFORM="${1:-linux/arm64}"
IMAGE="kj-tools:latest"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/dist-nas"

cd "$ROOT"
if ! docker info >/dev/null 2>&1; then
  echo "Docker не запущен: откройте Docker Desktop, дождитесь зелёного статуса и повторите." >&2
  exit 1
fi

echo "==> Сборка образа $IMAGE для $PLATFORM (первый раз — несколько минут)"
docker buildx build --platform "$PLATFORM" --load -t "$IMAGE" .

echo "==> Упаковка в $OUT"
rm -rf "$OUT"
mkdir -p "$OUT/kj-tools/data/fonts"
docker save "$IMAGE" -o "$OUT/kj-tools.tar"
cp deploy/nas/docker-compose.yml "$OUT/kj-tools/"
cp deploy/nas/README.md "$OUT/ИНСТРУКЦИЯ.md"

# Шрифт ISOCPEUR для PDF «Оформления А3»: из data/fonts или из шрифтов macOS, если он есть на этом компьютере
FONT=""
for f in data/fonts/isocpeur.ttf "$HOME/Library/Fonts/isocpeur.ttf" /Library/Fonts/isocpeur.ttf; do
  if [ -f "$f" ]; then FONT="$f"; break; fi
done
if [ -n "$FONT" ]; then
  cp "$FONT" "$OUT/kj-tools/data/fonts/isocpeur.ttf"
  echo "    шрифт ISOCPEUR добавлен ($FONT)"
else
  echo "    шрифта ISOCPEUR на этом компьютере нет — положите isocpeur.ttf в kj-tools/data/fonts вручную (см. инструкцию)"
fi

echo
echo "Готово. Для NAS:"
echo "  $OUT/kj-tools.tar   — образ (импорт в Container Manager)"
echo "  $OUT/kj-tools/      — папка проекта (скопировать в общую папку docker на NAS)"
echo "  $OUT/ИНСТРУКЦИЯ.md  — инструкция"
