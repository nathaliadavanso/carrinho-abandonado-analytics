-- ============================================================
-- 01_staging.sql
-- Camada de staging: limpeza e padronizacao das tabelas brutas.
-- Aqui NAO se aplicam regras de negocio (isso fica nas camadas seguintes),
-- apenas tratamento de qualidade de dados:
--   * remocao de linhas duplicadas
--   * padronizacao de texto (caixa, espacos, variacoes de escrita)
--   * conversao de tipos com SAFE_CAST
--   * recuperacao de e-mail nulo em pedidos via cadastro de clientes
--   * sinalizacao (flag) de e-mails internos/teste e de telefones invalidos
-- Origem: tabelas raw_* carregadas a partir de data/raw/*.csv
-- ============================================================


-- ------------------------------------------------------------
-- Produtos (catalogo)
-- ------------------------------------------------------------
CREATE OR REPLACE VIEW `ecommerce_demo.stg_products` AS
SELECT
  product_id,
  TRIM(product_name) AS product_name,
  TRIM(category)     AS category,
  plan_type,
  list_price,
  target_type,
  access_days
FROM `ecommerce_demo.raw_products`;


-- ------------------------------------------------------------
-- Clientes
-- ------------------------------------------------------------
CREATE OR REPLACE VIEW `ecommerce_demo.stg_customers` AS
SELECT
  customer_id,
  LOWER(TRIM(email))                    AS email,
  SAFE_CAST(created_at AS TIMESTAMP)    AS created_at,
  account_type,
  CASE
    WHEN UPPER(TRIM(country)) IN ('BR', 'BRA', 'BRASIL')   THEN 'BR'
    WHEN UPPER(TRIM(country)) IN ('PT', 'PTA', 'PORTUGAL') THEN 'PT'
    WHEN UPPER(TRIM(country)) IN ('US', 'USA')              THEN 'US'
    ELSE 'OUTRO'
  END                                   AS country
FROM `ecommerce_demo.raw_customers`;


-- ------------------------------------------------------------
-- Carrinhos
-- Problemas tratados: cart_id duplicado, e-mail com maiuscula/espacos/nulo,
-- forma de pagamento escrita de varias formas, telefone em formatos diferentes
-- (com/sem DDI, mascara) ou truncado, pais escrito de varias formas.
-- ------------------------------------------------------------
CREATE OR REPLACE VIEW `ecommerce_demo.stg_carts` AS
WITH normalized AS (
  SELECT
    cart_id,
    NULLIF(LOWER(TRIM(customer_email)), '')                   AS email,
    product_id,
    SAFE_CAST(created_at AS TIMESTAMP)                        AS created_at,
    UPPER(TRIM(status))                                       AS status,
    REGEXP_REPLACE(COALESCE(phone, ''), r'[^0-9]', '')        AS phone_digits_raw,
    CASE
      WHEN UPPER(TRIM(country)) IN ('BR', 'BRA', 'BRASIL')   THEN 'BR'
      WHEN UPPER(TRIM(country)) IN ('PT', 'PTA', 'PORTUGAL') THEN 'PT'
      WHEN UPPER(TRIM(country)) IN ('US', 'USA')              THEN 'US'
      ELSE 'OUTRO'
    END                                                       AS country,
    CASE
      WHEN LOWER(TRIM(payment_method)) IN ('credit_card', 'credit card', 'cartao_credito', 'cartao') THEN 'credit_card'
      WHEN LOWER(TRIM(payment_method)) = 'pix'    THEN 'pix'
      WHEN LOWER(TRIM(payment_method)) = 'boleto' THEN 'boleto'
      ELSE 'unknown'
    END                                                       AS payment_method,
    NULLIF(TRIM(payment_failure_code), '')                    AS payment_failure_code,
    COALESCE(NULLIF(TRIM(traffic_source), ''), 'unknown')     AS traffic_source
  FROM `ecommerce_demo.raw_carts`
),
phones AS (
  SELECT
    *,
    -- remove o DDI (55) quando o numero tem 12 ou 13 digitos
    CASE
      WHEN LENGTH(phone_digits_raw) IN (12, 13) AND STARTS_WITH(phone_digits_raw, '55')
        THEN SUBSTR(phone_digits_raw, 3)
      ELSE phone_digits_raw
    END AS phone_digits
  FROM normalized
),
dedup AS (
  -- mesmo cart_id em mais de uma linha: fica a linha com telefone valido (se houver)
  SELECT
    *,
    ROW_NUMBER() OVER (
      PARTITION BY cart_id
      ORDER BY (LENGTH(phone_digits) BETWEEN 10 AND 11) DESC, phone_digits
    ) AS rn
  FROM phones
)
SELECT
  cart_id,
  email,
  product_id,
  created_at,
  status,
  phone_digits,
  (LENGTH(phone_digits) BETWEEN 10 AND 11)                                   AS has_valid_phone,
  country,
  payment_method,
  payment_failure_code,
  traffic_source,
  COALESCE(REGEXP_CONTAINS(email, r'@(empresa-demo|parceiro-demo)\.com$'), FALSE) AS is_internal_email
FROM dedup
WHERE rn = 1;


-- ------------------------------------------------------------
-- Pedidos
-- Problemas tratados: order_id duplicado, e-mail nulo (recuperado pelo cadastro
-- do cliente), cupom com caixa/espaco diferente, textos com espacos.
-- ------------------------------------------------------------
CREATE OR REPLACE VIEW `ecommerce_demo.stg_orders` AS
WITH dedup AS (
  SELECT
    *,
    ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY order_ts) AS rn
  FROM `ecommerce_demo.raw_orders`
)
SELECT
  o.order_id,
  o.customer_id,
  COALESCE(NULLIF(LOWER(TRIM(o.customer_email)), ''), c.email) AS email,
  o.product_id,
  SAFE_CAST(o.order_ts AS TIMESTAMP)                           AS order_ts,
  o.amount,
  UPPER(TRIM(o.order_status))                                  AS order_status,
  UPPER(TRIM(o.access_grant_type))                             AS access_grant_type,
  LOWER(TRIM(o.customer_type))                                 AS customer_type,
  CASE
    WHEN NULLIF(TRIM(o.coupon_code), '') IS NULL THEN NULL
    ELSE UPPER(TRIM(o.coupon_code))              -- cupom de vendedor (VEND-) ou de campanha
  END                                                          AS coupon_code,
  NULLIF(TRIM(o.admin_note), '')                               AS admin_note,
  o.previous_order_id,
  SAFE_CAST(o.access_start AS TIMESTAMP)                       AS access_start,
  SAFE_CAST(o.access_end AS TIMESTAMP)                         AS access_end
FROM dedup o
LEFT JOIN `ecommerce_demo.stg_customers` c ON c.customer_id = o.customer_id
WHERE o.rn = 1;


-- ------------------------------------------------------------
-- Pedidos de assinatura mensal com parcela paga
-- ------------------------------------------------------------
CREATE OR REPLACE VIEW `ecommerce_demo.stg_paid_subscription_orders` AS
SELECT DISTINCT order_id
FROM `ecommerce_demo.raw_subscription_payments`
WHERE UPPER(TRIM(status)) = 'PAID';
