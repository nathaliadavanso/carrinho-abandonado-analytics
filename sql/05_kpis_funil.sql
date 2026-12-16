-- ============================================================
-- 05_kpis_funil.sql
-- Views agregadas que alimentam o dashboard. Todas leem mart_cart_funnel
-- (regra B: 1 carrinho por e-mail, o mais antigo dentro da janela).
-- ============================================================

-- Visao geral (uma linha)
CREATE OR REPLACE VIEW `ecommerce_demo.mart_kpi_overview` AS
SELECT
  COUNT(*)                                                         AS carts,
  COUNTIF(is_converted)                                            AS conversions,
  SAFE_DIVIDE(COUNTIF(is_converted), COUNT(*))                     AS conversion_rate,
  SUM(IF(is_converted, amount, 0))                                 AS revenue,
  SAFE_DIVIDE(SUM(IF(is_converted, amount, 0)), COUNTIF(is_converted)) AS avg_ticket,
  AVG(IF(is_converted, days_to_convert, NULL))                     AS avg_days_to_convert,
  SAFE_DIVIDE(COUNTIF(conversion_channel = 'assistida'), COUNTIF(is_converted)) AS share_assisted_sales
FROM `ecommerce_demo.mart_cart_funnel`;


-- Por perfil do lead
CREATE OR REPLACE VIEW `ecommerce_demo.mart_kpi_by_profile` AS
SELECT
  lead_profile,
  COUNT(*)                                                         AS carts,
  COUNTIF(is_converted)                                            AS conversions,
  SAFE_DIVIDE(COUNTIF(is_converted), COUNT(*))                     AS conversion_rate,
  SUM(IF(is_converted, amount, 0))                                 AS revenue,
  SAFE_DIVIDE(SUM(IF(is_converted, amount, 0)), COUNTIF(is_converted)) AS avg_ticket
FROM `ecommerce_demo.mart_cart_funnel`
GROUP BY lead_profile;


-- Por canal de conversao e categoria de cupom (apenas vendas)
CREATE OR REPLACE VIEW `ecommerce_demo.mart_kpi_by_coupon` AS
SELECT
  conversion_channel,
  coupon_category,
  COUNT(*)                         AS conversions,
  SUM(amount)                      AS revenue,
  SAFE_DIVIDE(SUM(amount), COUNT(*)) AS avg_ticket
FROM `ecommerce_demo.mart_cart_funnel`
WHERE is_converted
GROUP BY conversion_channel, coupon_category;


-- Tempo ate converter
CREATE OR REPLACE VIEW `ecommerce_demo.mart_kpi_time_to_convert` AS
SELECT
  days_bucket,
  COUNT(*)                         AS conversions,
  SUM(amount)                      AS revenue
FROM `ecommerce_demo.mart_cart_funnel`
WHERE is_converted
GROUP BY days_bucket;


-- Motivo do abandono (falha de pagamento x voluntario) e recuperacao
CREATE OR REPLACE VIEW `ecommerce_demo.mart_kpi_by_abandonment` AS
SELECT
  abandonment_type,
  COALESCE(payment_failure_code, 'sem_falha')                      AS failure_code,
  payment_method,
  COUNT(*)                                                         AS carts,
  COUNTIF(is_converted)                                            AS conversions,
  SAFE_DIVIDE(COUNTIF(is_converted), COUNT(*))                     AS recovery_rate
FROM `ecommerce_demo.mart_cart_funnel`
GROUP BY abandonment_type, failure_code, payment_method;


-- Origem de trafego
CREATE OR REPLACE VIEW `ecommerce_demo.mart_kpi_by_traffic_source` AS
SELECT
  traffic_source,
  COUNT(*)                                                         AS carts,
  COUNTIF(is_converted)                                            AS conversions,
  SAFE_DIVIDE(COUNTIF(is_converted), COUNT(*))                     AS conversion_rate,
  SUM(IF(is_converted, amount, 0))                                 AS revenue
FROM `ecommerce_demo.mart_cart_funnel`
GROUP BY traffic_source;


-- Coorte por mes de criacao do carrinho
CREATE OR REPLACE VIEW `ecommerce_demo.mart_kpi_by_cart_month` AS
SELECT
  cart_month,
  COUNT(*)                                                         AS carts,
  COUNTIF(is_converted)                                            AS conversions,
  SAFE_DIVIDE(COUNTIF(is_converted), COUNT(*))                     AS conversion_rate,
  SUM(IF(is_converted, amount, 0))                                 AS revenue
FROM `ecommerce_demo.mart_cart_funnel`
GROUP BY cart_month;
