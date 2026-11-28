"""What predicts a late order? Compare logistic-regression models with and without shipping mode.

If geography, customer type, product or timing mattered, adding them would raise the AUC above the
shipping-mode-only model. 5-fold cross-validated ROC AUC on the order-level table (sql/02_orders.sql).

Usage:  python src/drivers.py
Output: data/processed/driver_models.csv, images/05_driver_models.png
"""
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder

sys.path.insert(0, str(Path(__file__).resolve().parent))
import db  # noqa: E402

con = db.connect()
df = con.sql("""SELECT is_late, shipping_mode, market, order_region, customer_segment, payment_type,
                       main_category, CAST(month(order_date) AS VARCHAR) AS month_of_year,
                       CAST(dayofweek(order_date) AS VARCHAR) AS weekday,
                       CASE WHEN units >= 5 THEN '5+' ELSE CAST(units AS VARCHAR) END AS units
                FROM orders""").df()

OTHER = ["market", "order_region", "customer_segment", "payment_type", "main_category", "month_of_year",
         "weekday", "units"]
SETS = {
    "Shipping mode only": ["shipping_mode"],
    "Everything except shipping mode": OTHER,
    "Shipping mode + everything else": ["shipping_mode"] + OTHER,
}
cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
rows = []
for name, cols in SETS.items():
    model = make_pipeline(OneHotEncoder(handle_unknown="ignore", min_frequency=50),
                          LogisticRegression(max_iter=2000))
    auc = cross_val_score(model, df[cols], df["is_late"], cv=cv, scoring="roc_auc")
    rows.append({"model": name, "features": len(cols), "auc_mean": round(auc.mean(), 4), "auc_sd": round(auc.std(), 4)})
    print(f"{name:35s} AUC {auc.mean():.4f} ± {auc.std():.4f}")
res = pd.DataFrame(rows)
out = db.ROOT / "data" / "processed"
out.mkdir(parents=True, exist_ok=True)
res.to_csv(out / "driver_models.csv", index=False)

plt.rcParams.update({"figure.dpi": 150, "axes.spines.top": False, "axes.spines.right": False, "font.size": 10})
fig, ax = plt.subplots(figsize=(8, 3.2))
colors = ["#1f4e79", "#b9b9b9", "#1f4e79"]
ax.barh(res["model"][::-1], res["auc_mean"][::-1], color=colors[::-1])
for y, v in enumerate(res["auc_mean"][::-1]):
    ax.text(v + 0.005, y, f"{v:.3f}", va="center", fontsize=9)
ax.axvline(0.5, color="black", lw=0.8, ls="--")
ax.text(0.505, 2.45, "0.5 = coin flip", fontsize=8)
ax.set_xlim(0.45, 0.9)
ax.set_xlabel("Cross-validated ROC AUC for predicting a late order")
ax.set_title("Shipping mode explains late delivery; nothing else adds signal", loc="left", fontweight="bold")
fig.tight_layout(); fig.savefig(db.ROOT / "images" / "05_driver_models.png"); plt.close(fig)
