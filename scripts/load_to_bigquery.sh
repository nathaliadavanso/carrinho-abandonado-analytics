#!/usr/bin/env bash
# Carrega os CSVs ficticios no BigQuery (dataset ecommerce_demo, tabelas raw_*).
# Requer o Google Cloud SDK (comando `bq`) autenticado.
#
# Uso:
#   PROJECT_ID=seu-projeto ./scripts/load_to_bigquery.sh
set -euo pipefail

: "${PROJECT_ID:?Defina PROJECT_ID, ex.: PROJECT_ID=seu-projeto $0}"
DATASET="ecommerce_demo"
RAW_DIR="$(cd "$(dirname "$0")/.." && pwd)/data/raw"

bq --project_id="$PROJECT_ID" show --dataset "${PROJECT_ID}:${DATASET}" >/dev/null 2>&1 \
  || bq --project_id="$PROJECT_ID" mk --dataset "${PROJECT_ID}:${DATASET}"

load() {  # load <tabela> <arquivo.csv> <schema>
  bq --project_id="$PROJECT_ID" load --replace --source_format=CSV --skip_leading_rows=1 \
    "${DATASET}.$1" "${RAW_DIR}/$2" "$3"
}

load raw_customers  customers.csv  customer_id:INT64,email:STRING,created_at:STRING,account_type:STRING,country:STRING
load raw_products   products.csv   product_id:INT64,product_name:STRING,category:STRING,plan_type:STRING,list_price:FLOAT64,target_type:STRING,access_days:INT64
load raw_carts      carts.csv      cart_id:INT64,customer_email:STRING,product_id:INT64,created_at:STRING,status:STRING,phone:STRING,country:STRING,payment_method:STRING,payment_failure_code:STRING,traffic_source:STRING
load raw_orders     orders.csv     order_id:INT64,customer_id:INT64,customer_email:STRING,product_id:INT64,order_ts:STRING,amount:FLOAT64,order_status:STRING,access_grant_type:STRING,customer_type:STRING,coupon_code:STRING,admin_note:STRING,previous_order_id:INT64,access_start:STRING,access_end:STRING
load raw_subscription_payments subscription_payments.csv subscription_payment_id:INT64,order_id:INT64,status:STRING,paid_at:STRING

echo "Tabelas carregadas em ${PROJECT_ID}:${DATASET}. Execute os arquivos de sql/ na ordem (00 a 06)."
