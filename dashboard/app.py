"""Zippto Night Owl dashboard.  Run: streamlit run dashboard/app.py"""
from pathlib import Path
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Zippto Night Owl", layout="wide")

@st.cache_data
def load():
    d = pd.read_csv(Path(__file__).parent / "orders_clean.csv.gz")
    d["band"] = pd.cut(d.hour, [-1, 3, 11, 16, 21, 23],
                       labels=["Night 00-04", "Morning 04-12", "Afternoon 12-17", "Evening 17-22", "Late 22-24"]).astype(str)
    d["margin"] = d.contribution_before_store - d.store_cost
    return d

def summarise(d, by):
    g = d.groupby(by)
    t = g.agg(orders=("order_id", "size"), gmv=("gmv", "sum"), aov=("gmv", "mean"),
              margin_per_order=("margin", "mean"), on_time_pct=("on_time", "mean"))
    t["on_time_pct"] *= 100
    n = d.groupby([by, "customer_id"]).size()
    t["repeat_pct"] = (n >= 2).groupby(level=0).mean() * 100
    return t.round(2)

d = load()
st.title("Zippto Night Owl")
st.sidebar.header("Filters")
def pick(label, col, default=None):
    opts = sorted(d[col].unique().tolist())
    return st.sidebar.multiselect(label, opts, default=default if default is not None else opts)
city = pick("City", "city")
band = pick("Hour band", "band")
week = pick("Week (9 = night launch)", "week", list(range(9, 17)))
group = pick("Experiment group", "experiment_group")
f = d[d.city.isin(city) & d.band.isin(band) & d.week.isin(week) & d.experiment_group.isin(group)]
if f.empty:
    st.warning("No orders match these filters.")
    st.stop()

n = f.groupby("customer_id").size()
for col, (label, value) in zip(st.columns(6), [
        ("Orders", f"{len(f):,}"), ("GMV (Rs)", f"{f.gmv.sum()/1e7:,.2f} Cr"), ("AOV (Rs)", f"{f.gmv.mean():,.0f}"),
        ("Margin / order (Rs)", f"{f.margin.mean():,.1f}"), ("Repeat rate", f"{(n >= 2).mean():.1%}"),
        ("On-time", f"{f.on_time.mean():.1%}")]):
    col.metric(label, value)
st.caption("Margin = 22% of (GMV - discount) + delivery fee - rider - packaging - night store cost. Refunds are not deducted. "
           "Store cost is spread over each city-week's night orders, so with a group filter it is a pro-rata share.")

metric = st.selectbox("Chart metric", ["orders", "gmv", "aov", "margin_per_order", "on_time_pct", "repeat_pct"], index=3)
left, right = st.columns(2)
left.subheader("By week")
left.line_chart(summarise(f, "week")[metric])
right.subheader("By city")
right.bar_chart(summarise(f, "city")[metric])
st.subheader("By hour band")
st.dataframe(summarise(f, "band"), width="stretch")

st.subheader("Drill down: city > store > day > orders")
a, b, c = st.columns(3)
x = f[f.city == a.selectbox("City ", sorted(f.city.unique()))]
a.dataframe(summarise(x, "store_id"))
x = x[x.store_id == b.selectbox("Store", sorted(x.store_id.unique()))]
b.dataframe(summarise(x, "order_date"))
x = x[x.order_date == c.selectbox("Day", sorted(x.order_date.unique()))]
c.dataframe(x[["order_id", "hour", "gmv", "discount", "delivery_fee", "refund", "margin", "on_time"]], hide_index=True)
