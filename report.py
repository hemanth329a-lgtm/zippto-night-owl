"""Build outputs/report.pdf. Run after clean.py, run_queries.py and analysis.py."""
import re, sqlite3, pandas as pd, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Image, PageBreak, Spacer, Preformatted

S = getSampleStyleSheet()
S["BodyText"].fontSize = 10.5; S["BodyText"].leading = 14
P = lambda t: Paragraph(t, S["BodyText"]); H = lambda t: Paragraph(t, S["Heading2"]); H1 = lambda t: Paragraph(t, S["Heading1"])
B = lambda items: [Paragraph(i, S["BodyText"], bulletText="•") for i in items]
def T(rows, widths=None):
    cell = S["BodyText"].clone("c", fontSize=8.5, leading=10.5)
    t = Table([[Paragraph(str(v), cell) for v in r] for r in rows], colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), .4, colors.grey), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dde7f5")), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return t
rd = lambda n: pd.read_csv(f"outputs/{n}.csv")

story = [H1("CFO memo: night delivery"),
 P("<b>Decision.</b> Do not continue night delivery as it is. (1) End free night delivery and charge Rs 25. (2) Stop night operations in Gurugram and Hyderabad. (3) Keep Bengaluru and Mumbai for 8 more weeks, with a stop rule."),
 H("Evidence"),
 *B(["<b>Night orders lose money.</b> Contribution is Rs -21.5 per night order against Rs +97.2 by day (weeks 9-16). The 8-week night loss is Rs 6.32 lakh; after refunds it is worse (Rs -34.4 per order). Rider cost (Rs 58 against 34) and the store-night cost (about Rs 70 per order) drive it, on a lower basket (Rs 475 against 575).",
     "<b>Free delivery does not pay.</b> It lifted night orders per assigned user 14.9% but not the share of users ordering at night (21.5% against 21.2%, p=0.38). All-day margin per user fell Rs 7.5 (95% CI -13.8 to -1.2). The lift faded from 37% in week 9 to 0% in week 16.",
     "<b>Two cities cannot break even on current volume.</b> A store needs about 45-50 night orders a night to cover Rs 2,300. Gurugram and Hyderabad stores average 22-24; Bengaluru 44-46; Mumbai 39-41. With everyone paying the fee the need falls to about 36-39; Gurugram and Hyderabad would still have only about 21-22."]),
 H("What it is worth (estimate, per week)"),
 T([["", "Night contribution, Rs", "After refunds, Rs"],
    ["Now (actual, weeks 13-16)", "-81,600", "-127,400"],
    ["Recommended: Bengaluru + Mumbai, all pay the fee", "+9,700", "-20,500"]], [260, 120, 100]),
 P("The estimate applies the control group's weeks 13-16 behaviour to all users. The task's margin definition excludes refunds; the last column deducts them."),
 H("Stop rule"),
 P("At week 8 of the review, close any city whose night contribution <b>after refunds</b> is still negative. On current estimates both would fail, so night refunds (2.72% of GMV against 1.81% by day) and basket size must improve."),
 H("Risks"),
 *B(["The plan is thin: Mumbai is barely positive even before refunds.",
     "Store-night cost is assumed to stop when a store closes. Contracts may prevent that.",
     "Night users' day orders did not change in this data, but the effect of <i>removing</i> night service was never tested.",
     "Removing free delivery may upset users who had it. Night demand may fall more than the control group suggests.",
     "Only 8 weeks of night data, with a fading novelty effect."]),
 PageBreak()]

story += [H1("1. Data quality"), T([["Issue", "Rows", "Fix"]] + rd("data_quality").values.tolist(), [170, 55, 260]), Spacer(1, 8),
          T([["Step", "Rows"]] + rd("row_counts").values.tolist(), [250, 100]),
          P("Checks built into clean.py: no order_id has conflicting values after normalisation, city agrees with the store master, every refund has a delivered parent, and allocated store cost equals the store-night total.")]

story += [H1("2. Unit economics"), P("Per delivered order since launch. Margin = 22% x (GMV - discount) + delivery fee - rider - Rs 7 packaging - night store cost. All 896 store-nights had at least one order.")]
def margin_table(df, first):
    cols = ["orders", "gmv", "net_revenue", "rider", "store", "margin", "margin_after_refunds"]
    return T([[first, "Orders", "GMV", "Net rev.", "Rider", "Store", "Margin", "After refunds"]] +
             [[r.iloc[0]] + [f"{r[c]:,.0f}" if c == "orders" else f"{r[c]:,.1f}" for c in cols] for _, r in df.iterrows()],
             [95, 52, 48, 52, 40, 42, 48, 55])
