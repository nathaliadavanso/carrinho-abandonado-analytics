"""
Valida as queries de sql/ SEM precisar de BigQuery.

As queries estao em SQL padrao BigQuery. Este script:
  1) carrega os CSVs de data/raw em um DuckDB em memoria (schema ecommerce_demo);
  2) transpila cada arquivo de sql/ de BigQuery para DuckDB com sqlglot;
  3) executa as views na ordem;
  4) compara os resultados com o pipeline de referencia em pandas
     (reports/summary.json) e roda os testes de consistencia (failing_rows = 0).

Limite: DuckDB nao e o BigQuery. A conferencia valida a LOGICA das queries; antes
de publicar no BigQuery, rode as consultas como SELECT e confira os numeros.

Requisitos extras: pip install duckdb sqlglot
Uso: python tests/validate_sql_duckdb.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import duckdb
import sqlglot

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
SQL_DIR = ROOT / "sql"
SUMMARY = ROOT / "reports" / "summary.json"

RAW_TABLES = {
    "raw_customers": ("customers.csv", "customer_id BIGINT, email VARCHAR, created_at VARCHAR, account_type VARCHAR, country VARCHAR"),
    "raw_products": ("products.csv", "product_id BIGINT, product_name VARCHAR, category VARCHAR, plan_type VARCHAR, list_price DOUBLE, target_type VARCHAR, access_days BIGINT"),
    "raw_carts": ("carts.csv", "cart_id BIGINT, customer_email VARCHAR, product_id BIGINT, created_at VARCHAR, status VARCHAR, phone VARCHAR, country VARCHAR, payment_method VARCHAR, payment_failure_code VARCHAR, traffic_source VARCHAR"),
    "raw_orders": ("orders.csv", "order_id BIGINT, customer_id BIGINT, customer_email VARCHAR, product_id BIGINT, order_ts VARCHAR, amount DOUBLE, order_status VARCHAR, access_grant_type VARCHAR, customer_type VARCHAR, coupon_code VARCHAR, admin_note VARCHAR, previous_order_id BIGINT, access_start VARCHAR, access_end VARCHAR"),
    "raw_subscription_payments": ("subscription_payments.csv", "subscription_payment_id BIGINT, order_id BIGINT, status VARCHAR, paid_at VARCHAR"),
}


def load_raw(con: duckdb.DuckDBPyConnection) -> None:
    con.execute("CREATE SCHEMA IF NOT EXISTS ecommerce_demo")
    for table, (csv_name, cols) in RAW_TABLES.items():
        con.execute(f"CREATE OR REPLACE TABLE ecommerce_demo.{table} ({cols})")
        con.execute(f"COPY ecommerce_demo.{table} FROM '{RAW / csv_name}' (HEADER true)")


def run_sql_files(con: duckdb.DuckDBPyConnection) -> dict[str, list[tuple]]:
    """Executa os arquivos em ordem. Retorna os resultados dos SELECT soltos (testes)."""
    results: dict[str, list[tuple]] = {}
    for path in sorted(SQL_DIR.glob("0*.sql")):
        for stmt in sqlglot.parse(path.read_text(encoding="utf-8"), read="bigquery"):
            if stmt is None:
                continue
            duck_sql = stmt.sql(dialect="duckdb")
            try:
                con.execute(duck_sql)
            except Exception as exc:  # mostra o SQL transpilado que falhou
                print(f"ERRO em {path.name}:\n{duck_sql[:1500]}\n--> {exc}")
                raise
            if not duck_sql.upper().startswith("CREATE"):
                results[path.name] = con.fetchall()
    return results


def close(a, b, tol=0.01) -> bool:
    return a == b if a is None or b is None else abs(float(a) - float(b)) <= tol


def main() -> int:
    ref = json.loads(SUMMARY.read_text(encoding="utf-8"))
    con = duckdb.connect()
    load_raw(con)
    test_results = run_sql_files(con)
    ok = True

    def check(label: str, sql_value, ref_value) -> None:
        nonlocal ok
        good = close(sql_value, ref_value)
        ok &= good
        print(f"[{'OK' if good else 'DIVERGE'}] {label}: sql={sql_value} referencia={ref_value}")

    # 1) resumo das regras de dedup
    rows = {r[0]: r for r in con.execute(
        "SELECT rule_name, carts, conversions, distinct_orders, revenue FROM ecommerce_demo.mart_dedup_rule_summary").fetchall()}
    for r in ref["regras_dedup"]:
        sql_row = rows[r["rule_name"]]
        for i, k in enumerate(["carts", "conversions", "distinct_orders", "revenue"], start=1):
            check(f"{r['rule_name'][:1]} {k}", sql_row[i], r[k])

    # 2) decomposicao
    dec = dict(con.execute("SELECT metric, value FROM ecommerce_demo.mart_dedup_rule_decomposition").fetchall())
    for (sql_metric, sql_val), (ref_metric, ref_val) in zip(sorted(dec.items()), sorted(ref["decomposicao"].items())):
        check(f"decomposicao {sql_metric[:2]}", sql_val, ref_val)

    # 3) KPIs
    ov = con.execute("SELECT carts, conversions, revenue, avg_days_to_convert, share_assisted_sales "
                     "FROM ecommerce_demo.mart_kpi_overview").fetchone()
    for label, v, k in zip(["carts", "conversions", "revenue", "avg_days", "share_assistida"], ov,
                           ["carts", "conversions", "revenue", "avg_days_to_convert", "share_assisted_sales"]):
        check(f"overview {label}", v, ref["overview"][k])
    for r in ref["por_perfil"]:
        v = con.execute("SELECT carts, conversions, revenue FROM ecommerce_demo.mart_kpi_by_profile WHERE lead_profile = ?",
                        [r["lead_profile"]]).fetchone()
        for label, val, k in zip(["carts", "conversions", "revenue"], v, ["carts", "conversions", "revenue"]):
            check(f"perfil {r['lead_profile']} {label}", val, r[k])
    for r in ref["por_cupom"]:
        v = con.execute("SELECT conversions, revenue FROM ecommerce_demo.mart_kpi_by_coupon "
                        "WHERE conversion_channel = ? AND coupon_category = ?",
                        [r["conversion_channel"], r["coupon_category"]]).fetchone()
        check(f"cupom {r['coupon_category']} conversions", v[0], r["conversions"])

    # 4) relatorio de qualidade
    dq = dict(con.execute("SELECT metric, value FROM ecommerce_demo.mart_data_quality_report").fetchall())
    for k, v in ref["qualidade_de_dados"].items():
        check(f"qualidade {k[:55]}", dq.get(k), v)

    # 5) testes de consistencia (ultimo SELECT solto do arquivo 06)
    print("\nTestes de consistencia (failing_rows deve ser 0):")
    for name, failing in test_results.get("06_qualidade_e_testes.sql", []):
        good = failing == 0
        ok &= good
        print(f"[{'OK' if good else 'FALHOU'}] {name}: {failing}")

    print("\nRESULTADO:", "tudo consistente" if ok else "HA DIVERGENCIAS")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
