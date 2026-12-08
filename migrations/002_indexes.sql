-- loja_01 — índices justificados pelo workload analítico.
-- Ordem: executar depois de 001_init.sql.
-- Cada índice abaixo tem um consumidor explícito em src/sql_perf_lab/application/analytics.py.

BEGIN;

-- 1) Garante a regra "no máximo um pagamento confirmado por pedido" e serve
--    de caminho de join para receita/coorte. Índice PARCIAL: só as linhas
--    status='paid', portanto menor que um índice completo em (order_id).
CREATE UNIQUE INDEX uq_payments_paid_order
    ON payments (order_id)
    WHERE status = 'paid';

-- 2) Receita por mês e coorte filtram status='paid' e precisam de paid_at.
--    A seletividade de status é baixa (3 valores), então o predicado parcial
--    remove ~15% das linhas e permite varredura ordenada por paid_at.
CREATE INDEX idx_payments_paid_at
    ON payments (paid_at)
    WHERE status = 'paid';

-- 3) Anti-join "clientes sem compra" usa orders.customer_id; o histórico por
--    cliente também filtra janela de created_at. Um composto (customer_id,
--    created_at) atende os dois com um único B-tree; dois índices simples
--    exigiriam bitmap AND e leitura extra.
CREATE INDEX idx_orders_customer_created
    ON orders (customer_id, created_at);

-- 4) Agregação por pedido (JOIN order_items ON order_id) e top produtos
--    (GROUP BY product_id) são caminhos distintos. Aqui dois índices simples
--    são melhores que um composto: nenhuma consulta filtra os dois juntos
--    com seletividade suficiente para justificar (order_id, product_id).
CREATE INDEX idx_order_items_order
    ON order_items (order_id);
CREATE INDEX idx_order_items_product
    ON order_items (product_id);

COMMIT;
