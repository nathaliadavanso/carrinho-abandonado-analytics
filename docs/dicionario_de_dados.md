# Dicionário de dados

Todos os dados são fictícios e gerados por `src/generate_fake_data.py`.

## Tabelas brutas (`ecommerce_demo.raw_*`)

| Tabela | Linha representa | Campos principais |
|---|---|---|
| `raw_customers` | Um cliente cadastrado | `customer_id`, `email`, `account_type` (individual ou corporate_member), `country` |
| `raw_products` | Um produto do catálogo | `product_id`, `product_name`, `category`, `plan_type`, `list_price`, `target_type` (B2C ou B2B), `access_days` |
| `raw_carts` | Um carrinho criado | `cart_id`, `customer_email`, `product_id`, `created_at`, `status` (ABANDONED ou APPROVED), `phone`, `country`, `payment_method`, `payment_failure_code`, `traffic_source` |
| `raw_orders` | Um pedido | `order_id`, `customer_email`, `product_id`, `order_ts`, `amount`, `order_status`, `access_grant_type`, `customer_type`, `coupon_code`, `admin_note`, `previous_order_id`, `access_start`, `access_end` |
| `raw_subscription_payments` | Uma parcela paga de assinatura mensal | `order_id`, `status`, `paid_at` |

`payment_failure_code` nulo significa abandono voluntário (sem erro de pagamento).

## Problemas de qualidade injetados de propósito

| Tabela | Problema | Tratamento |
|---|---|---|
| carts | `cart_id` duplicado | `ROW_NUMBER` por `cart_id`, mantendo a linha com telefone válido |
| carts | e-mail com maiúscula, espaços ou nulo | `LOWER(TRIM())`; nulos ficam fora da base |
| carts | e-mails internos e de teste | flag `is_internal_email` e exclusão na base |
| carts | telefone nulo, truncado ou em formatos diferentes | só dígitos, remoção do DDI, validade por tamanho |
| carts | forma de pagamento escrita de várias formas | mapeamento para `credit_card`, `pix`, `boleto` ou `unknown` |
| carts | país escrito de várias formas | mapeamento para código de 2 letras |
| orders | `order_id` duplicado | `ROW_NUMBER` por `order_id` |
| orders | e-mail nulo | recuperado pelo cadastro do cliente (`customer_id`) |
| orders | cupom com caixa ou espaço diferente | normalização (todos os cupons em maiúsculas, sem espaços) |
| orders | valores baixos, acesso gratuito, reembolso | fora do histórico de compras válidas |
| orders | plano mensal sem vínculo de assinatura | cai em "Sem cupom" (limitação documentada no relatório de qualidade) |

## Tabela final do funil (`mart_cart_funnel`)

| Campo | Descrição |
|---|---|
| `cart_id`, `email` | Identificação do carrinho e do lead |
| `cart_created_at`, `cart_month` | Data e mês de criação |
| `cart_product`, `cart_category` | Produto do carrinho |
| `payment_method`, `payment_failure_code`, `abandonment_type` | Forma de pagamento, código de falha e tipo (`falha_de_pagamento` ou `abandono_voluntario`) |
| `traffic_source`, `country` | Origem de tráfego e país |
| `lead_profile` | `cliente_ativo`, `ex_cliente` ou `novo_lead` no momento do abandono |
| `order_id`, `order_ts`, `purchased_product`, `amount` | Compra que converteu o carrinho |
| `coupon_category`, `conversion_channel` | Como a venda foi feita e se foi `assistida` ou `organica` |
| `days_to_convert`, `days_bucket` | Dias entre carrinho e compra, e faixa |
| `is_converted` | Verdadeiro se houve compra em até a janela de dias |
