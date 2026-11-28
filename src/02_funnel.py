"""
Step 2: funnel + cohort analysis on the RetailRocket data.

1. Runs every query in sql/01_funnel.sql against data/ecommerce.db
2. Saves each result to outputs/<query_name>.csv
3. Draws the charts in outputs/charts/
4. Prints the headline numbers (used in README.md)

Run:  .venv\\Scripts\\python src\\02_funnel.py      (takes ~3 minutes: 2.7M rows)
"""
import json
import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

import chart_style as cs
from sqlrunner import OUT, ROOT, run_sql_file

CHARTS = OUT / "charts"
cs.apply()


def funnel_chart(sf: pd.Series):
    """Horizontal bar funnel for sessions. Each label shows count and % of previous step.
    The last step only counts purchase sessions that ALSO had an add-to-cart, so each
    bar is a subset of the one above it (a true funnel)."""
    steps = ["All sessions", "Viewed a product", "Added to cart", "Carted and purchased"]
    vals = [sf.sessions, sf.sessions_with_view, sf.sessions_with_cart, sf.sessions_with_cart_and_purchase]
    fig, ax = plt.subplots(figsize=(8, 3.4))
    y = np.arange(len(steps))[::-1]
    ax.barh(y, vals, color=cs.BLUE, height=0.55)
    for i, v in enumerate(vals):
        note = "" if i == 0 else f"  ({100 * v / vals[i - 1]:.1f}% of previous step)"
        ax.text(v + vals[0] * 0.01, y[i], f"{v:,.0f}{note}", va="center", fontsize=9, color=cs.TEXT)
    ax.set_yticks(y, steps)
    ax.set_xlim(0, vals[0] * 1.45)
    ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda x, _: f"{x / 1e6:.1f}M"))
    ax.grid(axis="y", visible=False)
    ax.set_title("Session funnel: only 2.5% of product-viewing sessions add to cart")
    ax.set_xlabel("Sessions (May-Sep 2015, RetailRocket)")
    fig.savefig(CHARTS / "01_session_funnel.png")
    plt.close(fig)


def new_vs_returning_chart(df: pd.DataFrame):
    fig, ax = plt.subplots(figsize=(6, 3))
    colors = [cs.GREY, cs.BLUE]
    ax.bar(df.visitor_type, df.conversion_pct, color=colors, width=0.5)
    for i, v in enumerate(df.conversion_pct):
        ax.text(i, v + 0.04, f"{v:.2f}%", ha="center", fontsize=10)
    ax.set_ylabel("Sessions ending in a purchase (%)")
    ax.set_ylim(0, df.conversion_pct.max() * 1.25)
    ax.grid(axis="x", visible=False)
    ratio = df.conversion_pct.iloc[1] / df.conversion_pct.iloc[0]
    ax.set_title(f"Returning sessions convert {ratio:.1f}x better than first sessions")
    fig.savefig(CHARTS / "02_new_vs_returning.png")
    plt.close(fig)


def weekday_chart(df: pd.DataFrame):
    names = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
    fig, ax = plt.subplots(figsize=(7, 3))
    weekend = df.weekday_num.isin([0, 6])
    ax.bar([names[i] for i in df.weekday_num], df.conversion_pct,
           color=np.where(weekend, cs.ORANGE, cs.BLUE), width=0.6)
    for i, v in enumerate(df.conversion_pct):
        ax.text(i, v + 0.015, f"{v:.2f}%", ha="center", fontsize=9)
    ax.set_ylabel("Session conversion (%)")
    ax.set_ylim(0, df.conversion_pct.max() * 1.2)
    ax.grid(axis="x", visible=False)
    ax.set_title("Weekend sessions convert less (orange = Sat/Sun, UTC)")
    fig.savefig(CHARTS / "03_weekday_conversion.png")
    plt.close(fig)


def monthly_chart(df: pd.DataFrame):
    fig, ax = plt.subplots(figsize=(7, 3))
    ax.plot(df.month, df.conversion_pct, color=cs.BLUE, lw=2, marker="o", ms=7)
    for x, v in zip(df.month, df.conversion_pct):
        ax.text(x, v + 0.014, f"{v:.2f}%", ha="center", fontsize=9)
    ax.set_ylim(0.6, 1.0)
    ax.set_ylabel("Session conversion (%)")
    ax.set_title("Conversion is stable month to month (Sep = partial month)")
    fig.savefig(CHARTS / "04_monthly_conversion.png")
    plt.close(fig)


def complete_cohort_cells(df: pd.DataFrame, total_weeks: float) -> pd.DataFrame:
    """
    Keep only cohort cells we could fully observe. A visitor first seen in cohort week c can be
    up to c+1 weeks after the data start, so their "week k" ends by week c+k+2. If that is past the
    end of the data, the cell is cut short (right-censored) and would look falsely low.
    """
    return df[df.cohort_week + df.weeks_since_first + 2 <= total_weeks]


