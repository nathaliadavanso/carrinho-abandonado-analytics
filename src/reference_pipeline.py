"""
Pipeline de referencia em pandas.

Reimplementa, de forma independente, a mesma logica das queries em sql/. Serve para:
  1) reproduzir o projeto sem BigQuery;
  2) gerar os numeros usados no README (todos vindos dos dados ficticios);
  3) conferir as queries SQL (ver tests/validate_sql_duckdb.py).

Uso:
    python src/reference_pipeline.py
Saida:
    data/processed/*.csv e reports/summary.json
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
REPORTS = ROOT / "reports"

REF_DATE = pd.Timestamp("2025-03-31")   # igual a sql/00_parametros.sql
WINDOW_DAYS = 45                         # igual a sql/00_parametros.sql
WINDOW_START = REF_DATE - pd.Timedelta(days=WINDOW_DAYS)
INTERNAL_RE = re.compile(r"@(empresa-demo|parceiro-demo)\.com$")


# --------------------------------------------------------------------------
# Staging (limpeza)
# --------------------------------------------------------------------------
def norm_country(s: pd.Series) -> pd.Series:
    u = s.fillna("").str.strip().str.upper()
    return np.select(
        [u.isin(["BR", "BRA", "BRASIL"]), u.isin(["PT", "PTA", "PORTUGAL"]), u.isin(["US", "USA"])],
        ["BR", "PT", "US"], default="OUTRO",
    )


def stage_customers(raw: pd.DataFrame) -> pd.DataFrame:
    df = raw.copy()
    df["email"] = df["email"].str.strip().str.lower()
    df["country"] = norm_country(df["country"])
    return df[["customer_id", "email", "account_type", "country"]]


def stage_carts(raw: pd.DataFrame) -> pd.DataFrame:
    df = raw.copy()
    df["email"] = df["customer_email"].str.strip().str.lower().replace("", np.nan)
    df["created_at"] = pd.to_datetime(df["created_at"])
    df["status"] = df["status"].str.strip().str.upper()
    digits = df["phone"].fillna("").astype(str).str.replace(r"[^0-9]", "", regex=True)
    strip55 = digits.str.len().isin([12, 13]) & digits.str.startswith("55")
    df["phone_digits"] = np.where(strip55, digits.str[2:], digits)
    df["has_valid_phone"] = df["phone_digits"].str.len().between(10, 11)
    df["country"] = norm_country(df["country"])
    pm = df["payment_method"].fillna("").str.strip().str.lower()
    df["payment_method"] = np.select(
        [pm.isin(["credit_card", "credit card", "cartao_credito", "cartao"]), pm == "pix", pm == "boleto"],
        ["credit_card", "pix", "boleto"], default="unknown",
    )
    df["payment_failure_code"] = df["payment_failure_code"].astype("string").str.strip().replace("", pd.NA)
    df["traffic_source"] = df["traffic_source"].fillna("").str.strip().replace("", "unknown")
    df["is_internal_email"] = df["email"].fillna("").map(lambda e: bool(INTERNAL_RE.search(e)))
    df = df.sort_values(["cart_id", "has_valid_phone", "phone_digits"], ascending=[True, False, True])
    return df.drop_duplicates("cart_id", keep="first")


def stage_orders(raw: pd.DataFrame, customers: pd.DataFrame) -> pd.DataFrame:
    df = raw.sort_values(["order_id", "order_ts"]).drop_duplicates("order_id", keep="first").copy()
    df = df.merge(customers[["customer_id", "email"]].rename(columns={"email": "cust_email"}),
                  on="customer_id", how="left")
    mail = df["customer_email"].str.strip().str.lower().replace("", np.nan)
    df["email"] = mail.fillna(df["cust_email"])
    df["order_ts"] = pd.to_datetime(df["order_ts"])
    df["access_start"] = pd.to_datetime(df["access_start"])
    df["access_end"] = pd.to_datetime(df["access_end"])
    df["order_status"] = df["order_status"].str.strip().str.upper()
    df["access_grant_type"] = df["access_grant_type"].str.strip().str.upper()
    df["customer_type"] = df["customer_type"].str.strip().str.lower()

    def norm_coupon(c):
        if pd.isna(c) or str(c).strip() == "":
            return None
        c = str(c).strip()
        return c.upper()

    df["coupon_code"] = df["coupon_code"].map(norm_coupon)
    df["admin_note"] = df["admin_note"].map(lambda n: None if pd.isna(n) or str(n).strip() == "" else str(n).strip())
    return df


# --------------------------------------------------------------------------
# Historico de pedidos validos + classificacao de origem da venda
# --------------------------------------------------------------------------
def build_order_history(orders: pd.DataFrame, products: pd.DataFrame, paid_sub_orders: set) -> pd.DataFrame:
    df = orders.merge(products, on="product_id", how="inner")
    df = df[
        df["email"].notna()
        & (df["order_status"] == "PAID")
        & (df["access_grant_type"] == "PAID")
        & (df["amount"] > 20)
        & (df["customer_type"] == "individual")
        & (df["target_type"] == "B2C")
    ].copy()

    manual_re = re.compile(r"(cadastro|renovacao) manual")

    def classify(r) -> str:
        # pd.isna cobre None e NaN (o pandas 3 devolve NaN onde o 2 devolvia None)
        note = "" if pd.isna(r["admin_note"]) else str(r["admin_note"]).lower()
        c = None if pd.isna(r["coupon_code"]) else r["coupon_code"]
        has_prev = pd.notna(r["previous_order_id"])
        if r["order_id"] in paid_sub_orders:
            return "Assistida: assinatura mensal"
        if c is not None and c.startswith("VEND-") and "convenio corporativo" in note:
            return "Convênio corporativo"
        if c is not None and c.startswith("VEND-"):
            return "Assistida: desconto negociado"
        if c is None and manual_re.search(note) and not has_prev:
            return "Assistida: cadastro manual"
        if c is None and manual_re.search(note) and has_prev:
            return "Renovação manual"
        if c is None:
            return "Sem cupom"
        return "Cupom de campanha"

    df["coupon_category"] = df.apply(classify, axis=1)
    df["conversion_channel"] = np.where(
        df["coupon_category"].str.startswith("Assistida:"),
        "assistida", "organica",
    )
    return df[["order_id", "email", "order_ts", "access_start", "access_end", "amount", "product_name",
               "coupon_category", "conversion_channel"]]


# --------------------------------------------------------------------------
# Base de carrinhos
# --------------------------------------------------------------------------
def build_cart_base(carts: pd.DataFrame, products: pd.DataFrame, customers: pd.DataFrame,
                    history: pd.DataFrame) -> pd.DataFrame:
    c = carts.merge(products[["product_id", "product_name", "category", "target_type"]], on="product_id")
    c = c.merge(customers[["email", "account_type"]].drop_duplicates("email"), on="email", how="left")
    c["account_type"] = c["account_type"].fillna("individual")
    cart_date = c["created_at"].dt.normalize()
    c = c[
        (c["status"] != "APPROVED")
        & cart_date.between(WINDOW_START, REF_DATE)
        & c["email"].notna()
        & ~c["is_internal_email"]
        & c["has_valid_phone"]
        & (c["target_type"] == "B2C")
        & (c["category"] != "Vale-presente")
        & (c["account_type"] == "individual")
    ].copy()

    # perfil no momento do abandono
    pair = c[["cart_id", "email", "created_at"]].merge(
        history[["email", "order_ts", "access_start", "access_end"]], on="email", how="left")
    pair["active"] = (pair["access_start"] <= pair["created_at"]) & (pair["created_at"] <= pair["access_end"])
    pair["prior"] = pair["order_ts"] < pair["created_at"]
    prof = pair.groupby("cart_id")[["active", "prior"]].any()
    c = c.merge(prof, left_on="cart_id", right_index=True, how="left")
    c["lead_profile"] = np.select([c["active"], c["prior"]], ["cliente_ativo", "ex_cliente"], default="novo_lead")

    # primeira compra depois do carrinho
    after = c[["cart_id", "email", "created_at"]].merge(history, on="email")
    after = after[after["order_ts"] > after["created_at"]]
    first = (after.sort_values(["cart_id", "order_ts", "order_id"])
                  .drop_duplicates("cart_id", keep="first")
                  .rename(columns={"product_name": "purchased_product"})
                  [["cart_id", "order_id", "order_ts", "purchased_product", "amount", "coupon_category",
                    "conversion_channel"]])
    c = c.merge(first, on="cart_id", how="left", suffixes=("", "_h"))
    c["days_to_convert"] = (c["order_ts"].dt.normalize() - c["created_at"].dt.normalize()).dt.days
    c["is_converted"] = c["order_id"].notna() & (c["days_to_convert"] <= WINDOW_DAYS)
    c["cart_month"] = c["created_at"].dt.strftime("%Y-%m")
    c["abandonment_type"] = np.where(c["payment_failure_code"].isna(), "abandono_voluntario", "falha_de_pagamento")

    c = c.sort_values(["email", "cart_month", "created_at", "cart_id"], ascending=[True, True, False, False])
    c["rank_rule_a"] = c.groupby(["email", "cart_month"]).cumcount() + 1
    c = c.sort_values(["email", "created_at", "cart_id"])
    c["rank_rule_b"] = c.groupby("email").cumcount() + 1
    return c.sort_values("cart_id")


def days_bucket(d: float, converted: bool) -> str | None:
    if not converted:
        return None
    return "0-1 dia" if d <= 1 else "2-7 dias" if d <= 7 else "8-14 dias" if d <= 14 else "15-30 dias" if d <= 30 else "31+ dias"


# --------------------------------------------------------------------------
# Metricas
# --------------------------------------------------------------------------
def rate(n, d):
    return float(n) / float(d) if d else None


def kpi_group(df: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    g = df.groupby(by, dropna=False)
    out = g.agg(carts=("cart_id", "size"), conversions=("is_converted", "sum")).reset_index()
    rev = df.assign(_r=np.where(df["is_converted"], df["amount"], 0.0)).groupby(by, dropna=False)["_r"].sum().reset_index()
    out = out.merge(rev, on=by).rename(columns={"_r": "revenue"})
    out["conversion_rate"] = out["conversions"] / out["carts"]
    out["avg_ticket"] = np.where(out["conversions"] > 0, out["revenue"] / out["conversions"].replace(0, np.nan), np.nan)
    return out


def main() -> None:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)

    raw_c = pd.read_csv(RAW / "carts.csv")
    raw_o = pd.read_csv(RAW / "orders.csv")
    raw_cu = pd.read_csv(RAW / "customers.csv")
    raw_p = pd.read_csv(RAW / "products.csv")
    raw_s = pd.read_csv(RAW / "subscription_payments.csv")

    customers = stage_customers(raw_cu)
    carts = stage_carts(raw_c)
    orders = stage_orders(raw_o, customers)
    products = raw_p.copy()
    paid_sub = set(raw_s.loc[raw_s["status"].str.strip().str.upper() == "PAID", "order_id"])

    history = build_order_history(orders, products, paid_sub)
    base = build_cart_base(carts, products, customers, history)

    rule_a = base[base["rank_rule_a"] == 1]
    rule_b = base[base["rank_rule_b"] == 1].copy()
    rule_b["days_bucket"] = [days_bucket(d, c) for d, c in zip(rule_b["days_to_convert"], rule_b["is_converted"])]

    # ---- comparacao de regras ----
    def summ(df, name):
        conv = df[df["is_converted"]]
        return {"rule_name": name, "carts": int(len(df)), "conversions": int(len(conv)),
                "distinct_orders": int(conv["order_id"].nunique()), "revenue": round(float(conv["amount"].sum()), 2)}

    summary_rules = [summ(rule_a, "A - 1 por e-mail por mes (mais recente)"),
                     summ(rule_b, "B - 1 por e-mail na janela (mais antigo)")]

    conv_a = rule_a[rule_a["is_converted"]]
    conv_b = rule_b[rule_b["is_converted"]]
    only_b = conv_b[~conv_b["order_id"].isin(conv_a["order_id"])]
    only_a = conv_a[~conv_a["order_id"].isin(conv_b["order_id"])]
    all_carts = base[["email", "cart_month", "created_at"]]
    merged = only_b[["email", "cart_month", "order_ts"]].merge(all_carts, on=["email", "cart_month"])
    same_month_after = merged[merged["created_at"] > merged["order_ts"]][["email", "cart_month", "order_ts"]].drop_duplicates()

    decomposition = {
        "1_vendas_contadas_mais_de_uma_vez_na_regra_A": int(len(conv_a) - conv_a["order_id"].nunique()),
        "2_vendas_que_so_aparecem_na_regra_B": int(len(only_b)),
        "3_destas_com_outro_carrinho_no_mesmo_mes_apos_a_compra": int(len(same_month_after)),
        "4_vendas_que_so_aparecem_na_regra_A": int(len(only_a)),
    }

    # ---- KPIs (regra B) ----
    conv = rule_b[rule_b["is_converted"]]
    overview = {
        "carts": int(len(rule_b)),
        "conversions": int(len(conv)),
        "conversion_rate": rate(len(conv), len(rule_b)),
        "revenue": round(float(conv["amount"].sum()), 2),
        "avg_ticket": round(float(conv["amount"].mean()), 2),
        "avg_days_to_convert": round(float(conv["days_to_convert"].mean()), 2),
        "median_days_to_convert": float(conv["days_to_convert"].median()),
        "share_assisted_sales": rate((conv["conversion_channel"] == "assistida").sum(), len(conv)),
    }
    by_profile = kpi_group(rule_b, ["lead_profile"])
    by_abandon = kpi_group(rule_b, ["abandonment_type"]).rename(columns={"conversion_rate": "recovery_rate"})
    by_failure = kpi_group(rule_b[rule_b["payment_failure_code"].notna()], ["payment_failure_code"]).rename(
        columns={"conversion_rate": "recovery_rate"})
    by_method = kpi_group(rule_b, ["payment_method"])
    by_traffic = kpi_group(rule_b, ["traffic_source"])
    by_month = kpi_group(rule_b, ["cart_month"])
    by_coupon = (conv.groupby(["conversion_channel", "coupon_category"])
                     .agg(conversions=("order_id", "size"), revenue=("amount", "sum"),
                          avg_ticket=("amount", "mean")).reset_index())
    by_bucket = (conv.groupby("days_bucket").agg(conversions=("order_id", "size"), revenue=("amount", "sum"))
                     .reset_index())

    # ---- qualidade de dados ----
    raw_carts_n = len(raw_c)
    dq = {
        "carrinhos: linhas brutas": raw_carts_n,
        "carrinhos: linhas duplicadas removidas": raw_carts_n - len(carts),
        "carrinhos: e-mail nulo": int(carts["email"].isna().sum()),
        "carrinhos: e-mail com maiuscula ou espaco (normalizado)": int(
            (raw_c["customer_email"].notna() & (raw_c["customer_email"] != raw_c["customer_email"].str.strip().str.lower())).sum()),
        "carrinhos: e-mail interno ou de teste": int(carts["is_internal_email"].sum()),
        "carrinhos: telefone nulo ou invalido": int((~carts["has_valid_phone"]).sum()),
        "carrinhos: forma de pagamento escrita fora do padrao (normalizada)": int(
            (raw_c["payment_method"].notna() & ~raw_c["payment_method"].isin(["credit_card", "pix", "boleto"])).sum()),
        "carrinhos: forma de pagamento nula": int((carts["payment_method"] == "unknown").sum()),
        "pedidos: linhas duplicadas removidas": len(raw_o) - len(orders),
        "pedidos: e-mail nulo recuperado pelo cadastro do cliente": int(
            raw_o.merge(orders[["order_id", "email"]], on="order_id").pipe(
                lambda d: (d["customer_email"].isna() & d["email"].notna()).sum())),
        "pedidos: valor ate 20, incluindo acessos gratuitos (fora da analise)": int((orders["amount"] <= 20).sum()),
        "pedidos: nao pagos ou reembolsados (fora da analise)": int((orders["order_status"] != "PAID").sum()),
    }
    monthly_ids = set(products.loc[products["plan_type"] == "subscription_monthly", "product_id"])
    om = orders[orders["product_id"].isin(monthly_ids)]
    dq["pedidos: plano mensal sem vinculo de assinatura (cai em \"Sem cupom\")"] = int((~om["order_id"].isin(paid_sub)).sum())

    # ---- saidas ----
    rule_b.drop(columns=["active", "prior", "rank_rule_a", "rank_rule_b"], errors="ignore").to_csv(
        PROCESSED / "mart_cart_funnel.csv", index=False)
    for name, df in [("kpi_by_profile", by_profile), ("kpi_by_abandonment", by_abandon),
                     ("kpi_by_failure_code", by_failure), ("kpi_by_payment_method", by_method),
                     ("kpi_by_traffic_source", by_traffic), ("kpi_by_cart_month", by_month),
                     ("kpi_by_coupon", by_coupon), ("kpi_time_to_convert", by_bucket)]:
        df.to_csv(PROCESSED / f"{name}.csv", index=False)

    def records(df):
        return json.loads(df.to_json(orient="records"))

    summary = {
        "parametros": {"ref_date": str(REF_DATE.date()), "window_days": WINDOW_DAYS},
        "regras_dedup": summary_rules,
        "decomposicao": decomposition,
        "overview": overview,
        "por_perfil": records(by_profile),
        "por_abandono": records(by_abandon),
        "por_codigo_de_falha": records(by_failure),
        "por_forma_de_pagamento": records(by_method),
        "por_origem_de_trafego": records(by_traffic),
        "por_mes_do_carrinho": records(by_month),
        "por_cupom": records(by_coupon),
        "tempo_ate_converter": records(by_bucket),
        "qualidade_de_dados": dq,
    }
    (REPORTS / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: summary[k] for k in ["regras_dedup", "decomposicao", "overview"]},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
