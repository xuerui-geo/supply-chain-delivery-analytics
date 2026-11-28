"""Build tableau/supply_chain_delivery.twbx (two dashboards).

Usage:  python src/build_tableau.py   (after src/run_analysis.py, src/drivers.py and src/build_excel.py)
"""
import sys
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tableau_xml as tx  # noqa: E402
from tableau_xml import DS, TITLES, dashboard, dash_keys, escape, make_twb, package, worksheet, write_hyper, ws_window  # noqa: E402

ROOT, DATA, PROC = tx.ROOT, tx.DATA, tx.ROOT / "data" / "processed"

m = pd.read_csv(PROC / "03_delivery_performance_1.csv")
order = {"Same Day": "1 Same Day", "First Class": "2 First Class", "Second Class": "3 Second Class",
         "Standard Class": "4 Standard Class"}
m["mode"] = m["shipping_mode"].map(order)
m[["mode", "orders", "promised_days", "avg_actual_days", "late_rate"]].to_csv(DATA / "mode_summary.csv", index=False)
mlong = pd.concat([pd.DataFrame({"mode": m["mode"], "measure": "1 Promised", "days": m["promised_days"]}),
                   pd.DataFrame({"mode": m["mode"], "measure": "2 Actual (avg)", "days": m["avg_actual_days"]})])
mlong.to_csv(DATA / "mode_days.csv", index=False)

d = pd.read_csv(PROC / "03_delivery_performance_2.csv")
d["mode"] = d["shipping_mode"].map(order)
d["actual_days"] = d["actual_days"].astype(str) + " days"
d[["mode", "actual_days", "share_within_mode"]].to_csv(DATA / "actual_days_distribution.csv", index=False)

seg = pd.read_csv(PROC / "03_delivery_performance_3.csv")
seg = seg[seg["dimension"] == "market"][["value", "orders", "late_rate"]].rename(columns={"value": "market"})
seg.to_csv(DATA / "late_by_market.csv", index=False)

mo = pd.read_csv(PROC / "03_delivery_performance_4.csv")
mo["order_month"] = pd.to_datetime(mo["order_month"]).dt.strftime("%Y-%m-%d")
mo.rename(columns={"order_month": "date"})[["date", "orders", "late_rate"]].to_csv(DATA / "late_by_month.csv", index=False)

pc = pd.read_csv(PROC / "promise_curve.csv")
pc["mode"] = pc["shipping_mode"].map(order)
pc["promise"] = pc["promise_days"].astype(str) + " days"
pc[["mode", "promise", "on_time_rate"]].to_csv(DATA / "promise_curve.csv", index=False)

wb = load_workbook(ROOT / "excel" / "delivery_and_inventory_planner.xlsx", data_only=True)
pr = wb["Products"]
prod = pd.DataFrame([(pr[f"A{r}"].value, pr[f"B{r}"].value, pr[f"F{r}"].value) for r in range(5, 105)],
                    columns=["product", "sales", "abc_class"])
abc = prod.groupby("abc_class").agg(products=("product", "size"), sales=("sales", "sum")).reset_index()
abc["share_of_sales"] = (abc["sales"] / abc["sales"].sum()).round(4)
abc["label"] = abc["abc_class"] + " (" + abc["products"].astype(str) + " products)"
abc[["label", "products", "share_of_sales"]].to_csv(DATA / "abc_summary.csv", index=False)
pp = wb["Promise_Planner"]
NOW, PLAN = pp["L9"].value, pp["N9"].value
LATE_NOW, LATE_PLAN = pp["O9"].value, pp["P9"].value

ds_days = DS("days", "mode_days.csv", "Promised vs Actual Days", formats={"days": "n0.0"},
             colors={"measure": {"1 Promised": "#b9b9b9", "2 Actual (avg)": "#1f4e79"}})
