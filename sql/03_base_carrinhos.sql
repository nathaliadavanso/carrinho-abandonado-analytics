-- ============================================================
-- 03_base_carrinhos.sql
-- Base de carrinhos abandonados com perfil do lead, conversao e as duas
-- regras de deduplicacao em competicao.
--
-- Escopo do carrinho (todas as regras abaixo sao filtros de negocio):
--   * carrinho NAO aprovado (aprovado = compra concluida, nao abandono)
--   * criado dentro da janela (cfg_params.window_days) ate a data de referencia
--   * e-mail presente e nao interno/teste
--   * telefone valido (sem telefone nao ha como recuperar por contato)
--   * produto B2C e fora da categoria "Vale-presente"
--   * cliente pessoa fisica (exclui membros de conta corporativa)
--
-- Perfil do lead NO MOMENTO do abandono:
--   cliente_ativo : tinha acesso vigente na data do carrinho
--   ex_cliente    : ja comprou antes, mas sem acesso vigente
--   novo_lead     : nunca comprou antes
--
-- Conversao: primeira compra valida DEPOIS do carrinho, no maximo window_days
-- dias depois. A venda e ligada ao carrinho pelo e-mail.
--
-- Regras de deduplicacao (um lead pode ter varios carrinhos):
--   rank_rule_a : 1 por e-mail POR MES, carrinho mais recente do mes
--   rank_rule_b : 1 por e-mail na janela, carrinho mais ANTIGO   <- regra adotada
-- Ver 04_comparacao_regras_dedup.sql para o impacto de cada uma.
-- ============================================================

CREATE OR REPLACE VIEW `ecommerce_demo.int_cart_base` AS
WITH params AS (
  SELECT ref_date, window_days, DATE_SUB(ref_date, INTERVAL window_days DAY) AS window_start
  FROM `ecommerce_demo.cfg_params`
),
carts_scope AS (
  SELECT c.*, pr.product_name, pr.category
  FROM `ecommerce_demo.stg_carts` c
  CROSS JOIN params p
  JOIN `ecommerce_demo.stg_products` pr ON pr.product_id = c.product_id
  LEFT JOIN `ecommerce_demo.stg_customers` cu ON cu.email = c.email
  WHERE c.status <> 'APPROVED'
    AND DATE(c.created_at) BETWEEN p.window_start AND p.ref_date
    AND c.email IS NOT NULL
    AND NOT c.is_internal_email
    AND c.has_valid_phone
    AND pr.target_type = 'B2C'
    AND pr.category <> 'Vale-presente'
    AND COALESCE(cu.account_type, 'individual') = 'individual'
),
profile AS (
  SELECT
    c.cart_id,
    LOGICAL_OR(IFNULL(c.created_at BETWEEN h.access_start AND h.access_end, FALSE)) AS has_active_access,
    LOGICAL_OR(IFNULL(h.order_ts < c.created_at, FALSE))                            AS has_prior_purchase
  FROM carts_scope c
  LEFT JOIN `ecommerce_demo.int_order_history` h ON h.email = c.email
  GROUP BY c.cart_id
),
first_purchase_after_cart AS (
  SELECT cart_id, order_id, order_ts, product_name, amount, coupon_category, conversion_channel
  FROM (
    SELECT
      c.cart_id,
      h.order_id,
      h.order_ts,
      h.product_name,
      h.amount,
      h.coupon_category,
      h.conversion_channel,
      ROW_NUMBER() OVER (PARTITION BY c.cart_id ORDER BY h.order_ts, h.order_id) AS rn
    FROM carts_scope c
    JOIN `ecommerce_demo.int_order_history` h
      ON h.email = c.email AND h.order_ts > c.created_at
  )
  WHERE rn = 1
)
SELECT
  c.cart_id,
  c.email,
  c.created_at                                         AS cart_created_at,
  FORMAT_DATE('%Y-%m', DATE(c.created_at))             AS cart_month,
  c.product_name                                       AS cart_product,
  c.category                                           AS cart_category,
  c.payment_method,
  c.payment_failure_code,
  CASE WHEN c.payment_failure_code IS NULL THEN 'abandono_voluntario' ELSE 'falha_de_pagamento' END AS abandonment_type,
  c.traffic_source,
  c.country,
  CASE
    WHEN pf.has_active_access  THEN 'cliente_ativo'
    WHEN pf.has_prior_purchase THEN 'ex_cliente'
    ELSE 'novo_lead'
  END                                                  AS lead_profile,
  fp.order_id,
  fp.order_ts,
  fp.product_name                                      AS purchased_product,
  fp.amount,
  fp.coupon_category,
  fp.conversion_channel,
  DATE_DIFF(DATE(fp.order_ts), DATE(c.created_at), DAY) AS days_to_convert,
  (fp.order_id IS NOT NULL
   AND DATE_DIFF(DATE(fp.order_ts), DATE(c.created_at), DAY) <= p.window_days) AS is_converted,
  ROW_NUMBER() OVER (
    PARTITION BY c.email, FORMAT_DATE('%Y-%m', DATE(c.created_at))
    ORDER BY c.created_at DESC, c.cart_id DESC
  )                                                    AS rank_rule_a,
  ROW_NUMBER() OVER (
    PARTITION BY c.email
    ORDER BY c.created_at ASC, c.cart_id ASC
  )                                                    AS rank_rule_b
FROM carts_scope c
CROSS JOIN params p
JOIN profile pf ON pf.cart_id = c.cart_id
LEFT JOIN first_purchase_after_cart fp ON fp.cart_id = c.cart_id;


-- ------------------------------------------------------------
-- Tabela oficial do funil (regra B), consumida pelo dashboard
-- ------------------------------------------------------------
CREATE OR REPLACE VIEW `ecommerce_demo.mart_cart_funnel` AS
SELECT
  * EXCEPT (rank_rule_a, rank_rule_b),
  CASE
    WHEN NOT is_converted    THEN NULL
    WHEN days_to_convert <= 1  THEN '0-1 dia'
    WHEN days_to_convert <= 7  THEN '2-7 dias'
    WHEN days_to_convert <= 14 THEN '8-14 dias'
    WHEN days_to_convert <= 30 THEN '15-30 dias'
    ELSE '31+ dias'
  END AS days_bucket
FROM `ecommerce_demo.int_cart_base`
WHERE rank_rule_b = 1;
