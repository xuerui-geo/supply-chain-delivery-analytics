"""Build excel/delivery_and_inventory_planner.xlsx.

Part 1, delivery promise planner: choose a promised number of days per shipping mode and see the on-time
rate and late orders per month; the sheet also finds the shortest promise that meets a target on-time rate.
Part 2, inventory: ABC classification of products by sales, and safety stock / reorder points for the
top products from their weekly demand. Every calculation is an Excel formula driven by the Inputs sheet.

Usage:  python src/build_excel.py   (after src/prepare_data.py)
"""
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import db  # noqa: E402

ROOT = db.ROOT
OUT = ROOT / "excel" / "delivery_and_inventory_planner.xlsx"
OUT.parent.mkdir(exist_ok=True)
con = db.connect()

MODES = ["Same Day", "First Class", "Second Class", "Standard Class"]
dist = con.sql("SELECT shipping_mode, actual_days, COUNT(*) AS orders FROM orders GROUP BY 1, 2 ORDER BY 1, 2").df()
current = con.sql("SELECT shipping_mode, ANY_VALUE(promised_days) AS p FROM orders GROUP BY 1").df()
current = dict(zip(current["shipping_mode"], current["p"]))
months = int(con.sql("SELECT COUNT(DISTINCT order_month) FROM orders").fetchall()[0][0])

SCOPE = "order_date < DATE '2017-10-01' AND delivery_status <> 'Shipping canceled'"
prod = con.sql(f"""SELECT product_name, SUM(sales) AS sales, SUM(order_item_quantity) AS units
                   FROM raw WHERE {SCOPE} GROUP BY 1 ORDER BY sales DESC""").df()
TOP = prod["product_name"].head(9).tolist()
weekly = con.sql(f"""
    WITH weeks AS (
        SELECT CAST(range AS DATE) AS week
        FROM range(DATE '2015-01-05', DATE '2017-09-25', INTERVAL 7 DAY)
    ),
    u AS (
        SELECT product_name, CAST(date_trunc('week', order_date) AS DATE) AS week, SUM(order_item_quantity) AS units
        FROM raw WHERE {SCOPE} GROUP BY 1, 2
    )
    SELECT p.product_name, w.week, COALESCE(u.units, 0) AS units
    FROM weeks w
    CROSS JOIN (SELECT UNNEST($top) AS product_name) p
    LEFT JOIN u ON u.product_name = p.product_name AND u.week = w.week
    ORDER BY 1, 2""", params={"top": TOP}).df()
n_weeks = weekly["week"].nunique()

# ---------------------------------------------------------------- styles
F = "Arial"
BLUE, BLACK, GREEN = Font(name=F, color="0000FF"), Font(name=F), Font(name=F, color="008000")
BOLD, TITLE = Font(name=F, bold=True), Font(name=F, bold=True, size=14)
NOTE = Font(name=F, italic=True, color="595959", size=9)
HEAD_FILL, HEAD_FONT = PatternFill("solid", fgColor="1F4E79"), Font(name=F, bold=True, color="FFFFFF")
KEY_FILL, OUT_FILL = PatternFill("solid", fgColor="FFFF00"), PatternFill("solid", fgColor="E2EFDA")
PCT, INT, NUM1, USD = '0.0%', '#,##0', '#,##0.0', '$#,##0'
wb = Workbook()


def put(ws, ref, value, font=BLACK, fmt=None, fill=None):
    c = ws[ref]
    c.value, c.font = value, font
    if fmt:
        c.number_format = fmt
    if fill:
        c.fill = fill
    return c


def header(ws, row, labels, col=1):
    for i, lab in enumerate(labels):
        c = ws.cell(row=row, column=col + i, value=lab)
        c.font, c.fill, c.alignment = HEAD_FONT, HEAD_FILL, Alignment(wrap_text=True, vertical="center")
    ws.row_dimensions[row].height = 45


