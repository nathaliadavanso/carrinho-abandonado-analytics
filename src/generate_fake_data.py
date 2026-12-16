"""
Gerador de dados FICTICIOS para o projeto de funil de carrinho abandonado.

Tudo aqui e inventado: empresa, produtos, clientes, cupons e valores. A estrutura
logica imita um e-commerce de cursos online: um cliente pode ter varios carrinhos,
a venda e ligada a um carrinho, existem perfis de cliente (novo, ativo, ex-cliente)
e vendas feitas com apoio do time comercial (cupons de vendedor, cadastro manual).

Problemas de qualidade de dados sao injetados DE PROPOSITO (ver bloco no final)
para que o tratamento possa ser demonstrado nas queries de staging.

Seed fixa: a mesma execucao gera sempre os mesmos arquivos.

Uso:
    python src/generate_fake_data.py
Saida:
    data/raw/customers.csv, products.csv, carts.csv, orders.csv,
    subscription_payments.csv
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd

# --------------------------------------------------------------------------
# Parametros do cenario
# --------------------------------------------------------------------------
SEED = 11
N_CUSTOMERS = 30_500
REF_DATE = pd.Timestamp("2025-03-31 23:59:59")     # "hoje" do cenario ficticio
CARTS_START = pd.Timestamp("2025-01-01 00:00:00")  # inicio do periodo com carrinhos
OUT_DIR = Path(__file__).resolve().parents[1] / "data" / "raw"

rng = np.random.default_rng(SEED)

# --------------------------------------------------------------------------
# Catalogo de produtos (fictício)
# --------------------------------------------------------------------------
PRODUCTS = pd.DataFrame(
    [
        (1, "Plano Basico Anual", "Assinatura", "subscription_annual", 480.0, "B2C", 365),
        (2, "Plano Intermediario Anual", "Assinatura", "subscription_annual", 780.0, "B2C", 365),
        (3, "Plano Premium Anual", "Assinatura", "subscription_annual", 1290.0, "B2C", 365),
        (4, "Plano Premium Bienal", "Assinatura", "subscription_biennial", 2190.0, "B2C", 730),
        (5, "Plano Mensal", "Assinatura", "subscription_monthly", 89.0, "B2C", 30),
        (6, "Curso Avulso Python para Dados", "Curso", "single_course", 280.0, "B2C", 365),
        (7, "Curso Avulso UX Essencial", "Curso", "single_course", 240.0, "B2C", 365),
        (8, "Curso Avulso Marketing Digital", "Curso", "single_course", 260.0, "B2C", 365),
        (9, "Curso Avulso Ingles Profissional", "Curso", "single_course", 320.0, "B2C", 365),
        (10, "Bootcamp Fim de Semana", "Bootcamp", "bootcamp", 690.0, "B2C", 90),
        (11, "E-book Introdutorio", "Material digital", "digital_good", 15.0, "B2C", 365),
        (12, "Licenca Corporativa 10 usuarios", "Corporativo", "corporate_license", 4800.0, "B2B", 365),
        (13, "Vale-presente", "Vale-presente", "gift_card", 200.0, "B2C", 365),
    ],
    columns=["product_id", "product_name", "category", "plan_type", "list_price", "target_type", "access_days"],
)
PROD = PRODUCTS.set_index("product_id").to_dict("index")
CART_PRODUCT_IDS = PRODUCTS["product_id"].to_numpy()
CART_PRODUCT_P = np.array([.18, .14, .09, .03, .12, .08, .07, .07, .06, .07, .03, .02, .04])

TRAFFIC = ["organic_search", "paid_search", "paid_social", "email", "direct", "referral"]
TRAFFIC_P = [.28, .20, .18, .14, .14, .06]
TRAFFIC_MULT = {"organic_search": 1.0, "paid_search": 0.95, "paid_social": 0.75,
                "email": 1.35, "direct": 1.10, "referral": 1.0}

CAMPAIGN_COUPONS = ["BLACKWEEK", "BOASVINDAS10", "CURSO15", "VIP20", "VOLTA25"]
DOMAINS = ["mailbox.example", "inbox.example", "webmail.example", "correio.example"]
INTERNAL_DOMAIN = "empresa-demo.com"


# --------------------------------------------------------------------------
# Utilitarios
# --------------------------------------------------------------------------
def rand_ts(start: pd.Timestamp, end: pd.Timestamp) -> pd.Timestamp:
    span = (end - start).total_seconds()
    return start + pd.Timedelta(seconds=float(rng.uniform(0, max(span, 1))))


def fmt(ts: pd.Timestamp) -> str:
    return ts.strftime("%Y-%m-%d %H:%M:%S")


def fake_phone() -> str:
    ddd = int(rng.choice([11, 19, 21, 31, 41, 51, 61, 71, 81, 85]))
    num = int(rng.integers(900_000_000, 999_999_999))
    return f"{ddd}{num}"


def phone_variant(phone: str) -> str | None:
    """Mesmo telefone, formatos diferentes + nulos e numeros invalidos (qualidade)."""
    r = rng.random()
    if r < 0.08:
        return None
    if r < 0.10:
        return phone[:6]  # numero truncado/invalido
    f = int(rng.integers(0, 4))
    if f == 0:
        return f"+55 {phone[:2]} {phone[2:7]}-{phone[7:]}"
    if f == 1:
        return f"({phone[:2]}) {phone[2:7]}-{phone[7:]}"
    if f == 2:
        return f"55{phone}"
    return phone


def email_variant(email: str) -> str | None:
    r = rng.random()
    if r < 0.004:
        return None
    if r < 0.039:
        k = int(rng.integers(0, 3))
        return [email.upper(), f" {email}", f"{email} "][k]
    return email


# --------------------------------------------------------------------------
# Clientes
# --------------------------------------------------------------------------
ids = np.arange(1, N_CUSTOMERS + 1)
customers = pd.DataFrame(
    {
        "customer_id": ids,
        "email": [f"cliente{i:05d}@{DOMAINS[int(rng.integers(0, 4))]}" for i in ids],
        "created_at": [fmt(rand_ts(pd.Timestamp("2022-06-01"), REF_DATE)) for _ in ids],
        "account_type": rng.choice(["individual", "corporate_member"], size=N_CUSTOMERS, p=[.97, .03]),
        "country": rng.choice(["BR", "PT", "US"], size=N_CUSTOMERS, p=[.93, .04, .03]),
    }
)
segment = rng.choice(["new", "former", "active"], size=N_CUSTOMERS, p=[.50, .28, .22])
customers["_segment"] = segment
phones = {int(i): fake_phone() for i in ids}

# --------------------------------------------------------------------------
# Pedidos, assinaturas mensais e carrinhos
# --------------------------------------------------------------------------
orders: list[dict] = []
sub_payments: list[dict] = []
carts: list[dict] = []
cust_orders: dict[int, list[tuple[int, pd.Timestamp]]] = {}
_order_seq = [500_000]


def draw_coupon_type(has_prev: bool) -> str:
    types = ["none", "campaign", "custom_link", "partner_link", "manual_registration", "manual_renewal"]
    p = np.array([.55, .30, .06, .02, .04, .03])
    t = rng.choice(types, p=p / p.sum())
    if t == "manual_renewal" and not has_prev:
        t = "none"
    return str(t)


def new_order(cust: dict, product_id: int, ts: pd.Timestamp, forced_type: str | None = None) -> dict:
    _order_seq[0] += 1
    oid = _order_seq[0]
    cid = int(cust["customer_id"])
    prod = PROD[product_id]
    prior = cust_orders.get(cid, [])
    prev_id = max(prior, key=lambda x: x[1])[0] if prior else None

    ctype = forced_type or ("none" if product_id == 5 else draw_coupon_type(prev_id is not None))
    coupon, note, disc = None, None, 0.0
    if ctype == "campaign":
        coupon = str(rng.choice(CAMPAIGN_COUPONS))
        disc = float(rng.uniform(.10, .25))
    elif ctype in ("custom_link", "partner_link"):
        coupon = "VEND-" + hashlib.sha256(f"{SEED}-{oid}".encode()).hexdigest()[:8].upper()  # cupom gerado pelo vendedor
        disc = float(rng.uniform(.15, .40))
        if ctype == "partner_link":
            note = "Convenio corporativo com empresa parceira"
    elif ctype == "manual_registration":
        note = f"Cadastro manual feito pelo comercial (vendedor {int(rng.integers(1, 8)):02d})"
        disc = float(rng.uniform(0, .30))
    elif ctype == "manual_renewal":
        note = f"Renovacao manual feita pelo comercial (vendedor {int(rng.integers(1, 8)):02d})"
        disc = 0.20
    if note is None and rng.random() < 0.03:
        note = f"Ajuste de dados cadastrais (vendedor {int(rng.integers(1, 8)):02d})"  # ruido proposital

    grant = str(rng.choice(["PAID", "FREE_TRIAL", "COMPLIMENTARY"], p=[.96, .02, .02]))
    status = str(rng.choice(["PAID", "REFUNDED", "CANCELLED"], p=[.955, .04, .005]))
    amount = round(prod["list_price"] * (1 - disc), 2) if grant == "PAID" else 0.0
    if coupon is not None and rng.random() < 0.03:
        coupon = coupon.lower() if rng.random() < .5 else f"{coupon} "  # variacao de texto

    row = {
        "order_id": oid,
        "customer_id": cid,
        "customer_email": email_variant(cust["email"]),
        "product_id": product_id,
        "order_ts": fmt(ts),
        "amount": amount,
        "order_status": status,
        "access_grant_type": grant,
        "customer_type": "company" if prod["target_type"] == "B2B" else str(rng.choice(["individual", "company"], p=[.99, .01])),
        "coupon_code": coupon,
        "admin_note": note,
        "previous_order_id": prev_id if ctype == "manual_renewal" or (prev_id and rng.random() < .15) else None,
        "access_start": fmt(ts),
        "access_end": fmt(ts + pd.Timedelta(days=int(prod["access_days"]))),
    }
    orders.append(row)
    cust_orders.setdefault(cid, []).append((oid, ts))
    if product_id == 5 and rng.random() < 0.94:  # 6% dos mensais sem vinculo (lacuna proposital)
        sub_payments.append({"subscription_payment_id": len(sub_payments) + 1,
                             "order_id": oid, "status": "PAID", "paid_at": fmt(ts)})
    return row


def add_cart(cust: dict, product_id: int, ts: pd.Timestamp, status: str, traffic: str,
             failure: str | None, method: str) -> None:
    carts.append({
        "_customer_id": int(cust["customer_id"]),
        "_clean_email": cust["email"],
        "product_id": product_id,
        "created_at": ts,
        "status": status,
        "phone": phones[int(cust["customer_id"])],
        "country": cust["country"],
        "payment_method": method,
        "payment_failure_code": failure,
        "traffic_source": traffic,
    })


def draw_method_and_failure(abandoned: bool) -> tuple[str, str | None]:
    method = str(rng.choice(["credit_card", "pix", "boleto"], p=[.55, .30, .15]))
    failure = None
    if abandoned:
        pf = {"credit_card": .26, "pix": .10, "boleto": .04}[method]
        if rng.random() < pf:
            codes = {
                "credit_card": ["insufficient_funds", "card_declined", "issuer_unavailable",
                                "invalid_card", "fraud_suspect", "generic_error"],
                "pix": ["pix_expired"],
                "boleto": ["boleto_expired"],
            }[method]
            failure = str(rng.choice(codes))
    return method, failure


# ---- historico de compras (define o perfil do cliente no inicio do periodo) ----
for _, c in customers.iterrows():
    cust = c.to_dict()
    cid = int(cust["customer_id"])
    seg = cust["_segment"]
    if seg == "former":
        pid = int(rng.choice([1, 2, 3, 5, 6, 7, 8, 9, 10, 11], p=[.18, .16, .10, .12, .10, .08, .08, .08, .06, .04]))
        dur = int(PROD[pid]["access_days"])
        latest = min(pd.Timestamp("2024-10-01"), pd.Timestamp("2024-12-30") - pd.Timedelta(days=dur))
        new_order(cust, pid, rand_ts(pd.Timestamp("2023-01-10"), latest))
    elif seg == "active":
        pid = int(rng.choice([1, 2, 3, 4], p=[.35, .35, .22, .08]))
        new_order(cust, pid, rand_ts(pd.Timestamp("2024-04-15"), pd.Timestamp("2025-01-10")))

# ---- simulacao de carrinhos e conversoes no periodo ----
P_HAS_CARTS = {"new": .40, "former": .30, "active": .18}
P_CONVERT = {"new": .20, "former": .30, "active": .13}
GAP_BUCKETS = [(0.02, 1.0), (1.0, 7.0), (7.0, 20.0), (20.0, 45.0)]
GAP_P = [.40, .30, .18, .12]
TS_END = REF_DATE - pd.Timedelta(hours=1)

for _, c in customers.iterrows():
    cust = c.to_dict()
    cid = int(cust["customer_id"])
    seg = cust["_segment"]

    if rng.random() >= P_HAS_CARTS[seg]:
        # compra organica sem carrinho abandonado (so existe carrinho APPROVED)
        if seg == "new" and rng.random() < .05:
            pid = int(rng.choice(CART_PRODUCT_IDS, p=CART_PRODUCT_P))
            ts = rand_ts(CARTS_START, TS_END)
            new_order(cust, pid, ts)
            add_cart(cust, pid, ts - pd.Timedelta(minutes=int(rng.integers(1, 15))), "APPROVED",
                     str(rng.choice(TRAFFIC, p=TRAFFIC_P)), None, "credit_card")
        continue

    n_carts = int(rng.choice([1, 2, 3, 4], p=[.70, .21, .07, .02]))
    traffic = str(rng.choice(TRAFFIC, p=TRAFFIC_P))
    first_pid = int(rng.choice(CART_PRODUCT_IDS, p=CART_PRODUCT_P))
    t1 = rand_ts(CARTS_START, TS_END - pd.Timedelta(hours=2))
    method, failure = draw_method_and_failure(True)

    p_conv = P_CONVERT[seg] * TRAFFIC_MULT[traffic] * (1.35 if failure else 1.0)
    p_conv *= 0.55 if PROD[first_pid]["plan_type"] == "subscription_biennial" else 1.0
    converts = rng.random() < min(p_conv, .9)

    purchase_ts = None
    if converts:
        lo, hi = GAP_BUCKETS[int(rng.choice(4, p=GAP_P))]
        cand = t1 + pd.Timedelta(days=float(rng.uniform(lo, hi)))
        if cand <= TS_END:
            purchase_ts = cand

    add_cart(cust, first_pid, t1, "ABANDONED", traffic, failure, method)

    extra_ts: list[pd.Timestamp] = []
    for _ in range(n_carts - 1):
        if purchase_ts is not None:
            span_days = (purchase_ts - t1).total_seconds() / 86400
            if span_days > 0.3 and rng.random() < .45:        # carrinho entre o 1o e a compra
                extra_ts.append(rand_ts(t1 + pd.Timedelta(minutes=5), purchase_ts - pd.Timedelta(minutes=5)))
            elif purchase_ts + pd.Timedelta(hours=3) < TS_END:  # carrinho depois da compra
                extra_ts.append(rand_ts(purchase_ts + pd.Timedelta(hours=1), TS_END))
        else:
            cand = t1 + pd.Timedelta(days=float(rng.exponential(12)))
            if cand < TS_END:
                extra_ts.append(cand)
    for ts in extra_ts:
        pid = first_pid if rng.random() < .30 else int(rng.choice(CART_PRODUCT_IDS, p=CART_PRODUCT_P))
        m2, f2 = draw_method_and_failure(True)
        add_cart(cust, pid, ts, "ABANDONED", traffic, f2, m2)

    if purchase_ts is not None:
        buy_pid = first_pid if rng.random() < .75 else int(rng.choice(CART_PRODUCT_IDS, p=CART_PRODUCT_P))
        new_order(cust, buy_pid, purchase_ts)
        add_cart(cust, buy_pid, purchase_ts - pd.Timedelta(minutes=int(rng.integers(1, 15))), "APPROVED",
                 traffic, None, method)

# alguns pedidos B2B (licenca corporativa) para testar o filtro de alvo
for cid in rng.choice(customers["customer_id"].to_numpy(), size=60, replace=False):
    cust = customers.loc[customers["customer_id"] == cid].iloc[0].to_dict()
    new_order(cust, 12, rand_ts(pd.Timestamp("2024-06-01"), TS_END), forced_type="none")

# --------------------------------------------------------------------------
# Montagem dos DataFrames e injecao de problemas de qualidade
# --------------------------------------------------------------------------
carts_df = pd.DataFrame(carts).sort_values("created_at").reset_index(drop=True)
carts_df.insert(0, "cart_id", np.arange(100_001, 100_001 + len(carts_df)))

# e-mail do carrinho com variacoes de texto e nulos
carts_df["customer_email"] = [email_variant(e) for e in carts_df["_clean_email"]]
carts_df["phone"] = [phone_variant(p) for p in carts_df["phone"]]
carts_df["country"] = [
    str(rng.choice([c, c.lower(), {"BR": "Brasil", "PT": "Portugal", "US": "USA"}[c], c + "A"], p=[.85, .05, .07, .03]))
    for c in carts_df["country"]
]
variants = {
    "credit_card": (["credit_card", "Credit Card", "cartao_credito", "CARTAO"], [.80, .08, .08, .04]),
    "pix": (["pix", "PIX", "Pix "], [.85, .10, .05]),
    "boleto": (["boleto", "Boleto"], [.9, .1]),
}
carts_df["payment_method"] = [str(rng.choice(variants[m][0], p=variants[m][1])) for m in carts_df["payment_method"]]
carts_df.loc[rng.random(len(carts_df)) < 0.02, "payment_method"] = None
carts_df.loc[rng.random(len(carts_df)) < 0.05, "traffic_source"] = None
carts_df["created_at"] = carts_df["created_at"].map(fmt)

# carrinhos de teste/internos (devem ser excluidos no staging)
n_internal = int(len(carts_df) * 0.01)
internal = carts_df.sample(n=n_internal, random_state=SEED).copy()
internal["customer_email"] = [f"teste{i:03d}@{INTERNAL_DOMAIN}" for i in range(n_internal)]
internal["status"] = "ABANDONED"
internal["cart_id"] = np.arange(carts_df["cart_id"].max() + 1, carts_df["cart_id"].max() + 1 + n_internal)
carts_df = pd.concat([carts_df, internal], ignore_index=True)

# linhas duplicadas (mesmo cart_id)
dups = carts_df.sample(frac=0.009, random_state=SEED + 1)
carts_df = pd.concat([carts_df, dups], ignore_index=True).sample(frac=1, random_state=SEED + 2).reset_index(drop=True)

carts_out = carts_df[["cart_id", "customer_email", "product_id", "created_at", "status", "phone",
                      "country", "payment_method", "payment_failure_code", "traffic_source"]]

orders_df = pd.DataFrame(orders).sort_values("order_ts").reset_index(drop=True)
orders_df["previous_order_id"] = orders_df["previous_order_id"].astype("Int64")
orders_df = pd.concat([orders_df, orders_df.sample(frac=0.0055, random_state=SEED + 3)], ignore_index=True)  # duplicadas
orders_df = orders_df.sample(frac=1, random_state=SEED + 4).reset_index(drop=True)

subs_df = pd.DataFrame(sub_payments)
customers_out = customers.drop(columns=["_segment"])

OUT_DIR.mkdir(parents=True, exist_ok=True)
customers_out.to_csv(OUT_DIR / "customers.csv", index=False)
PRODUCTS.to_csv(OUT_DIR / "products.csv", index=False)
carts_out.to_csv(OUT_DIR / "carts.csv", index=False)
orders_df.to_csv(OUT_DIR / "orders.csv", index=False)
subs_df.to_csv(OUT_DIR / "subscription_payments.csv", index=False)

print("Arquivos gerados em", OUT_DIR)
for name, df in [("customers", customers_out), ("products", PRODUCTS), ("carts", carts_out),
                 ("orders", orders_df), ("subscription_payments", subs_df)]:
    print(f"  {name:24s} {len(df):>8,d} linhas")
