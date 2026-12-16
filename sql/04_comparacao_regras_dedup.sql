-- ============================================================
-- 04_comparacao_regras_dedup.sql
-- Compara duas regras de deduplicacao de carrinhos e explica de onde vem a
-- diferenca entre elas.
--
--   Regra A: 1 carrinho por e-mail por mes (o mais recente do mes)
--   Regra B: 1 carrinho por e-mail na janela (o mais antigo)
--
-- Como a venda e ligada ao carrinho ("primeira compra depois do carrinho"),
-- escolher outro carrinho para representar o lead muda se a venda aparece,
-- onde aparece e quantas vezes:
--   * Efeito 1 (duplicidade): carrinho em um mes, outro no mes seguinte e compra
--     depois dos dois -> a regra A conta a mesma venda nas duas linhas.
--   * Efeito 2 (venda perdida): carrinho, compra e novo carrinho NO MESMO MES ->
--     a regra A guarda so o ultimo carrinho, que e posterior a compra, e a venda
--     fica sem carrinho vinculado.
--
-- Pratica de validacao: rode primeiro como SELECT e confira os numeros antes
-- de publicar qualquer CREATE OR REPLACE VIEW.
-- ============================================================

-- Resumo por regra
CREATE OR REPLACE VIEW `ecommerce_demo.mart_dedup_rule_summary` AS
SELECT
  'A - 1 por e-mail por mes (mais recente)'                         AS rule_name,
  COUNT(*)                                                          AS carts,
  COUNTIF(is_converted)                                             AS conversions,
  COUNT(DISTINCT IF(is_converted, order_id, NULL))                  AS distinct_orders,
  SUM(IF(is_converted, amount, 0))                                  AS revenue
FROM `ecommerce_demo.int_cart_base`
WHERE rank_rule_a = 1

UNION ALL

SELECT
  'B - 1 por e-mail na janela (mais antigo)'                        AS rule_name,
  COUNT(*)                                                          AS carts,
  COUNTIF(is_converted)                                             AS conversions,
  COUNT(DISTINCT IF(is_converted, order_id, NULL))                  AS distinct_orders,
  SUM(IF(is_converted, amount, 0))                                  AS revenue
FROM `ecommerce_demo.int_cart_base`
WHERE rank_rule_b = 1;


-- Decomposicao da diferenca de conversoes entre as regras
CREATE OR REPLACE VIEW `ecommerce_demo.mart_dedup_rule_decomposition` AS
WITH rule_a AS (
  SELECT * FROM `ecommerce_demo.int_cart_base` WHERE rank_rule_a = 1
),
rule_b AS (
  SELECT * FROM `ecommerce_demo.int_cart_base` WHERE rank_rule_b = 1
),
only_in_b AS (
  SELECT order_id, email, cart_month, order_ts
  FROM rule_b
  WHERE is_converted
    AND order_id NOT IN (SELECT order_id FROM rule_a WHERE is_converted AND order_id IS NOT NULL)
),
only_in_a AS (
  SELECT order_id
  FROM rule_a
  WHERE is_converted
    AND order_id NOT IN (SELECT order_id FROM rule_b WHERE is_converted AND order_id IS NOT NULL)
)
SELECT
  '1. vendas contadas mais de uma vez na regra A' AS metric,
  (SELECT COUNTIF(is_converted) - COUNT(DISTINCT IF(is_converted, order_id, NULL)) FROM rule_a) AS value

UNION ALL

SELECT
  '2. vendas que so aparecem na regra B (ficavam sem carrinho na A)',
  (SELECT COUNT(*) FROM only_in_b)

UNION ALL

SELECT
  '3. destas, vendas com outro carrinho do mesmo lead no mesmo mes depois da compra',
  (SELECT COUNT(DISTINCT b.order_id)
   FROM only_in_b b
   JOIN `ecommerce_demo.int_cart_base` c2
     ON c2.email = b.email
    AND c2.cart_month = b.cart_month
    AND c2.cart_created_at > b.order_ts)

UNION ALL

SELECT
  '4. vendas que so aparecem na regra A (lead com mais de uma compra)',
  (SELECT COUNT(*) FROM only_in_a);
