# Produção (Fase 18)

> **Estado honesto:** estes arquivos foram escritos e conferidos por testes de estrutura (`backend/tests/test_fase18_producao.py`)
> e por `docker compose config`. **Nunca foram executados num Docker de verdade** nem passaram pelo Caddy (sem daemon do Docker
> e sem Caddy no ambiente de desenvolvimento). Trate o primeiro `up` como um teste e confira a lista da seção 6.
> Nada aqui contrata hospedagem, domínio ou serviço pago: isso é decisão e gasto do proprietário.

## 1. O que existe
| Arquivo | Função |
|---|---|
| `docker-compose.prod.yml` | `db` (PostgreSQL 16, sem porta publicada), `backend` (só `expose`), `proxy` (Caddy, 80/443) |
| `deploy/Caddyfile` | HTTPS automático, limite de corpo de 1 MB, cabeçalhos de segurança, `reverse_proxy backend:8000` |
| `deploy/backup.sh` | `pg_dump` do banco, confere o arquivo com `pg_restore --list`, apaga backups com mais de N dias |
| `app/main.py` | cabeçalhos `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`; HSTS só com `APP_ENV=production` |

## 2. Antes de subir
1. Crie o `.env` a partir de `.env.example` (nunca no Git). Obrigatórios no compose de produção: `POSTGRES_PASSWORD`, `OWNER_EMAIL`,
   `OWNER_PASSWORD` (≥ 12 caracteres, nova — não reaproveite senha que já apareceu em chat), `DOMAIN`.
2. `DOMAIN=localhost` testa na própria máquina sem custo (o Caddy usa certificado local; o navegador avisa que não é confiável).
   Para um domínio real, o DNS precisa apontar para o servidor e as portas 80/443 estar abertas — isso envolve custo e é com você.
3. Revogue e gere de novo qualquer segredo que já tenha vazado (token do Telegram via @BotFather `/revoke`, chaves do n8n).

## 3. Subir e conferir
```
docker compose -f docker-compose.prod.yml --env-file .env up -d --build
docker compose -f docker-compose.prod.yml ps          # db, backend e proxy devem ficar "healthy"/"running"
curl -k https://localhost/health                      # {"status":"ok",...}
```
`/docs`, `/redoc` e `/openapi.json` ficam desligados (404) com `APP_ENV=production`.

## 4. Backup e restauração
- Backup: `deploy/backup.sh [pasta] [dias]` (padrão `backups` e 14 dias). Agende (cron, ou Agendador de Tarefas via Git Bash/WSL).
  O arquivo tem hashes de senha, auditoria e vendas: `umask 077`, e **copie para fora da máquina** — backup só na mesma máquina não protege de perda do disco.
- Restauração: ver `docs/BANCO.md` (`python -m app.database.backup restore ARQUIVO --yes`, ou `pg_restore` direto). **Teste uma restauração antes de depender dela.**

## 5. Monitoramento (sem custo)
- Contêineres têm `healthcheck` e `restart: unless-stopped`; `docker compose ps` mostra a saúde.
- Logs JSON estruturados sem segredos: `docker compose -f docker-compose.prod.yml logs -f backend`.
- Alerta externo (UptimeRobot etc.) é opcional e fica a seu critério; não foi configurado.

## 6. NÃO verificado
- Subida real dos três contêineres, o healthcheck do backend dentro da imagem e a ordem `depends_on`.
- Caddy: sintaxe do Caddyfile (`caddy validate` não rodou), emissão do certificado, `request_body max_size`.
- `deploy/backup.sh` com um PostgreSQL em contêiner (só `bash -n` de sintaxe); restauração a partir do dump gerado por ele.
- Cabeçalhos pelo proxy (o app os emite; o Caddy repete — conferido só no código).
- Sem CSP: não foi possível testar o painel num navegador real com política restritiva; uma CSP errada deixaria o painel em branco.
- Carga, firewall do servidor, atualizações do sistema, rotação de logs, renovação de certificado.
- O contêiner roda como root (herdado do Dockerfile atual); usuário sem privilégio fica como melhoria.
