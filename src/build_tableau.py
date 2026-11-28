"""Build tableau/supply_chain_delivery.twbx (two dashboards) with the shared design in tableau_xml.py.

Usage:  python src/build_tableau.py   (after src/run_analysis.py, src/drivers.py and src/build_excel.py)
"""
import sys
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tableau_xml as tx  # noqa: E402
from tableau_xml import BLUE, GREY, INK, RED, DS, dashboard, worksheet  # noqa: E402

DATA, PROC = tx.DATA, tx.ROOT / "data" / "processed"
ORDER = {"Same Day": 1, "First Class": 2, "Second Class": 3, "Standard Class": 4}
MODE_COLORS = {"Same Day": "#1baf7a", "First Class": "#6250d6", "Second Class": "#eb6834", "Standard Class": BLUE}

# ------------------------------------------------------------------ data
m = pd.read_csv(PROC / "03_delivery_performance_1.csv")
m["mode"] = m["shipping_mode"]
m["order"] = m["mode"].map(ORDER)
m["status"] = m["late_rate"].map(lambda r: "Broken promise" if r >= 0.75 else "Other")
m[["mode", "order", "late_rate", "status"]].to_csv(DATA / "mode_late.csv", index=False)
days = pd.concat([
    pd.DataFrame({"mode": m["mode"], "order": m["order"], "series": "Promised", "days": m["promised_days"]}),
    pd.DataFrame({"mode": m["mode"], "order": m["order"], "series": "Took (avg)", "days": m["avg_actual_days"]}),
])
days.to_csv(DATA / "mode_days.csv", index=False)

seg = pd.read_csv(PROC / "03_delivery_performance_3.csv")
mkt = seg[seg["dimension"] == "market"][["value", "late_rate"]].rename(columns={"value": "market"})
mkt.to_csv(DATA / "late_by_market.csv", index=False)

mo = pd.read_csv(PROC / "03_delivery_performance_4.csv")
mo["date"] = pd.to_datetime(mo["order_month"]).dt.strftime("%Y-%m-%d")
mo[["date", "late_rate"]].to_csv(DATA / "late_by_month.csv", index=False)

d = pd.read_csv(PROC / "03_delivery_performance_2.csv")
d = d[d["shipping_mode"].isin(["Second Class", "Standard Class"])].copy()
d["mode"] = d["shipping_mode"]
d["days"] = d["actual_days"].astype(str) + " days"
d["order"] = d["actual_days"]
d[["mode", "days", "order", "share_within_mode"]].to_csv(DATA / "second_vs_standard.csv", index=False)

pc = pd.read_csv(PROC / "promise_curve.csv")
pc["mode"] = pc["shipping_mode"]
pc["promise"] = pc["promise_days"].astype(str)
pc["order"] = pc["promise_days"]
pc[["mode", "promise", "order", "on_time_rate"]].to_csv(DATA / "promise_curve.csv", index=False)

wb = load_workbook(tx.ROOT / "excel" / "delivery_and_inventory_planner.xlsx", data_only=True)
pp = wb["Promise_Planner"]
plan = pd.concat([
    pd.DataFrame({"mode": [pp[f"A{r}"].value for r in range(5, 9)], "series": "Now",
                  "on_time": [pp[f"L{r}"].value for r in range(5, 9)]}),
    pd.DataFrame({"mode": [pp[f"A{r}"].value for r in range(5, 9)], "series": "Realistic",
                  "on_time": [pp[f"N{r}"].value for r in range(5, 9)]}),
])
plan["order"] = plan["mode"].map(ORDER)
plan.to_csv(DATA / "current_vs_planned.csv", index=False)
now, planned, late_now, late_plan = pp["L9"].value, pp["N9"].value, pp["O9"].value, pp["P9"].value
promise = {pp[f"A{r}"].value: pp[f"M{r}"].value for r in range(5, 9)}

pr = wb["Products"]
prod = pd.DataFrame([(pr[f"B{r}"].value, pr[f"F{r}"].value) for r in range(5, 105)], columns=["sales", "abc_class"])
abc = prod.groupby("abc_class").agg(products=("sales", "size"), sales=("sales", "sum")).reset_index()
abc["share_of_sales"] = (abc["sales"] / abc["sales"].sum()).round(4)
abc["label"] = abc["abc_class"] + " · " + abc["products"].astype(str) + " products"
abc[["label", "abc_class", "share_of_sales"]].to_csv(DATA / "abc_summary.csv", index=False)
ss = [wb["Reorder_Points"][f"G{i}"].value for i in range(5, 14)]

late_all = (m["late_rate"] * m["share_of_orders"]).sum()
auc = pd.read_csv(PROC / "driver_models.csv").set_index("model")["auc_mean"]
a = abc.set_index("abc_class").loc["A"]

# ------------------------------------------------------------------ data sources
ds_late = DS("late", "mode_late.csv", "Late Rate by Mode", formats={"late_rate": "p0%"},
             colors={"status": {"Broken promise": RED, "Other": GREY}},
             captions={"mode": "Shipping mode", "late_rate": "Late rate"})
ds_days = DS("days", "mode_days.csv", "Promised vs Actual Days", formats={"days": "n0.0"},
             colors={"series": {"Promised": GREY, "Took (avg)": BLUE}},
             captions={"mode": "Shipping mode", "days": "Days", "series": "Series"})
ds_mkt = DS("mkt", "late_by_market.csv", "Late Rate by Market", formats={"late_rate": "p0%"},
            captions={"market": "Market", "late_rate": "Late rate"})
ds_mo = DS("month", "late_by_month.csv", "Late Rate by Month", formats={"late_rate": "p0%"},
           captions={"date": "Order month", "late_rate": "Late rate"})
