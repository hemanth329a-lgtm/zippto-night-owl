"""Margin cube, experiment readout, bonus analyses. Run after clean.py."""
import sqlite3, numpy as np, pandas as pd
from scipy import stats
from statsmodels.stats.proportion import proportions_ztest, confint_proportions_2indep
import statsmodels.api as sm

con = sqlite3.connect("zippto.db")
o = pd.read_sql("select * from orders", con, parse_dates=["ts_ist"])
e = pd.read_sql("select * from assignment", con)
sn = pd.read_sql("select * from store_nights", con)
o["band"] = pd.cut(o.hour, [-1, 3, 11, 16, 21, 23], labels=["1 Night 00-04", "2 Morning 04-12", "3 Afternoon 12-17", "4 Evening 17-22", "5 Late 22-24"])
p = o[o.post == 1]
out = lambda df, name: (df.round(4).to_csv(f"outputs/{name}.csv"), print(f"\n== {name}\n{df.round(3).to_string()}"))

def build(g):
    n = len(g)
    return pd.Series({"orders": n, "gmv": g.gmv.sum()/n, "discount": g.discount.sum()/n,
        "net_revenue": g.net_revenue.sum()/n, "rider": g.rider_cost.sum()/n, "packaging": 7.0,
        "store": g.store_cost.sum()/n, "margin": g.contribution.sum()/n,
        "refund": g.refund.sum()/n, "margin_after_refunds": (g.contribution - g.refund).sum()/n})
out(pd.DataFrame({b: build(g) for b, g in p.groupby("night")}).T.rename(index={0: "day", 1: "night"}), "margin_day_night")
out(pd.DataFrame({k: build(g) for k, g in p.groupby(["city", "band"], observed=True)}).T, "margin_city_band")
out(pd.DataFrame({k: build(g) for k, g in p.groupby("band", observed=True)}).T, "margin_band")

night = p[p.night == 1]
st = night.groupby(["store_id", "city"]).agg(orders=("gmv", "size"), before_store=("contribution_before_store", "sum"))
st["orders_per_night"] = st.orders/56
st["unit_before_store"] = st.before_store/st.orders
st["breakeven_orders_per_night"] = 2300/st.unit_before_store
st["pnl_8_weeks"] = st.before_store - 56*2300
out(st.sort_values("pnl_8_weeks"), "store_night_pnl")
zero = 16*56 - night.groupby(["store_id", "order_date"]).ngroups
print("store-nights with zero orders:", zero, "| night total P&L:", round(night.contribution.sum()))
out(night.groupby("hour").apply(build, include_groups=False), "margin_night_hour")
out(p.groupby(["night", "experiment_group"]).apply(build, include_groups=False), "margin_by_group")

# ---- experiment
U = e.set_index("customer_id")[["experiment_group"]].copy()
def add(name, s): U[name] = s.reindex(U.index).fillna(0)
for tag, f in {"n": p.night == 1, "d": p.night == 0, "all": p.night >= 0, "pre": o.post == 0}.items():
    g = (p if tag != "pre" else o)[f].groupby("customer_id")
    add(tag+"_orders", g.size()); add(tag+"_gmv", g.gmv.sum()); add(tag+"_cm", g.contribution_before_store.sum())
    add(tag+"_cm_ref", g.contribution_before_store.sum() - g.refund.sum())
U["converted"] = (U.n_orders > 0).astype(int)
F, C = U[U.experiment_group == "free_delivery"], U[U.experiment_group == "control"]

bal = []
bal.append(("Assigned users (sample ratio test)", len(F), len(C), stats.chisquare([len(F), len(C)]).pvalue))
for c, lab in [("pre_orders", "Pre-launch orders/user"), ("pre_gmv", "Pre-launch GMV/user"), ("pre_cm", "Pre-launch margin/user")]:
    bal.append((lab, F[c].mean(), C[c].mean(), stats.ttest_ind(F[c], C[c], equal_var=False).pvalue))