ds_mode = DS("mode", "mode_summary.csv", "Mode Summary", formats={"late_rate": "p0%"})
ds_dist = DS("dist", "actual_days_distribution.csv", "Actual Days Distribution", formats={"share_within_mode": "p0%"})
ds_mkt = DS("mkt", "late_by_market.csv", "Late Rate by Market", formats={"late_rate": "p0.0%"})
ds_mo = DS("month", "late_by_month.csv", "Late Rate by Month", formats={"late_rate": "p0%"})
ds_pc = DS("promise", "promise_curve.csv", "Promise Curve", formats={"on_time_rate": "p0%"})
ds_abc = DS("abc", "abc_summary.csv", "ABC Summary", formats={"share_of_sales": "p0%"})
ALL_DS = [ds_days, ds_mode, ds_dist, ds_mkt, ds_mo, ds_pc, ds_abc]
for ds in ALL_DS:
    write_hyper(ds.file, ds.types)

WS = {
    "Late": worksheet("Late rate by shipping mode", ds_mode, ["none:mode"], ["sum:late_rate"], "Bar",
                      label="sum:late_rate"),
    "Days": worksheet("Promised vs average actual delivery days", ds_days, ["none:mode", "none:measure"],
                      ["sum:days"], "Bar", color="none:measure", label="sum:days"),
    "Market": worksheet("Late rate by market: the same everywhere", ds_mkt, ["sum:late_rate"], ["none:market"],
                        "Bar", label="sum:late_rate"),
    "Month": worksheet("Late rate by month: flat for 33 months", ds_mo, ["tdy:date"], ["sum:late_rate"], "Line"),
    "Dist": worksheet("Actual delivery days by mode (share of orders)", ds_dist, ["none:mode", "none:actual_days"],
                      ["sum:share_within_mode"], "Bar", color="none:mode"),
    "Promise": worksheet("On-time rate at each possible promise", ds_pc, ["none:mode", "none:promise"],
                         ["sum:on_time_rate"], "Bar", color="none:mode", label="sum:on_time_rate"),
    "ABC": worksheet("ABC: share of sales by class", ds_abc, ["sum:share_of_sales"], ["none:label"], "Bar",
                     label="sum:share_of_sales"),
}
TITLES.update({k: v.split("name='", 1)[1].split("'", 1)[0] for k, v in WS.items()})

DASHBOARDS = [
    ("1 Delivery Performance", "DataCo: why 57% of orders arrive late",
     "54,854 shipped orders, Jan 2015 - Sep 2017. Lateness depends on the shipping mode's promise, not on market or month: "
     "First Class promises 1 day and always takes 2; Second Class promises 2 but delivers like Standard (2-6 days).",
     [[("Late", 50000), ("Days", 50000)], [("Market", 40000), ("Month", 60000)]]),
    ("2 Fixing the Promise", "Fixing the promise, and what to stock",
     f"Re-setting promises to what each mode can keep (Same Day 1, First 2, Second 4, Standard 6 days) lifts on-time "
     f"delivery from {NOW:.0%} to {PLAN:.0%} and cuts late orders from {LATE_NOW:,.0f} to {LATE_PLAN:,.0f} a month. "
     f"7 products are 82% of sales (class A).",
     [[("Dist", 100000)], [("Promise", 65000), ("ABC", 35000)]]),
]
dash_xml = [dashboard(n, t, sb, z) for n, t, sb, z in DASHBOARDS]
windows = []
for n, _, _, z in DASHBOARDS:
    vps = "\n".join(f"        <viewpoint name='{escape(TITLES[k])}'>\n          <zoom type='entire-view' />\n"
                    f"        </viewpoint>" for k in dash_keys(z))
    windows.append(f"    <window class='dashboard' maximized='true' name='{escape(n)}'>\n      <viewpoints>\n{vps}\n"
                   f"      </viewpoints>\n      <active id='-1' />\n    </window>")
twb = make_twb(ALL_DS, list(WS.values()), dash_xml, windows + [ws_window(k) for k in WS])
CAPTIONS = {"mode": "Shipping mode", "late_rate": "Late rate", "measure": "Measure", "days": "Days",
            "market": "Market", "date": "Month", "actual_days": "Actual days", "share_within_mode": "Share of orders",
            "promise": "Promise", "on_time_rate": "On-time rate", "label": "Class", "share_of_sales": "Share of sales"}
for field, cap in CAPTIONS.items():
    twb = twb.replace(f"name='[{field}]' role=", f"caption='{escape(cap)}' name='[{field}]' role=")
twb_path, twbx_path = package("supply_chain_delivery", twb, [ds.file for ds in ALL_DS])
print("wrote", twbx_path.relative_to(ROOT))
