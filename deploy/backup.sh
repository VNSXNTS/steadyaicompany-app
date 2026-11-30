#!/usr/bin/env bash
# Backup do PostgreSQL da produção + limpeza de backups antigos. NÃO TESTADO em Docker (sem daemon no desenvolvimento).
# Uso: deploy/backup.sh [PASTA_DESTINO] [DIAS_PARA_MANTER]      (padrão: ./backups e 14 dias)
# Agende com cron (Linux) ou Agendador de Tarefas (Windows, via Git Bash/WSL). Guarde cópias FORA desta máquina.
set -euo pipefail
cd "$(dirname "$0")/.."
DEST="${1:-backups}"
KEEP_DAYS="${2:-14}"
case "$KEEP_DAYS" in ''|*[!0-9]*) echo "DIAS_PARA_MANTER deve ser um número" >&2; exit 2;; esac
mkdir -p "$DEST"
umask 077   # backups têm hashes de senha, auditoria e vendas
FILE="$DEST/steady-$(date -u +%Y%m%dT%H%M%SZ).dump"
docker compose -f docker-compose.prod.yml exec -T db pg_dump -U steady -Fc --no-owner steady > "$FILE"
# confere que o arquivo não está vazio e é legível pelo pg_restore antes de apagar qualquer coisa
[ -s "$FILE" ] || { echo "ERRO: backup vazio" >&2; rm -f "$FILE"; exit 1; }
docker compose -f docker-compose.prod.yml exec -T db pg_restore --list < "$FILE" > /dev/null \
  || { echo "ERRO: backup ilegível" >&2; rm -f "$FILE"; exit 1; }
echo "backup criado: $FILE"
find "$DEST" -maxdepth 1 -name 'steady-*.dump' -type f -mtime +"$KEEP_DAYS" -print -delete
