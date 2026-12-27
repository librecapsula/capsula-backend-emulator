#!/bin/sh
# Генерит параметры из env и стартует openresty.
#   CAPSULA_BACKEND=emulator|vk         куда слать трафик колонки
#   CAPSULA_LOG_BODY_MAX=65536          сколько байт тела писать в журнал
#   CAPSULA_LOG_RETENTION_DAYS=30       сколько дней хранить журнал (0 = вечно)
set -e
MODE="${CAPSULA_BACKEND:-emulator}"
case "$MODE" in
  emulator|vk) ;;
  *) echo "mirror: bad CAPSULA_BACKEND='$MODE' (emulator|vk)" >&2; exit 1 ;;
esac
BODY_MAX="${CAPSULA_LOG_BODY_MAX:-65536}"
DAYS="${CAPSULA_LOG_RETENTION_DAYS:-30}"
LOG_DIR=/logs/mirror

cat > /etc/nginx/conf.d/00-backend.conf <<CONF
map \$host \$capsula_backend { default "$MODE"; }
map \$host \$capsula_log_body_max { default "$BODY_MAX"; }
CONF

mkdir -p "$LOG_DIR"
chmod 0777 "$LOG_DIR"   # пишут worker-процессы nginx (nobody)

# обслуживание журнала: файлы прошлых дней → gzip, старше DAYS → удалить
(
  while true; do
    TODAY="$(date -u +%Y-%m-%d)"
    for f in "$LOG_DIR"/*.jsonl; do
      [ -e "$f" ] || continue
      [ "$(basename "$f" .jsonl)" = "$TODAY" ] && continue
      gzip -9 "$f" 2>/dev/null || true
    done
    if [ "$DAYS" -gt 0 ] 2>/dev/null; then
      find "$LOG_DIR" -name '*.jsonl.gz' -mtime +"$DAYS" -delete 2>/dev/null || true
    fi
    sleep 3600
  done
) &

echo "mirror: backend=$MODE log=$LOG_DIR body_max=$BODY_MAX retention=${DAYS}d"
exec openresty -g 'daemon off;'
