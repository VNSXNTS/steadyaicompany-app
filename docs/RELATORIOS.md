# Relatórios financeiros (Fase 16)

Tela **Financeiro → Relatório do período** (e a API por trás). Só lê o que você registrou; não grava, publica nem envia nada.

## Números
- Tudo em **centavos inteiros**. Receita líquida = bruta − taxas − reembolsos. Lucro = líquida − despesas. Faturamento não é lucro.
- **Margem** = lucro / líquida (só se líquida > 0). **ROI** = lucro / despesas (só se despesas > 0). Sem base, o valor é `null` na API, `—` no painel, `n/d` no PDF e vazio no CSV (nunca 0% inventado).
- O período é em **dias UTC**, início e fim inclusos, no máximo 366 dias. Padrão: do dia 1 do mês até hoje.
- Vendas e despesas gerais **não registram moeda** (a tela as rotula US$). O relatório só soma o que foi lançado e avisa isso.
- O custo de IA medido (`ai_usage`, em dólar) aparece à parte e fica fora do lucro. Despesas de IA lançadas à mão (categoria `ai`) já entram em despesas.

## Endpoints (todos exigem sessão do proprietário)
| Endpoint | O que devolve |
|---|---|
| `GET /reports/summary?start=YYYY-MM-DD&end=YYYY-MM-DD` | JSON: totais, despesas por categoria, vendas por produto, custo de IA |
| `GET /reports/export.csv?kind=summary\|sales\|expenses&start&end` | CSV (UTF-8 com BOM, para o Excel abrir os acentos) |
| `GET /reports/export.pdf?start&end` | PDF de uma a poucas páginas, em português |

Datas inválidas dão 422; período invertido, maior que 366 dias, tipo desconhecido ou mais de 50.000 linhas dão 400. Cada exportação gera um registro de auditoria (`report_exported`: formato, tipo e período; sem conteúdo).

## Segurança do CSV
Texto que começa com `=`, `+`, `-`, `@`, tab ou retorno de carro recebe um `'` na frente, para o Excel/Sheets não executar como fórmula. Números ficam como números.

## Não verificado
Aparência do PDF e do CSV abertos no Excel/Calc e no celular; PostgreSQL com milhares de linhas; uso de memória no limite de 50.000 linhas.
