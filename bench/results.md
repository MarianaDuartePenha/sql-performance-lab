# Benchmark SQL — loja_01

Gerado em **2026-12-07 19:46:07 UTC** por `bench/run_benchmarks.py`.

## Ambiente

- Python: `3.12.16`
- SQLite: `3.54.1`
- Dialeto do benchmark: **SQLite** (fallback local; migrations são PostgreSQL).
- `PRAGMA journal_mode=WAL`, `synchronous=NORMAL`, `ANALYZE` após carga.
- Dataset determinístico (seed `42`): customers=10.000, products=400, orders=50.000, order_items=112.546, payments=47.408
- Mediana de **5 execuções** por consulta, após aquecimento.
- `EXPLAIN QUERY PLAN` capturado antes e depois de `002_indexes.sql`.

## Resumo

| Consulta | Linhas | Antes (ms) | Depois (ms) | Ganho |
|---|---:|---:|---:|---:|
| `revenue_by_month` | 18 | 57.02 | 56.81 | 1.00x |
| `top_products` | 10 | 391.40 | 121.01 | 3.23x |
| `customers_without_purchase` | 10 | 37.80 | 0.61 | 61.95x |
| `average_ticket` | 1 | 147.69 | 57.78 | 2.56x |
| `cohort` | 171 | 351.26 | 300.33 | 1.17x |

> Ganho = tempo antes / tempo depois. Valores abaixo de 1,00x mostram regressão ou ruído; todos os números são de execução real nesta máquina.

## Planos antes/depois

### `revenue_by_month`

- Linhas: 18 -> 18
- Mediana: 57.02 ms -> 56.81 ms

**Antes:**
```text
SCAN p \| SEARCH o USING INTEGER PRIMARY KEY (rowid=?) \| USE TEMP B-TREE FOR GROUP BY \| USE TEMP B-TREE FOR count(DISTINCT)
```

**Depois:**
```text
SCAN p \| SEARCH o USING INTEGER PRIMARY KEY (rowid=?) \| USE TEMP B-TREE FOR GROUP BY \| USE TEMP B-TREE FOR count(DISTINCT)
```

### `top_products`

- Linhas: 10 -> 10
- Mediana: 391.40 ms -> 121.01 ms

**Antes:**
```text
SCAN pr \| BLOOM FILTER ON oi (product_id=?) \| SEARCH oi USING AUTOMATIC COVERING INDEX (product_id=?) \| SEARCH o USING INTEGER PRIMARY KEY (rowid=?) \| BLOOM FILTER ON p (order_id=? AND status=?) \| SEARCH p USING AUTOMATIC PARTIAL COVERING INDEX (order_id=? AND status=?) \| USE TEMP B-TREE FOR ORDER BY
```

**Depois:**
```text
SCAN p USING COVERING INDEX uq_payments_paid_order \| SEARCH o USING INTEGER PRIMARY KEY (rowid=?) \| SEARCH oi USING INDEX idx_order_items_order (order_id=?) \| SEARCH pr USING INTEGER PRIMARY KEY (rowid=?) \| USE TEMP B-TREE FOR GROUP BY \| USE TEMP B-TREE FOR ORDER BY
```

### `customers_without_purchase`

- Linhas: 10 -> 10
- Mediana: 37.80 ms -> 0.61 ms

**Antes:**
```text
SCAN c \| BLOOM FILTER ON o (customer_id=?) \| SEARCH o USING AUTOMATIC COVERING INDEX (customer_id=?) LEFT-JOIN
```

**Depois:**
```text
SCAN c \| SEARCH o USING COVERING INDEX idx_orders_customer_created (customer_id=?) LEFT-JOIN
```

### `average_ticket`

- Linhas: 1 -> 1
- Mediana: 147.69 ms -> 57.78 ms

**Antes:**
```text
CO-ROUTINE t \| SCAN o \| BLOOM FILTER ON oi (order_id=?) \| SEARCH oi USING AUTOMATIC COVERING INDEX (order_id=?) \| BLOOM FILTER ON p (order_id=? AND status=?) \| SEARCH p USING AUTOMATIC PARTIAL COVERING INDEX (order_id=? AND status=?) \| SCAN t
```

**Depois:**
```text
CO-ROUTINE t \| SCAN o \| SEARCH p USING COVERING INDEX uq_payments_paid_order (order_id=?) \| SEARCH oi USING INDEX idx_order_items_order (order_id=?) \| SCAN t
```

### `cohort`

- Linhas: 171 -> 171
- Mediana: 351.26 ms -> 300.33 ms

**Antes:**
```text
CO-ROUTINE activity \| SCAN p \| SEARCH o USING INTEGER PRIMARY KEY (rowid=?) \| BLOOM FILTER ON oi (order_id=?) \| SEARCH oi USING AUTOMATIC COVERING INDEX (order_id=?) \| USE TEMP B-TREE FOR GROUP BY \| MATERIALIZE first_purchase \| SCAN p \| SEARCH o USING INTEGER PRIMARY KEY (rowid=?) \| USE TEMP B-TREE FOR GROUP BY \| MATERIALIZE cohort_size \| SCAN first_purchase \| USE TEMP B-TREE FOR GROUP BY \| SCAN a \| BLOOM FILTER ON f (customer_id=?) \| SEARCH f USING AUTOMATIC COVERING INDEX (customer_id=?) \| BLOOM FILTER ON cs (cohort_month=?) \| SEARCH cs USING AUTOMATIC COVERING INDEX (cohort_month=?) \| USE TEMP B-TREE FOR GROUP BY \| USE TEMP B-TREE FOR count(DISTINCT) \| USE TEMP B-TREE FOR ORDER BY
```

**Depois:**
```text
CO-ROUTINE activity \| SCAN p USING INDEX uq_payments_paid_order \| SEARCH o USING INTEGER PRIMARY KEY (rowid=?) \| SEARCH oi USING INDEX idx_order_items_order (order_id=?) \| USE TEMP B-TREE FOR GROUP BY \| MATERIALIZE first_purchase \| SCAN p USING INDEX uq_payments_paid_order \| SEARCH o USING INTEGER PRIMARY KEY (rowid=?) \| USE TEMP B-TREE FOR GROUP BY \| MATERIALIZE cohort_size \| SCAN first_purchase \| USE TEMP B-TREE FOR GROUP BY \| SCAN a \| BLOOM FILTER ON f (customer_id=?) \| SEARCH f USING AUTOMATIC COVERING INDEX (customer_id=?) \| BLOOM FILTER ON cs (cohort_month=?) \| SEARCH cs USING AUTOMATIC COVERING INDEX (cohort_month=?) \| USE TEMP B-TREE FOR GROUP BY \| USE TEMP B-TREE FOR count(DISTINCT) \| USE TEMP B-TREE FOR ORDER BY
```

## Metodologia e limitações

1. O banco é criado sem os índices de `002_indexes.sql` e carregado com 10.000 clientes / 50.000 pedidos.
2. Cada consulta roda uma vez para aquecer e depois 5 vezes; usa-se a mediana.
3. Os índices são criados, `ANALYZE` é executado e as mesmas consultas rodam de novo.
4. O tempo inclui executar e materializar as linhas em Python (`fetchall`).
5. SQLite é single-thread e o cache do SO influencia; os números provam a direção do plano, não um SLA de produção.
6. Em PostgreSQL, validar com `EXPLAIN (ANALYZE, BUFFERS)` e `pg_stat_statements`; o schema e os índices equivalentes estão em `migrations/`.
