# Verificação no seu computador (Windows, PowerShell)

Tudo aqui roda na SUA máquina; nada gasta dinheiro. Cada etapa diz o que prova e o que não prova.
**Nunca cole senhas ou tokens no chat.** Se algo falhar, cole só a mensagem de erro.

## A. Painel num navegador real (Playwright) — sem Docker
Prova: login, as 9 telas sem erro de console nem resposta 4xx/5xx, sem rolagem horizontal em desktop (1280) e celular emulado (390), cookie HttpOnly, downloads de PDF e CSV, logout. **Não prova:** que o layout está bonito (olhe as capturas), o conteúdo dos PDFs/CSVs, celular físico.

1. Suba o app como de costume (veja o README) em `http://localhost:8000`.
2. Em outro PowerShell, na pasta do projeto:
```
pip install playwright
python -m playwright install chromium
$env:STEADY_URL = "http://localhost:8000"
$env:STEADY_EMAIL = "seu-email-de-proprietario"
python deploy/verificar_painel.py          # pede a senha sem mostrá-la
```
3. Resultado: pasta `verificacao-painel/` com `relatorio.md`, capturas `.png` e os arquivos baixados. Código de saída 0 = tudo passou.
O script não cria nem altera dados. Se o painel estiver vazio, as telas de relatório mostram "sem dados", o que também é testado.

## B. Produção local com Docker (HTTPS em localhost)
Prova: os três contêineres sobem, ficam saudáveis, o proxy serve o painel por HTTPS e o banco não fica exposto. **Não prova:** domínio real, certificado público, firewall, carga.

1. Instale o Docker Desktop (gratuito para uso pessoal) e deixe-o aberto.
2. Copie `.env.example` para `.env` (nunca vai para o Git) e preencha: `POSTGRES_PASSWORD` (senha nova e longa), `OWNER_EMAIL`, `OWNER_PASSWORD` (12+ caracteres, nova), `DOMAIN=localhost`.
3. Suba:
```
docker compose -f docker-compose.prod.yml --env-file .env up -d --build
docker compose -f docker-compose.prod.yml ps
```
   `db`, `backend` e `proxy` devem ficar em execução (`healthy` onde houver checagem). Se algum cair: `docker compose -f docker-compose.prod.yml logs backend` e envie só o erro.
4. Confira (o navegador avisará que o certificado de `localhost` não é confiável: é esperado):
```
curl.exe -k https://localhost/health
curl.exe -k -I https://localhost/health      # deve ter Strict-Transport-Security, X-Frame-Options, nosniff
curl.exe -k https://localhost/docs           # deve ser 404 em produção
```
   O banco não pode responder de fora: `Test-NetConnection localhost -Port 5432` deve falhar.
5. Rode a verificação A contra o proxy:
```
$env:STEADY_URL = "https://localhost"
python deploy/verificar_painel.py
```
   Aqui o script também confere o cookie `Secure`.
6. Backup e restauração (teste ANTES de confiar): `bash deploy/backup.sh` (Git Bash ou WSL), depois siga `docs/BANCO.md` para restaurar num banco de teste.
7. Para desligar: `docker compose -f docker-compose.prod.yml down` (os dados ficam nos volumes; `down -v` APAGA os dados).

## O que ainda fica fora
Ollama com tarefa completa, Telegram e n8n reais (exigem serviços e tokens seus), suíte de testes no Windows (`cd backend; python -m pytest -q`), revisão jurídica dos textos.
