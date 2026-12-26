"""Clean raw Zippto data and load it into SQLite.  Usage: python clean.py DATA_DIR"""
import sys, json, sqlite3
import numpy as np, pandas as pd

src = sys.argv[1]
read = lambda f: pd.read_csv(f"{src}/{f}")
raw = pd.read_csv(f"{src}/orders.csv", dtype={"created_at": str})
stores, exp = read("stores.csv"), read("experiment_assignment.csv")
rider, cost = read("cost_rider_by_hour.csv"), json.load(open(f"{src}/cost_sheet.json"))

CITY = {"bombay": "Mumbai", "mumbai": "Mumbai", "bengaluru": "Bengaluru", "bangalore": "Bengaluru",
        "blr": "Bengaluru", "gurgaon": "Gurugram", "gurugram": "Gurugram",
        "hyderabad": "Hyderabad", "hyd": "Hyderabad"}

o = raw.copy()
utc = o.created_at.str.endswith("Z")
ts = pd.to_datetime(o.created_at.str.replace("T", " ").str.rstrip("Z"), format="%Y-%m-%d %H:%M:%S")
o["ts_ist"] = ts + pd.to_timedelta(np.where(utc, 330, 0), unit="m")
bad_city = o.city != o.city.str.strip().str.lower().map(CITY)
o["city"] = o.city.str.strip().str.lower().map(CITY)
assert o.city.notna().all()
assert (o.city == o.store_id.map(stores.set_index("store_id").city)).all(), "city disagrees with store master"

# A duplicate is the same order_id that is identical once city and time zone are normalised.
key = [c for c in raw.columns if c not in ("created_at", "source_system")] + ["ts_ist"]
dup = o.duplicated(key)
exact_dup = raw.duplicated()
d = o[~dup]
assert not d.order_id.duplicated().any(), "same order_id with conflicting values"
test = d.is_test
c = d[~test]

orders = c[c.status == "DELIVERED"].copy()
ref = c[c.status == "REFUNDED"].assign(order_id=lambda x: x.order_id.str.replace("-R$", "", regex=True))
ref = ref.groupby("order_id").gmv.sum().mul(-1).rename("refund")
assert ref.index.isin(orders.order_id).all()
orders = orders.merge(ref, on="order_id", how="left").fillna({"refund": 0})

orders["hour"] = orders.ts_ist.dt.hour
orders["night"] = (orders.hour < 4).astype(int)
orders["post"] = (orders.ts_ist >= "2026-09-28").astype(int)
orders["order_date"] = orders.ts_ist.dt.strftime("%Y-%m-%d")
orders["week"] = (orders.ts_ist.dt.normalize() - pd.Timestamp("2026-08-03")).dt.days // 7 + 1
orders["on_time"] = (orders.delivered_minutes <= orders.promised_minutes).astype(int)
orders = orders.merge(rider.rename(columns={"rider_cost_per_order": "rider_cost"}), on="hour")
orders["net_revenue"] = cost["gross_margin_on_goods"] * (orders.gmv - orders.discount) + orders.delivery_fee
orders["contribution_before_store"] = orders.net_revenue - orders.rider_cost - cost["packaging_cost_per_order"]
orders = orders.merge(exp[["customer_id", "experiment_group"]], on="customer_id", how="left")
assert orders.experiment_group.notna().all()

# Night store cost: every enabled store, every night since launch, with or without orders.
nights = pd.date_range("2026-09-28", orders[orders.night == 1].order_date.max())
enabled = stores[stores.night_enabled]
store_nights = pd.DataFrame([(s.store_id, s.city, n.strftime("%Y-%m-%d"),
                              (n - pd.Timestamp("2026-08-03")).days // 7 + 1,
                              cost["night_store_cost_per_store_per_night_inr"])
                             for s in enabled.itertuples() for n in nights],
                            columns=["store_id", "city", "order_date", "week", "store_cost"])
# For slicing, spread each city-week's store cost evenly over its night orders (totals are preserved).
pool = store_nights.groupby(["city", "week"]).store_cost.sum()
n_orders = orders[orders.night == 1].groupby(["city", "week"]).size()
assert set(pool.index) <= set(n_orders.index)
alloc = (pool / n_orders).rename("alloc").reset_index()
orders = orders.merge(alloc, on=["city", "week"], how="left")
orders["store_cost"] = np.where(orders.night == 1, orders.alloc, 0.0)
orders["contribution"] = orders.contribution_before_store - orders.store_cost
assert abs(orders.store_cost.sum() - store_nights.store_cost.sum()) < 1
orders = orders.drop(columns=["alloc"])
orders["ts_ist"] = orders.ts_ist.dt.strftime("%Y-%m-%d %H:%M:%S")

quality = pd.DataFrame([
    ("Duplicate order rows", int(dup.sum()), f"Dropped. {int(exact_dup.sum())} were byte-identical; the rest differed only in city spelling or UTC/IST stamp"),
    ("Rows stamped in UTC (legacy_pos)", int(utc.sum()), "Added 5h30m to get IST"),
    ("Non-standard city spellings (raw rows)", int(bad_city.sum()), "Mapped to 4 cities; checked against store master"),
    ("Test orders (is_test, C_TEST_QA, GMV 1), after de-duplication", int(test.sum()), "Dropped"),
    ("Refund rows (negative GMV), after de-duplication", int((c.status == "REFUNDED").sum()), "Attached to the parent order; period and hour follow the parent"),
    ("Cancelled orders, after de-duplication", int((c.status == "CANCELLED").sum()), "Excluded from delivered orders"),
], columns=["issue", "rows_affected", "fix"])
counts = pd.DataFrame([("Raw rows", len(raw)), ("After removing duplicates", len(d)),
                       ("After removing test orders", len(c)), ("Delivered orders (analysis set)", len(orders))],
                      columns=["step", "rows"])
stats = pd.DataFrame([("duplicates_removed", int(dup.sum())), ("utc_rows", int(utc.sum()))], columns=["name", "value"])

con = sqlite3.connect("zippto.db")
for name, t in dict(orders=orders, store_nights=store_nights, assignment=exp, stores=stores,
                    quality=quality, counts=counts, raw_stats=stats).items():
    t.to_sql(name, con, if_exists="replace", index=False)
con.close()
quality.to_csv("outputs/data_quality.csv", index=False)
counts.to_csv("outputs/row_counts.csv", index=False)

cols = ["order_id", "customer_id", "store_id", "city", "order_date", "week", "hour", "experiment_group",
        "gmv", "discount", "delivery_fee", "refund", "on_time", "contribution_before_store", "store_cost"]
orders[cols].round(2).to_csv("dashboard/orders_clean.csv.gz", index=False)
print(quality.to_string(index=False)); print(counts.to_string(index=False))
