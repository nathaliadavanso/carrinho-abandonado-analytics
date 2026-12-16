-- ============================================================
-- 00_parametros.sql
-- Parametros do modelo em um unico lugar.
-- Dataset ficticio: ecommerce_demo (BigQuery)
--
-- ref_date    : "hoje" do cenario ficticio (os dados vao ate essa data)
-- window_days : janela de recuperacao do carrinho, em dias. Um carrinho so entra
--               na analise se foi criado dentro da janela e uma compra so conta
--               como conversao se ocorrer ate window_days depois do carrinho.
-- ============================================================

CREATE OR REPLACE VIEW `ecommerce_demo.cfg_params` AS
SELECT
  DATE '2025-03-31' AS ref_date,
  45                AS window_days;
