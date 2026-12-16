-- ============================================================
-- 02_historico_pedidos.sql
-- Historico de compras validas, com classificacao da origem da venda.
--
-- Regras:
--   * Compra valida: pedido pago, acesso pago (exclui teste gratis e cortesia),
--     valor acima de 20, cliente pessoa fisica e produto B2C.
--   * coupon_category classifica COMO a venda foi feita:
--       - familia "Assistida": venda com apoio do time comercial
--           assinatura mensal, desconto negociado (cupom VEND-), cadastro manual
--       - Renovacao manual (registrada pelo comercial, mas e renovacao)
--       - Convenio corporativo (cupom VEND- + observacao de convenio)
--       - Cupom de campanha (codigo de marketing)
--       - Sem cupom
--   * conversion_channel: "assistida" para a familia Assistida. A renovacao
--     manual fica fora: na pratica e renovacao e nao venda assistida de
--     cliente novo. Todo o resto e "organica".
--
-- Armadilha documentada: o campo coupon_code fica vazio em assinatura mensal,
-- cadastro manual e renovacao manual. Classificar so pelo coupon_code manda
-- tudo isso para "Sem cupom". Por isso a regra olha tambem a observacao do
-- pedido, a ligacao com a assinatura mensal e o pedido anterior.
-- ============================================================

CREATE OR REPLACE VIEW `ecommerce_demo.int_order_history` AS
WITH classified AS (
  SELECT
    o.order_id,
    o.email,
    o.order_ts,
    o.access_start,
    o.access_end,
    o.amount,
    o.coupon_code,
    pr.product_name,
    pr.category,
    pr.plan_type,
    CASE
      WHEN sp.order_id IS NOT NULL
        THEN 'Assistida: assinatura mensal'
      WHEN STARTS_WITH(o.coupon_code, 'VEND-')
           AND LOWER(COALESCE(o.admin_note, '')) LIKE '%convenio corporativo%'
        THEN 'Convênio corporativo'
      WHEN STARTS_WITH(o.coupon_code, 'VEND-')
        THEN 'Assistida: desconto negociado'
      WHEN o.coupon_code IS NULL
           AND REGEXP_CONTAINS(LOWER(COALESCE(o.admin_note, '')), r'(cadastro|renovacao) manual')
           AND o.previous_order_id IS NULL
        THEN 'Assistida: cadastro manual'
      WHEN o.coupon_code IS NULL
           AND REGEXP_CONTAINS(LOWER(COALESCE(o.admin_note, '')), r'(cadastro|renovacao) manual')
           AND o.previous_order_id IS NOT NULL
        THEN 'Renovação manual'
      WHEN o.coupon_code IS NULL
        THEN 'Sem cupom'
      ELSE 'Cupom de campanha'
    END AS coupon_category
  FROM `ecommerce_demo.stg_orders` o
  JOIN `ecommerce_demo.stg_products` pr ON pr.product_id = o.product_id
  LEFT JOIN `ecommerce_demo.stg_paid_subscription_orders` sp ON sp.order_id = o.order_id
  WHERE o.email IS NOT NULL
    AND o.order_status = 'PAID'
    AND o.access_grant_type = 'PAID'
    AND o.amount > 20
    AND o.customer_type = 'individual'
    AND pr.target_type = 'B2C'
)
SELECT
  *,
  CASE
    WHEN STARTS_WITH(coupon_category, 'Assistida:')
      THEN 'assistida'
    ELSE 'organica'
  END AS conversion_channel
FROM classified;