def cohort_heatmap(df: pd.DataFrame):
    pivot = df.pivot(index="cohort_week", columns="weeks_since_first", values="retention_pct")
    pivot = pivot.drop(columns=0)                # week 0 is always 100%, hide it
    pivot = pivot.dropna(how="all")
    fig, ax = plt.subplots(figsize=(6, 7))
    im = ax.imshow(pivot.values, cmap="Blues", aspect="auto", vmin=0, vmax=np.nanmax(pivot.values))
    for (r, c), v in np.ndenumerate(pivot.values):
        if not np.isnan(v):
            ax.text(c, r, f"{v:.1f}", ha="center", va="center", fontsize=7.5,
                    color="white" if v > np.nanmax(pivot.values) * 0.6 else cs.TEXT)
    ax.set_xticks(range(pivot.shape[1]), [f"Week {c}" for c in pivot.columns])
    ax.set_yticks(range(pivot.shape[0]), [f"Cohort {int(i)}" for i in pivot.index], fontsize=8)
    ax.grid(False)
    ax.set_title("Weekly cohort retention (% of visitors who came back)")
    fig.colorbar(im, ax=ax, shrink=0.6, label="% of cohort active")
    fig.savefig(CHARTS / "05_cohort_retention.png")
    plt.close(fig)


def main():
    CHARTS.mkdir(parents=True, exist_ok=True)
    if "--cached" in sys.argv:
        # re-use the CSVs saved by a previous run (fast: skips the 3-minute SQL step)
        r = {f.stem: pd.read_csv(f) for f in OUT.glob("*.csv")}
    else:
        r = run_sql_file(ROOT / "sql" / "01_funnel.sql")

    sf = r["session_funnel"].iloc[0]
    funnel_chart(sf)
    new_vs_returning_chart(r["new_vs_returning"])
    weekday_chart(r["weekday_conversion"])
    monthly_chart(r["monthly_trend"])
    ov = r["overview"].iloc[0]
    total_weeks = (pd.Timestamp(ov.last_event) - pd.Timestamp(ov.first_event)).total_seconds() / (7 * 86400)
    coh = complete_cohort_cells(r["weekly_cohort_retention"], total_weeks)
    cohort_heatmap(coh)

    # ---------- headline numbers ----------
    vf = r["visitor_funnel"].iloc[0]
    of = r["ordered_item_funnel"].iloc[0]
    bb = r["buyer_behaviour"].iloc[0]
    nr = r["new_vs_returning"].set_index("visitor_type")
    wk1 = coh[coh.weeks_since_first == 1]                                    # coh = complete cells only
    wk4 = coh[coh.weeks_since_first == 4]
    top = r["top_items_cart_rate"]

    summary = {
        "date_range": f"{ov.first_event[:10]} to {ov.last_event[:10]}",
        "events": int(ov.total_events), "visitors": int(ov.visitors), "items": int(ov["items"]),
        "orders": int(ov.orders), "sessions": int(sf.sessions),
        "session_view_to_cart_pct": float(sf.view_to_cart_pct),
        "session_cart_to_purchase_pct": float(sf.cart_to_purchase_pct),
        "purchase_sessions_without_cart_event": int(sf.sessions_with_purchase - sf.sessions_with_cart_and_purchase),
        "session_conversion_pct": float(sf.session_conversion_pct),
        "visitor_conversion_pct": round(100 * vf.visitors_purchased_any / vf.visitors_total, 3),
        "visitor_view_to_cart_pct": round(100 * vf.visitors_viewed_and_carted / vf.visitors_viewed, 2),
        "visitor_cart_to_purchase_pct": round(100 * vf.visitors_viewed_carted_purchased / vf.visitors_viewed_and_carted, 2),
        "ordered_pair_view_to_cart_pct": round(100 * of.pairs_view_then_cart / of.pairs_viewed, 2),
        "ordered_pair_cart_to_buy_pct": round(100 * of.pairs_view_cart_buy / of.pairs_view_then_cart, 2),
        "first_session_conv_pct": float(nr.loc["first session", "conversion_pct"]),
        "returning_session_conv_pct": float(nr.loc["returning (2nd+ session)", "conversion_pct"]),
        "returning_share_of_sessions_pct": round(100 * nr.loc["returning (2nd+ session)", "sessions"] / sf.sessions, 1),
        "returning_share_of_purchase_sessions_pct": round(100 * nr.loc["returning (2nd+ session)", "purchase_sessions"] / sf.sessions_with_purchase, 1),
        "buyers": int(bb.buyers), "repeat_buyer_pct": float(bb.repeat_buyer_pct),
        "bought_in_first_session_pct": float(bb.bought_in_first_session_pct),
        "complete_cohorts_week1": int(wk1.cohort_week.nunique()),
        "week1_retention_median_pct": float(wk1.retention_pct.median()),
        "week4_retention_median_pct": float(wk4.retention_pct.median()),
        "top25_items_with_cart_rate_under_0.1pct": int((top.view_to_cart_pct < 0.1).sum()),
        "top25_items_views_with_cart_rate_under_0.1pct": int(top.loc[top.view_to_cart_pct < 0.1, "views"].sum()),
    }
    (OUT / "funnel_summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