story += [margin_table(rd("margin_day_night"), "Band"), Spacer(1, 8), H("By hour band"), margin_table(rd("margin_band"), "Hour band (IST)")]
cb = rd("margin_city_band"); cb.insert(0, "k", cb.pop("Unnamed: 0") + ", " + cb.pop("Unnamed: 1"))
story += [H("By city and hour band"), margin_table(cb, "City, band"), P("<b>Night orders are not margin-positive</b> in any city once store cost is charged. Before store cost they earn about Rs 49.")]

story += [PageBreak(), H1("3. The 12 questions")]
for b in re.split(r"\n\s*\n", open("sql/questions.sql").read().strip()):
    res = pd.read_sql(b, sqlite3.connect("zippto.db"))
    story += [H(b.splitlines()[0].lstrip("- ")), T([list(res.columns)] + res.astype(str).values.tolist()), Spacer(1, 4),
              Preformatted("\n".join(b.splitlines()[1:]), S["Code"].clone("q", fontSize=6.8, leading=8.4, leftIndent=0), maxLineLength=112, newLineChars="")]

w = rd("exp_weekly")
plt.figure(figsize=(7, 3)); plt.errorbar(w.week, w.lift_pct, yerr=[w.lift_pct-w.lo, w.hi-w.lift_pct], marker="o", capsize=3)
plt.axhline(0, color="grey", lw=.8); plt.xlabel("Week"); plt.ylabel("Lift in night orders/user (%)"); plt.tight_layout(); plt.savefig("outputs/novelty.png", dpi=160); plt.close()
ex = rd("exp_effects")
story += [PageBreak(), H1("4. Experiment: free delivery against control"),
 P("<b>Randomisation looks sound.</b> 21,098 against 20,902 users (sample ratio test p=0.34); pre-launch orders, GMV and margin per user and city mix do not differ significantly (all p above 0.3). Night delivery fee was Rs 0 for every treated night order and Rs 25 for every control one."),
 T([["Metric (weeks 9-16)", "Free", "Control", "Difference (95% CI)", "p"]] +
   [[r.metric, f"{r.free:,.3f}", f"{r.control:,.3f}", f"{r['diff']:,.3f} ({r.ci_low:,.3f} to {r.ci_high:,.3f})", "<0.001" if r.p_value < .001 else f"{r.p_value:.3f}"] for _, r in ex.iterrows()],
   [165, 55, 55, 165, 45]),
 H("Novelty effect"), Image("outputs/novelty.png", width=460, height=197),
 P("The lift fell from 37% to 0%. The weekly change in the group gap is -0.0034 orders per user (95% CI -0.0043 to -0.0025), so the 8-week average overstates the lasting effect."),
 P("Limits: users may see each other's offers; margin excludes refunds unless stated; several metrics are tested without a multiple-comparison correction; 'per converted user' and per-order metrics compare groups after treatment, so read them as descriptive.")]

story += [H1("5. Delivery and refunds"),
 P("Night on-time is 80.3% against 66.6% by day, but <b>night delivery is not faster</b>. Night orders are promised 15 minutes and day orders 10. Average delivery is 12.5 minutes at night and 9.1 by day."),
 H1("6. Dashboard"), P("Streamlit app in dashboard/app.py: orders, GMV, AOV, margin per order, repeat rate and on-time %, filtered by city, hour band, week and experiment group, with drill-down from city to store, day and order."),
 H1("7. AI judgment"),
 P("<b>Where AI helped:</b> Claude wrote the cleaning code, SQL, experiment statistics, dashboard and the draft of this report."),
 P("<b>How it was checked:</b> the assertions listed under Data quality; row counts reconciled step by step; delivery fee checked against experiment group; night margin reconciled between the SQL and the Python build-up; forecast tested on a 14-day holdout against a naive baseline."),
 P("<b>Where it was wrong:</b> its first demand forecast, a log-linear trend with weekday effects, did worse on the holdout (4.4% error) than a plain 4-week weekday average (3.7%). The trend model partly extrapolated the fading novelty effect. The simpler forecast replaced it."),
 H1("8. Bonus")]
g = rd("bonus_day_behaviour")
story += [H("Do night users order more during the day?"),
 T([["Group", "Day orders/week before launch", "After launch", "Change"]] + [[r.night_user, f"{r.pre_per_week:.3f}", f"{r.post_day_per_week:.3f}", f"{r.change:+.3f}"] for _, r in g.iterrows()]),
 P("No. Night users ordered by day at the same rate as others, before and after launch. This is observational: users chose whether to order at night."),
 H("4-week night demand forecast"),
 T([["Week", "Forecast orders", "Trend model (downside)"]] + [[int(r.week), f"{r.forecast:,.0f}", f"{r.trend_model:,.0f}"] for _, r in rd("night_forecast_weekly").iterrows()]),
 P("Assumes today's footprint and pricing. It does not apply to the recommended plan. Daily values and an 80% range from holdout error are in outputs/night_forecast_daily.csv.")]
SimpleDocTemplate("outputs/report.pdf", pagesize=A4, leftMargin=50, rightMargin=50, topMargin=45, bottomMargin=45).build(story)
