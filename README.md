# sql-performance-lab — modelagem, índices e tuning no `loja_01`

Laboratório de SQL do e-commerce fictício **`loja_01`**: schema PostgreSQL realista,
dataset determinístico, consultas analíticas de verdade e **benchmark medido** com
`EXPLAIN QUERY PLAN` antes/depois dos índices.

![CI](https://github.com/MarianaDuartePenha/sql-performance-lab/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.12-blue)
![Licença](https://img.shields.io/badge/licen%C3%A7a-MIT-green)

## O problema

"SQL além do básico" não se prova com `SELECT *`. Precisa mostrar modelagem com
integridade, índices escolhidos por seletividade e ordem de colunas, joins que
resolvem perguntas de negócio e **números** de antes/depois que mostrem o efeito.

## A solução

O repositório traz o schema (`customers`, `products`, `orders`, `order_items`,
`payments`), gera 10.000 clientes / 50.000 pedidos, roda cinco consultas analíticas
(receita por mês, top produtos, clientes sem compra, ticket médio e coorte) e mede cada
uma antes e depois de `002_indexes.sql`. Os resultados reais estão em
[`bench/results.md`](bench/results.md).

## Resultado medido (SQLite, 5 execuções, mediana)

| Consulta | Antes | Depois | Ganho |
|---|---:|---:|---:|
| `revenue_by_month` | 57,02 ms | 56,81 ms | 1,00x |
| `top_products` | 391,40 ms | 121,01 ms | **3,23x** |
| `customers_without_purchase` | 37,80 ms | 0,61 ms | **61,95x** |
| `average_ticket` | 147,69 ms | 57,78 ms | **2,56x** |
| `cohort` | 351,26 ms | 300,33 ms | 1,17x |

`customers_without_purchase` é o caso clássico: o anti-join `LEFT JOIN ... IS NULL`
passa de scan com índice automático para **covering index composto**
`(customer_id, created_at)`.

## Arquitetura

```
src/sql_perf_lab/
  domain/            models tipados + privacy (mascaramento de PII)
  application/       consultas analíticas (SQL versionado por dialeto)
  infrastructure/    conexão SQLite, PRAGMAs, dataset sintético
  interfaces/        CLI (generate, report)
migrations/          001_init.sql (schema) + 002_indexes.sql (índices justificados)
bench/               run_benchmarks.py + results.md (números reais)
```

## Como rodar

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"

sql-perf-lab generate --customers 10000 --orders 50000 --force
sql-perf-lab report --query all
sql-perf-lab report --query top_products --limit 10
python bench/run_benchmarks.py        # regera bench/results.md
```

Sem instalar o pacote:

```bash
set PYTHONPATH=src
python -m sql_perf_lab generate --force
python -m sql_perf_lab report --query revenue_by_month
```

## Consultas

| Comando | Pergunta de negócio | Técnica |
|---|---|---|
| `--query revenue_by_month` | receita e pedidos pagos por mês | join + `GROUP BY` + filtro parcial |
| `--query top_products` | produtos que mais geram receita | join triplo + agregação |
| `--query customers_without_purchase` | clientes que nunca compraram | anti-join (`LEFT JOIN ... IS NULL`) |
| `--query average_ticket` | ticket médio dos pedidos pagos | subquery + `AVG` |
| `--query cohort` | retenção por mês de primeira compra | CTE + window/agregação |

## Testes

```bash
pytest
```

- **29 testes**, **97% de cobertura** (gate de 80%).
- Dataset pequeno e determinístico em SQLite in-memory para validar cada consulta.
- Casos de borda: pedido sem itens, pagamento estornado não entra na receita,
  cliente sem compra, e mascaramento de e-mail/nome.

## Decisões técnicas

- **Migration SQL pura e versionada** em vez de ORM: o objetivo é provar modelagem e
  DDL, não esconder o SQL.
- **Índice parcial** em `payments(order_id) WHERE status='paid'`: menor, e ainda impõe
  a regra de um pagamento confirmado por pedido.
- **Índice composto `(customer_id, created_at)`** em vez de dois simples: atende o
  anti-join e o histórico por cliente sem bitmap AND.
- **Dois índices simples** em `order_items` (`order_id`, `product_id`): as consultas
  usam caminhos distintos; composto não ajudaria.
- **Benchmark em SQLite** porque não há PostgreSQL no ambiente; o README e o
  `results.md` declaram isso e as migrations são PostgreSQL. A direção do plano é o que
  se quer demonstrar.
- **PII mascarada na saída** (`mask_email`, `mask_name`): relatório não vira vazamento.

## Segurança

- Consultas sempre parametrizadas; nenhuma interpolação de string com entrada.
- `cpf` e `email` nunca aparecem completos nos relatórios; `domain/privacy.py` mascara.
- Dataset é **sintético**; nenhum dado real é usado.
- Acesso ao banco por credencial de ambiente; `.env` ignorado.
- Exportação de relatório é tratada como dado pessoal (ver plano de incidente).
- CI roda `bandit`, `pip-audit`, `ruff`, `mypy` e testes.

- [`SECURITY.md`](SECURITY.md)
- [`docs/SECURITY_MODEL.md`](docs/SECURITY_MODEL.md)
- [`docs/INCIDENT_RESPONSE.md`](docs/INCIDENT_RESPONSE.md) — exemplo de exportação com
  PII e como o mascaramento por coluna teria evitado.

## English summary

SQL performance lab for the fictional store `loja_01`: PostgreSQL schema with
integrity constraints, justified indexes (partial and composite), and five analytical
queries. A deterministic 10k/50k dataset is benchmarked before/after indexing with
real medians (up to 62x speedup). Includes PII masking and a data-leak incident plan
for report exports. 29 tests, 97% coverage.