cu = pd.read_sql("select * from assignment", con)
city = o.groupby("customer_id").city.agg(lambda s: s.iloc[0])
bal.append(("City mix of ordering users (chi-square)", np.nan, np.nan, stats.chi2_contingency(pd.crosstab(city, U.experiment_group.reindex(city.index))).pvalue))
out(pd.DataFrame(bal, columns=["check", "free", "control", "p_value"]).set_index("check"), "exp_balance")

def mean_row(label, col):
    a, b = F[col], C[col]; diff = a.mean()-b.mean()
    se = np.sqrt(a.var()/len(a) + b.var()/len(b))
    return (label, a.mean(), b.mean(), diff, diff-1.96*se, diff+1.96*se, 100*diff/b.mean(), stats.ttest_ind(a, b, equal_var=False).pvalue)
def ratio_row(label, num, den):
    res = []
    for g in (F, C):
        x, y = g[num], g[den]; r = x.sum()/y.sum()
        res.append((r, np.var(x - r*y, ddof=1)/(len(g)*y.mean()**2)))
    diff = res[0][0]-res[1][0]; se = np.sqrt(res[0][1]+res[1][1])
    return (label, res[0][0], res[1][0], diff, diff-1.96*se, diff+1.96*se, 100*diff/res[1][0], 2*stats.norm.sf(abs(diff/se)))
k = [F.converted.sum(), C.converted.sum()]; n = [len(F), len(C)]
lo, hi = confint_proportions_2indep(k[0], n[0], k[1], n[1])
rows = [("Night conversion (share with a night order)", k[0]/n[0], k[1]/n[1], k[0]/n[0]-k[1]/n[1], lo, hi,
         100*((k[0]/n[0])/(k[1]/n[1])-1), proportions_ztest(k, n)[1]),
        mean_row("Night orders per assigned user", "n_orders"),
        ratio_row("Night orders per converted user", "n_orders", "converted"),
        ratio_row("Night AOV (Rs)", "n_gmv", "n_orders"),
        ratio_row("Margin per night order, before store cost", "n_cm", "n_orders"),
        mean_row("Night margin per user, before store cost", "n_cm"),
        mean_row("Night margin per user, after refunds", "n_cm_ref"),
        mean_row("Day orders per user", "d_orders"),
        mean_row("All orders per user", "all_orders"),
        mean_row("All-day margin per user", "all_cm"),
        mean_row("All-day margin per user, after refunds", "all_cm_ref")]
out(pd.DataFrame(rows, columns=["metric", "free", "control", "diff", "ci_low", "ci_high", "lift_pct", "p_value"]).set_index("metric"), "exp_effects")

# weekly novelty check
wk = []
for w in range(9, 17):
    c = p[(p.night == 1) & (p.week == w)].groupby("customer_id").size().reindex(U.index).fillna(0)
    a, b = c[U.experiment_group == "free_delivery"], c[U.experiment_group == "control"]
    d = a.mean()-b.mean(); se = np.sqrt(a.var()/len(a)+b.var()/len(b))
    wk.append((w, a.mean(), b.mean(), 100*d/b.mean(), 100*(d-1.96*se)/b.mean(), 100*(d+1.96*se)/b.mean()))
wk = pd.DataFrame(wk, columns=["week", "free", "control", "lift_pct", "lo", "hi"]).set_index("week")
out(wk, "exp_weekly")
# per-user slope of weekly night orders, compared between groups
x = p[p.night == 1].assign(t=lambda z: z.week - 12.5).groupby("customer_id").t.sum().reindex(U.index).fillna(0)/42.0
a, b = x[U.experiment_group == "free_delivery"], x[U.experiment_group == "control"]
d = a.mean()-b.mean(); se = np.sqrt(a.var()/len(a)+b.var()/len(b))
print(f"\nNovelty: change in free-minus-control night orders per user per week = {d:.6f} [{d-1.96*se:.6f}, {d+1.96*se:.6f}] p={2*stats.norm.sf(abs(d/se)):.3f}")

