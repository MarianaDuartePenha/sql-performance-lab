# Arquitetura — sql-performance-lab

## Modelo de dados (DER)

```
customers 1 ──── * orders 1 ──── * order_items * ──── 1 products
   id                id              order_id             id
   name              customer_id     product_id           sku
   email (UQ)        status          quantity             name
   cpf (UQ)          channel         unit_price           category
   created_at        created_at      discount             unit_price
   city/state        total_amount                         active
                        │
                        1
                        │
                        *
                    payments
                      id, order_id, method, status, amount,
                      paid_at, refunded_at
```

Regras no banco: `email`/`cpf` únicos, `status`/`channel` restritos por `CHECK`,
`quantity > 0`, `amount >= 0`, `paid` exige `paid_at`, `refunded` exige `paid_at` e
`refunded_at`. Índice único parcial garante **no máximo um pagamento `paid` por pedido**.

## Índices e por que cada um existe

| Índice | Consumidor | Justificativa |
|---|---|---|
| `uq_payments_paid_order (order_id) WHERE status='paid'` | receita, ticket, coorte | parcial (só ~85% das linhas) + regra de negócio |
| `idx_payments_paid_at (paid_at) WHERE status='paid'` | receita por mês, coorte | varredura ordenada por data sem ordenar em memória |
| `idx_orders_customer_created (customer_id, created_at)` | anti-join, histórico | composto atende igualdade + range; um B-tree, não dois |
| `idx_order_items_order (order_id)` | `JOIN order_items` | caminho de junção por pedido |
| `idx_order_items_product (product_id)` | top produtos | agregação por produto |

**Composto vs. dois simples:** em `orders`, a consulta filtra `customer_id` e ordena
por `created_at`; o composto resolve os dois. Em `order_items`, nenhuma consulta filtra
`order_id` e `product_id` juntos com seletividade; dois índices simples são melhores.

**Ordem das colunas:** igualdade primeiro (`customer_id`), range depois (`created_at`).

## Camadas

```
interfaces/cli.py        argparse → caso de uso → tabela/JSON
application/analytics.py SQL por dialeto, sem I/O de rede
infrastructure/          conexão, PRAGMAs e geração do dataset
domain/                  dataclasses de resultado + mascaramento de PII
```

`domain` não conhece SQLite. `application` recebe uma conexão (porta implícita via
DB-API) e devolve dataclasses, o que permite testar com SQLite in-memory.

## Benchmark

`bench/run_benchmarks.py` cria o banco **sem** índices, aquece, mede 5 execuções
(mediana), aplica `002_indexes.sql`, roda `ANALYZE` e mede de novo. Grava
`bench/results.md` com plano e tempo de cada consulta. O arquivo é versionado para que
o número possa ser auditado.

## Decisões

1. **SQL puro versionado**: o objetivo é demonstrar DDL, constraints e índices.
2. **SQLite no benchmark**: disponível offline; a limitação está declarada.
3. **Coorte com CTE**: legível e testável, sem window function obscura.
4. **Anti-join explícito** (`LEFT JOIN ... IS NULL`) em vez de `NOT IN`: evita
   armadilha de `NULL` e é mais rápido com o índice composto.