ds_dist = DS("dist", "second_vs_standard.csv", "Second vs Standard", formats={"share_within_mode": "p0%"},
             colors={"mode": {"Second Class": MODE_COLORS["Second Class"], "Standard Class": BLUE}},
             captions={"days": "Actual delivery days", "share_within_mode": "Share of orders", "mode": "Mode"})
ds_pc = DS("promise", "promise_curve.csv", "Promise Curve", formats={"on_time_rate": "p0%"},
           colors={"mode": MODE_COLORS}, captions={"promise": "Promised days", "on_time_rate": "On-time rate",
                                                    "mode": "Mode"})
ds_plan = DS("plan", "current_vs_planned.csv", "Current vs Planned", formats={"on_time": "p0%"},
             colors={"series": {"Now": GREY, "Realistic": BLUE}},
             captions={"mode": "Shipping mode", "on_time": "On-time rate", "series": "Promise"})
ds_abc = DS("abc", "abc_summary.csv", "ABC Summary", formats={"share_of_sales": "p0%"},
            colors={"abc_class": {"A": BLUE, "B": "#9ec5f4", "C": GREY}},
            captions={"label": "Class", "share_of_sales": "Share of sales"})

S = {
    "late": worksheet("late", [("Late rate by shipping mode: ", INK), ("broken promises", RED)], ds_late, ["none:mode"],
                      ["sum:late_rate"], "Bar", color="none:status", label="sum:late_rate",
                      sort=("none:mode", "sum:order", "ASC")),
    "days": worksheet("days", [("Delivery days: ", INK), ("promised", "#8c8a82"), (" vs what it ", INK), ("took (average)", BLUE)],
                      ds_days, ["none:mode", "none:series"], ["sum:days"], "Bar", color="none:series", label="sum:days",
                      sort=("none:mode", "sum:order", "ASC")),
    "mkt": worksheet("mkt", "Late rate by market: the same everywhere", ds_mkt, ["sum:late_rate"], ["none:market"], "Bar",
                     label="sum:late_rate", mark_color=GREY, sort=("none:market", "sum:late_rate", "DESC")),
    "month": worksheet("month", "Late rate by month: flat for 33 months", ds_mo, ["tmn:date"], ["sum:late_rate"], "Line",
                       mark_color=RED),
    "dist": worksheet("dist", [("Actual delivery days: ", INK), ("Second Class", MODE_COLORS["Second Class"]),
                               (" = ", INK), ("Standard Class", BLUE)], ds_dist, ["none:days", "none:mode"],
                      ["sum:share_within_mode"], "Bar", color="none:mode", sort=("none:days", "sum:order", "ASC")),
    "curve": worksheet("curve", [("On-time rate by promised days: ", INK), ("Same Day", MODE_COLORS["Same Day"]),
                                 (" · ", INK), ("First", MODE_COLORS["First Class"]), (" · ", INK),
                                 ("Second", MODE_COLORS["Second Class"]), (" = ", INK), ("Standard", BLUE)], ds_pc, ["none:promise"],
                       ["sum:on_time_rate"], "Line", color="none:mode", sort=("none:promise", "sum:order", "ASC")),
    "plan": worksheet("plan", [("On-time rate: ", INK), ("current", "#8c8a82"), (" vs ", INK), ("realistic promise", BLUE)],
                      ds_plan, ["none:mode", "none:series"], ["sum:on_time"], "Bar", color="none:series",
                      label="sum:on_time", sort=("none:mode", "sum:order", "ASC")),
    "abc": worksheet("abc", "ABC: share of sales by product class", ds_abc, ["sum:share_of_sales"], ["none:label"], "Bar",
                     color="none:abc_class", label="sum:share_of_sales"),
}
FOOT = ("Source: DataCo Smart Supply Chain (Constante et al., 2019, Mendeley Data, CC BY 4.0); 54,854 shipped orders, "
        "Jan 2015 – Sep 2017, personal fields removed.  ·  Xuerui Zhang · github.com/xuerui-geo/supply-chain-delivery-analytics")
D = [
    dashboard("1 Delivery Performance", "DataCo: why 57% of orders arrive late",
              "Lateness comes from the delivery promise, not from where or when orders ship.",
              [(f"{late_all:.0%}", "of shipped orders arrive late", RED),
               ("100%", "First Class late: promises 1 day, takes 2", RED),
               ("2–6 days", "Second and Standard: same delivery spread", INK),
               (f"{auc['Everything except shipping mode']:.2f}", "AUC from market, customer, timing (coin flip)", INK)],
              [(1.0, [("late", 50), ("days", 50)]), (0.85, [("mkt", 40), ("month", 60)])], FOOT),
    dashboard("2 Fixing the Promise", "Fix the promise, and stock what sells",
              f"Promising what each mode can keep (Same Day {promise['Same Day']}, First {promise['First Class']}, "
              f"Second {promise['Second Class']}, Standard {promise['Standard Class']} days) nearly removes late orders.",
              [(f"{now:.0%} → {planned:.0%}", "on-time delivery, current vs realistic promise", BLUE),
               (f"{late_now:,.0f} → {late_plan:,.0f}", "late orders per month", BLUE),
               (f"{int(a.products)} products", f"= {a.share_of_sales:.0%} of sales (class A)", INK),
               (f"{min(ss)}–{max(ss)} units", "safety stock, top 9 products (2-wk lead time)", INK)],
              [(1.0, [("dist", 50), ("curve", 50)]), (1.0, [("plan", 55), ("abc", 45)])], FOOT),
]
twb, twbx = tx.build("supply_chain_delivery", [ds_late, ds_days, ds_mkt, ds_mo, ds_dist, ds_pc, ds_plan, ds_abc], S, D)
print("wrote", twbx.relative_to(tx.ROOT))