# ---- bonus 1: do night users order more in the day?
U["night_user"] = U.converted
g = U.groupby("night_user")[["pre_orders", "d_orders"]].mean()
g["pre_per_week"] = g.pre_orders/8; g["post_day_per_week"] = g.d_orders/8; g["change"] = g.post_day_per_week-g.pre_per_week
out(g.rename(index={0: "no night order", 1: "ordered at night"}), "bonus_day_behaviour")

# ---- bonus 2: 4-week night demand forecast
day = p[p.night == 1].groupby("order_date").size(); day.index = pd.to_datetime(day.index)
def design(idx, start):
    X = pd.DataFrame({"t": (idx-start).days, **{f"dow{i}": (idx.dayofweek == i).astype(int) for i in range(7)}}, index=idx)
    return X.astype(float)
s0 = day.index[0]
tr, te = day[:-14], day[-14:]
m = sm.OLS(np.log(tr), design(tr.index, s0)).fit()
pred = np.exp(m.predict(design(te.index, s0)))
naive = tr[-28:].groupby(tr[-28:].index.dayofweek).mean().reindex(te.index.dayofweek).values
print(f"\nForecast holdout MAPE: model {100*np.mean(abs(pred-te)/te):.1f}% | naive weekday mean {100*np.mean(abs(naive-te.values)/te.values):.1f}%")
m = sm.OLS(np.log(day), design(day.index, s0)).fit()
fut = pd.date_range(day.index[-1]+pd.Timedelta(days=1), periods=28)
# The holdout favours the simple weekday mean, so it is the forecast; the trend model is a downside view.
base = day[-28:].groupby(day[-28:].index.dayofweek).mean()
err = np.quantile(np.abs(te.values/naive - 1), 0.8)
fc = pd.DataFrame({"forecast": base.reindex(fut.dayofweek).values}, index=fut.strftime("%Y-%m-%d"))
fc["low80"], fc["high80"] = fc.forecast*(1-err), fc.forecast*(1+err)
fc["trend_model"] = np.exp(m.predict(design(fut, s0))).values
fc.to_csv("outputs/night_forecast_daily.csv")
w = fc[["forecast", "trend_model"]].groupby(np.arange(28)//7+17).sum(); w.index.name = "week"
out(w, "night_forecast_weekly")
print("actual weekly", p[p.night == 1].groupby("week").size().to_dict())

# ---- context for the memo
print("\ndelivered minutes / % within 10 and 15 min\n", p.groupby("night").delivered_minutes.agg(["mean", lambda s: (s <= 10).mean(), lambda s: (s <= 15).mean()]))
m = st.groupby("city").pnl_8_weeks.sum(); print("\n8-week night P&L by city\n", m.round())
# Scenario: every night user pays the fee (control behaviour, weeks 13-16), by city
last = p[(p.night == 1) & (p.week >= 13)]
ctl = last[last.experiment_group == "control"]
scale = len(e) / (e.experiment_group == "control").sum()
sc = ctl.groupby("city").agg(orders=("gmv", "size"), unit=("contribution_before_store", "mean"), refund=("refund", "mean"))
sc["orders_per_store_night"] = sc.orders*scale/28/4
sc["weekly_pnl"] = (sc.orders_per_store_night*sc.unit - 2300)*4*7
sc["weekly_pnl_after_refunds"] = (sc.orders_per_store_night*(sc.unit-sc.refund) - 2300)*4*7
out(sc, "scenario_fee_for_all")
act = last.groupby("city").contribution_before_store.sum()/4 - 4*7*2300
ref = last.groupby("city").refund.sum()/4
out(pd.DataFrame({"actual_weekly_pnl": act, "after_refunds": act-ref}), "actual_weekly_pnl_wk13_16")
