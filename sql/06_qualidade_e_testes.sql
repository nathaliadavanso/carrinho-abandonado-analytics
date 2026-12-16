-- ============================================================
-- 06_qualidade_e_testes.sql
-- 1) Relatorio de qualidade de dados: o que havia de errado nos dados brutos e
--    quanto foi tratado.
-- 2) Testes de consistencia: cada linha deve retornar failing_rows = 0.
-- ============================================================

-- ------------------------------------------------------------
-- 1) Relatorio de qualidade (bruto x tratado)
-- ------------------------------------------------------------
CREATE OR REPLACE VIEW `ecommerce_demo.mart_data_quality_report` AS
SELECT 'carrinhos: linhas brutas' AS metric, COUNT(*) AS value
FROM `ecommerce_demo.raw_carts`

UNION ALL
SELECT 'carrinhos: linhas duplicadas removidas',
  (SELECT COUNT(*) FROM `ecommerce_demo.raw_carts`) - (SELECT COUNT(*) FROM `ecommerce_demo.stg_carts`)

UNION ALL
SELECT 'carrinhos: e-mail nulo', COUNTIF(email IS NULL)
FROM `ecommerce_demo.stg_carts`

UNION ALL
SELECT 'carrinhos: e-mail com maiuscula ou espaco (normalizado)',
  COUNTIF(customer_email IS NOT NULL AND customer_email != LOWER(TRIM(customer_email)))
FROM `ecommerce_demo.raw_carts`

UNION ALL
SELECT 'carrinhos: e-mail interno ou de teste', COUNTIF(is_internal_email)
FROM `ecommerce_demo.stg_carts`

UNION ALL
SELECT 'carrinhos: telefone nulo ou invalido', COUNTIF(NOT has_valid_phone)
FROM `ecommerce_demo.stg_carts`

UNION ALL
SELECT 'carrinhos: forma de pagamento escrita fora do padrao (normalizada)',
  COUNTIF(payment_method IS NOT NULL AND payment_method NOT IN ('credit_card', 'pix', 'boleto'))
FROM `ecommerce_demo.raw_carts`

UNION ALL
SELECT 'carrinhos: forma de pagamento nula', COUNTIF(payment_method = 'unknown')
FROM `ecommerce_demo.stg_carts`

UNION ALL
SELECT 'pedidos: linhas duplicadas removidas',
  (SELECT COUNT(*) FROM `ecommerce_demo.raw_orders`) - (SELECT COUNT(*) FROM `ecommerce_demo.stg_orders`)

UNION ALL
SELECT 'pedidos: e-mail nulo recuperado pelo cadastro do cliente',
  COUNTIF(r.customer_email IS NULL AND s.email IS NOT NULL)
FROM `ecommerce_demo.raw_orders` r
JOIN `ecommerce_demo.stg_orders` s ON s.order_id = r.order_id

UNION ALL
SELECT 'pedidos: valor ate 20, incluindo acessos gratuitos (fora da analise)', COUNTIF(amount <= 20)
FROM `ecommerce_demo.stg_orders`

UNION ALL
SELECT 'pedidos: nao pagos ou reembolsados (fora da analise)', COUNTIF(order_status != 'PAID')
FROM `ecommerce_demo.stg_orders`

UNION ALL
SELECT 'pedidos: plano mensal sem vinculo de assinatura (cai em "Sem cupom")',
  COUNT(*)
FROM `ecommerce_demo.stg_orders` o
JOIN `ecommerce_demo.stg_products` p ON p.product_id = o.product_id
LEFT JOIN `ecommerce_demo.stg_paid_subscription_orders` sp ON sp.order_id = o.order_id
WHERE p.plan_type = 'subscription_monthly' AND sp.order_id IS NULL;


-- ------------------------------------------------------------
-- 2) Testes de consistencia (failing_rows deve ser 0)
-- Rode como SELECT. Nao e uma view.
-- ------------------------------------------------------------
SELECT 'stg_carts: cart_id unico' AS test_name, COUNT(*) AS failing_rows
FROM (SELECT cart_id FROM `ecommerce_demo.stg_carts` GROUP BY cart_id HAVING COUNT(*) > 1)

UNION ALL
SELECT 'stg_orders: order_id unico', COUNT(*)
FROM (SELECT order_id FROM `ecommerce_demo.stg_orders` GROUP BY order_id HAVING COUNT(*) > 1)

UNION ALL
SELECT 'mart_cart_funnel: 1 linha por e-mail (regra B)', COUNT(*)
FROM (SELECT email FROM `ecommerce_demo.mart_cart_funnel` GROUP BY email HAVING COUNT(*) > 1)

UNION ALL
SELECT 'mart_cart_funnel: nenhuma venda contada duas vezes', COUNT(*)
FROM (
  SELECT order_id FROM `ecommerce_demo.mart_cart_funnel`
  WHERE is_converted GROUP BY order_id HAVING COUNT(*) > 1
)

UNION ALL
SELECT 'mart_cart_funnel: compra sempre depois do carrinho', COUNT(*)
FROM `ecommerce_demo.mart_cart_funnel`
WHERE is_converted AND order_ts <= cart_created_at

UNION ALL
SELECT 'mart_cart_funnel: conversao dentro da janela', COUNT(*)
FROM `ecommerce_demo.mart_cart_funnel` f
CROSS JOIN `ecommerce_demo.cfg_params` p
WHERE is_converted AND days_to_convert > p.window_days

UNION ALL
SELECT 'mart_cart_funnel: venda convertida sempre com categoria de cupom', COUNT(*)
FROM `ecommerce_demo.mart_cart_funnel`
WHERE is_converted AND coupon_category IS NULL

UNION ALL
SELECT 'mart_cart_funnel: nenhum e-mail interno', COUNT(*)
FROM `ecommerce_demo.mart_cart_funnel` f
JOIN `ecommerce_demo.stg_carts` s ON s.cart_id = f.cart_id
WHERE s.is_internal_email;