def widths(ws, ws_widths):
    for i, w in enumerate(ws_widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w


# ---------------------------------------------------------------- README
ws = wb.active
ws.title = "README"
ws.column_dimensions["A"].width = 115
lines = [
    ("Delivery promise and inventory planner (DataCo, Jan 2015 - Sep 2017)", TITLE),
    ("Part 1: which delivery promise can each shipping mode keep? Part 2: which products matter, and when should they be reordered?", BOLD),
    ("", BLACK),
    ("Inputs: promised days per mode, target on-time rate, ABC thresholds, lead time and service level. Change only yellow cells.", BLACK),
    ("Delivery_Data: shipped orders by mode and actual delivery days (source data).", BLACK),
    ("Promise_Planner: on-time rate and late orders per month at the current and the planned promise; recommended promise for the target.", BLACK),
    ("Products: sales by product (source data) with ABC class from cumulative share of sales.", BLACK),
    ("Weekly_Demand: weekly units for the top 9 products (source data, zero-filled weeks).", BLACK),
    ("Reorder_Points: average and standard deviation of weekly demand, safety stock and reorder point per product.", BLACK),
    ("", BLACK),
    ("Colour code: blue = input or source data, black = formula, green = link to another sheet.", BLACK),
    ("Source: DataCo Smart Supply Chain (Mendeley Data, doi:10.17632/8gx2fvg2k6.5, CC BY 4.0). Lead time and service level are "
     "assumptions (the data has no supplier lead times).", NOTE),
]
for i, (t, f) in enumerate(lines, 1):
    c = ws.cell(row=i, column=1, value=t)
    c.font, c.alignment = f, Alignment(wrap_text=True, vertical="top")

# ---------------------------------------------------------------- Inputs
inp = wb.create_sheet("Inputs")
widths(inp, [40, 16, 16, 80])
put(inp, "A1", "Inputs", TITLE)
put(inp, "A2", "Change the yellow cells.", NOTE)
header(inp, 4, ["Delivery promise", "Current promise (days)", "Planned promise (days)", "Note"])
plan_default = {"Same Day": 1, "First Class": 2, "Second Class": 4, "Standard Class": 6}
for i, m in enumerate(MODES):
    r = 5 + i
    put(inp, f"A{r}", m, BLUE)
    put(inp, f"B{r}", int(current[m]), BLUE, INT)
    put(inp, f"C{r}", plan_default[m], BLUE, INT, KEY_FILL)
put(inp, "D5", "Current = the scheduled days in the data. Planned = what you want to test (0-6).", NOTE)
put(inp, "A10", "Target on-time rate")
put(inp, "B10", 0.95, BLUE, PCT, KEY_FILL)
put(inp, "D10", "Used to recommend the shortest promise each mode can keep.", NOTE)
put(inp, "A11", "Months of data")
put(inp, "B11", months, BLUE, INT)
put(inp, "D11", "Jan 2015 - Sep 2017; used to show late orders per month.", NOTE)
header(inp, 13, ["Inventory", "Value", "", "Note"])
put(inp, "A14", "Class A: cumulative share of sales up to")
put(inp, "B14", 0.80, BLUE, PCT, KEY_FILL)
put(inp, "A15", "Class B: cumulative share of sales up to")
put(inp, "B15", 0.95, BLUE, PCT, KEY_FILL)
put(inp, "D15", "Everything above is class C.", NOTE)
put(inp, "A16", "Replenishment lead time (weeks)")
put(inp, "B16", 2, BLUE, NUM1, KEY_FILL)
put(inp, "D16", "Assumption: the data has no supplier lead times.", NOTE)
put(inp, "A17", "Cycle service level")
put(inp, "B17", 0.95, BLUE, PCT, KEY_FILL)
put(inp, "D17", "Probability of not running out during a replenishment cycle.", NOTE)
put(inp, "A18", "z-score for the service level")
put(inp, "B18", "=NORMSINV(B17)", BLACK, '0.00')

# ---------------------------------------------------------------- Delivery_Data
dd = wb.create_sheet("Delivery_Data")
widths(dd, [18, 14, 12])
put(dd, "A1", "Shipped orders by mode and actual delivery days (source data)", TITLE)
put(dd, "A2", "From sql/02_orders.sql (one row per order; canceled and suspected-fraud orders excluded).", NOTE)
header(dd, 4, ["Shipping mode", "Actual days", "Orders"])
for i, r in enumerate(dist.itertuples(index=False)):
    row = 5 + i
    put(dd, f"A{row}", r.shipping_mode, BLUE)
    put(dd, f"B{row}", int(r.actual_days), BLUE, INT)
    put(dd, f"C{row}", int(r.orders), BLUE, INT)
D1 = 5 + len(dist) - 1
DM, DD, DO = f"Delivery_Data!$A$5:$A${D1}", f"Delivery_Data!$B$5:$B${D1}", f"Delivery_Data!$C$5:$C${D1}"

# ---------------------------------------------------------------- Promise_Planner
pp = wb.create_sheet("Promise_Planner")
widths(pp, [18, 11, 11, 11, 11, 11, 11, 11, 4, 12, 12, 13, 13, 13, 13, 14])
put(pp, "A1", "Delivery promise planner", TITLE)
put(pp, "A2", "Cumulative on-time rate if the promise were 0-6 days (share of orders delivered within the promise).", NOTE)
header(pp, 4, ["Shipping mode"] + [f"Promise {d}d" for d in range(7)])
for i, m in enumerate(MODES):
    r = 5 + i
    put(pp, f"A{r}", f"=Inputs!A{5 + i}", GREEN)
    for d in range(7):
        col = get_column_letter(2 + d)
        put(pp, f"{col}{r}", f'=SUMIFS({DO},{DM},$A{r},{DD},"<="&{d})/SUMIFS({DO},{DM},$A{r})', BLACK, PCT)
header(pp, 4, ["Orders", "Current promise", "On-time now", "Planned promise", "On-time planned",
               "Late orders / month now", "Late orders / month planned"], col=10)
for i, m in enumerate(MODES):
    r = 5 + i
    put(pp, f"J{r}", f"=SUMIFS({DO},{DM},$A{r})", BLACK, INT)
    put(pp, f"K{r}", f"=Inputs!B{5 + i}", GREEN, INT)
    put(pp, f"L{r}", f"=INDEX($B{r}:$H{r},1,K{r}+1)", BLACK, PCT)
    put(pp, f"M{r}", f"=Inputs!C{5 + i}", GREEN, INT)
    put(pp, f"N{r}", f"=INDEX($B{r}:$H{r},1,M{r}+1)", BLACK, PCT)
    put(pp, f"O{r}", f"=J{r}*(1-L{r})/Inputs!$B$11", BLACK, INT)
    put(pp, f"P{r}", f"=J{r}*(1-N{r})/Inputs!$B$11", BLACK, INT)
put(pp, "A9", "All modes", BOLD)
put(pp, "J9", "=SUM(J5:J8)", BOLD, INT)
put(pp, "L9", "=SUMPRODUCT(J5:J8,L5:L8)/J9", BOLD, PCT, OUT_FILL)
put(pp, "N9", "=SUMPRODUCT(J5:J8,N5:N8)/J9", BOLD, PCT, OUT_FILL)
put(pp, "O9", "=SUM(O5:O8)", BOLD, INT, OUT_FILL)
put(pp, "P9", "=SUM(P5:P8)", BOLD, INT, OUT_FILL)

put(pp, "A12", "Shortest promise each mode can keep at the target on-time rate", BOLD)
header(pp, 13, ["Shipping mode", "Target", "Recommended promise (days)", "On-time at that promise", "Current promise"])
for i in range(len(MODES)):
    r = 14 + i
    put(pp, f"A{r}", f"=A{5 + i}", GREEN)
    put(pp, f"B{r}", "=Inputs!$B$10", GREEN, PCT)
    # cumulative rates rise with the promise, so the number of promises below target = shortest promise that meets it
    put(pp, f"C{r}", f'=IF(COUNTIF($B{5 + i}:$H{5 + i},"<"&B{r})>6,"Not reachable",COUNTIF($B{5 + i}:$H{5 + i},"<"&B{r}))',
        BOLD, INT, OUT_FILL)
    put(pp, f"D{r}", f'=IF(ISNUMBER(C{r}),INDEX($B{5 + i}:$H{5 + i},1,C{r}+1),"")', BLACK, PCT)
    put(pp, f"E{r}", f"=K{5 + i}", BLACK, INT)
put(pp, "A19", "Second Class and Standard Class have the same actual delivery times, so Second Class cannot keep a shorter "
               "promise than Standard without a faster carrier service.", NOTE)

ch = BarChart()
ch.type = "col"
ch.grouping = "clustered"
ch.title = "On-time rate: current vs planned promise"
ch.add_data(Reference(pp, min_col=12, min_row=4, max_row=8), titles_from_data=True)
ch.add_data(Reference(pp, min_col=14, min_row=4, max_row=8), titles_from_data=True)
ch.set_categories(Reference(pp, min_col=1, min_row=5, max_row=8))
ch.y_axis.numFmt = '0%'
ch.y_axis.scaling.min = 0
ch.y_axis.scaling.max = 1
ch.roundedCorners = False
ch.title.overlay = False
ch.legend.overlay = False
ch.legend.position = "b"
ch.x_axis.delete = False
ch.y_axis.delete = False
ch.height, ch.width = 7.5, 15
pp.add_chart(ch, "G12")

# ---------------------------------------------------------------- Products (ABC)
pr = wb.create_sheet("Products")
widths(pr, [50, 16, 12, 12, 14, 8])
put(pr, "A1", "Products: sales and ABC class (Jan 2015 - Sep 2017)", TITLE)
put(pr, "A2", "Sorted by sales. Class from cumulative share of sales vs the Inputs thresholds.", NOTE)
header(pr, 4, ["Product", "Sales ($)", "Units", "Share of sales", "Cumulative share", "Class"])
P0 = 5
for i, r in enumerate(prod.itertuples(index=False)):
    row = P0 + i
    put(pr, f"A{row}", r.product_name, BLUE)
    put(pr, f"B{row}", float(r.sales), BLUE, USD)
    put(pr, f"C{row}", int(r.units), BLUE, INT)
P1 = P0 + len(prod) - 1
for row in range(P0, P1 + 1):
    put(pr, f"D{row}", f"=B{row}/SUM($B${P0}:$B${P1})", BLACK, PCT)
    put(pr, f"E{row}", f"=SUM($B${P0}:B{row})/SUM($B${P0}:$B${P1})", BLACK, PCT)
    # a product is A if the share BEFORE it is still under the A threshold (so the product that crosses 80% is A)
    prev = "0" if row == P0 else f"E{row - 1}"
    put(pr, f"F{row}", f'=IF({prev}<Inputs!$B$14,"A",IF({prev}<Inputs!$B$15,"B","C"))', BOLD)
put(pr, "H4", "Class", BOLD)
put(pr, "I4", "Products", BOLD)
put(pr, "J4", "Share of sales", BOLD)
for k, cl in enumerate("ABC"):
    r = 5 + k
    put(pr, f"H{r}", cl, BLUE)
    put(pr, f"I{r}", f'=COUNTIF($F${P0}:$F${P1},H{r})', BLACK, INT)
    put(pr, f"J{r}", f'=SUMIFS($D${P0}:$D${P1},$F${P0}:$F${P1},H{r})', BLACK, PCT)
pr.freeze_panes = "B5"

# ---------------------------------------------------------------- Weekly_Demand
wd = wb.create_sheet("Weekly_Demand")
widths(wd, [50, 12, 10])
put(wd, "A1", f"Weekly units for the top 9 products ({n_weeks} full weeks, zero-filled)", TITLE)
header(wd, 3, ["Product", "Week starting", "Units"])
for i, r in enumerate(weekly.itertuples(index=False)):
    row = 4 + i
    put(wd, f"A{row}", r.product_name, BLUE)
    put(wd, f"B{row}", r.week, BLUE, "yyyy-mm-dd")
    put(wd, f"C{row}", int(r.units), BLUE, INT)
W1 = 4 + len(weekly) - 1
WP, WU = f"Weekly_Demand!$A$4:$A${W1}", f"Weekly_Demand!$C$4:$C${W1}"
wd.freeze_panes = "A4"

# ---------------------------------------------------------------- Reorder_Points
rp = wb.create_sheet("Reorder_Points")
widths(rp, [50, 8, 12, 12, 12, 13, 13, 13])
put(rp, "A1", "Safety stock and reorder point, top 9 products", TITLE)
put(rp, "A2", "Safety stock = z x sd of weekly demand x sqrt(lead time). Reorder point = average weekly demand x lead time + safety stock.", NOTE)
header(rp, 4, ["Product", "Class", "Weeks", "Avg units / week", "Sd units / week", "Coefficient of variation",
               "Safety stock (units)", "Reorder point (units)"])
for i, p in enumerate(TOP):
    r = 5 + i
    put(rp, f"A{r}", p, BLUE)
    put(rp, f"B{r}", f"=INDEX(Products!$F${P0}:$F${P1},MATCH(A{r},Products!$A${P0}:$A${P1},0))", GREEN)
    put(rp, f"C{r}", f"=COUNTIF({WP},A{r})", BLACK, INT)
    put(rp, f"D{r}", f"=AVERAGEIF({WP},A{r},{WU})", BLACK, NUM1)
    put(rp, f"E{r}", f"=SQRT(SUMPRODUCT(({WP}=A{r})*({WU}-D{r})^2)/(C{r}-1))", BLACK, NUM1)
    put(rp, f"F{r}", f"=E{r}/D{r}", BLACK, PCT)
    put(rp, f"G{r}", f"=ROUNDUP(Inputs!$B$18*E{r}*SQRT(Inputs!$B$16),0)", BOLD, INT, OUT_FILL)
    put(rp, f"H{r}", f"=ROUNDUP(D{r}*Inputs!$B$16+G{r},0)", BOLD, INT, OUT_FILL)

for s in wb.worksheets:
    s.sheet_view.showGridLines = s.title in ("Delivery_Data", "Weekly_Demand", "Products")
wb.active = wb.sheetnames.index("Promise_Planner")
wb.save(OUT)
print("wrote", OUT.relative_to(ROOT), "|", len(prod), "products |", len(weekly), "weekly rows |", n_weeks, "weeks")
