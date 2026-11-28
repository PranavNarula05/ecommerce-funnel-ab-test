"""
Step 3: A/B test statistics on the Hillstrom e-mail experiment (real, randomized).

What it does, in order:
  1. SQL summaries per arm (sql/02_ab_test.sql)
  2. Sample Ratio Mismatch (SRM) check - did randomization split users evenly?
  3. Two-proportion z-test for each e-mail vs control, on visit rate and conversion rate
     (written out by hand, then cross-checked with statsmodels)
  4. 95% confidence intervals for each rate and for the difference
  5. Welch t-test on revenue per customer
  6. Power / sample size: what effect could this test detect? how many users would we need?
  7. Charts + outputs/ab_results.json

Run:  .venv\\Scripts\\python src\\03_ab_test.py
"""
import json
import sqlite3

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.power import NormalIndPower
from statsmodels.stats.proportion import (confint_proportions_2indep, proportion_confint,
                                          proportion_effectsize, proportions_ztest)

import chart_style as cs
from sqlrunner import DB_PATH, OUT, ROOT, run_sql_file

CHARTS = OUT / "charts"
ALPHA = 0.05
N_TESTS = 4                       # 2 treatments x 2 metrics -> Bonferroni-corrected alpha
ALPHA_BONF = ALPHA / N_TESTS
CONTROL = "No E-Mail"
TREATMENTS = ["Mens E-Mail", "Womens E-Mail"]
cs.apply()


def two_proportion_ztest(x1, n1, x2, n2):
    """
    Hand-written two-proportion z-test.  H0: p1 == p2.
      p_pool = (x1 + x2) / (n1 + n2)         <- under H0 both groups share one rate
      SE     = sqrt(p_pool (1 - p_pool) (1/n1 + 1/n2))
      z      = (p1 - p2) / SE
      p      = 2 * (1 - Phi(|z|))            <- two-sided
    """
    p1, p2 = x1 / n1, x2 / n2
    p_pool = (x1 + x2) / (n1 + n2)
    se = np.sqrt(p_pool * (1 - p_pool) * (1 / n1 + 1 / n2))
    z = (p1 - p2) / se
    p_value = 2 * (1 - stats.norm.cdf(abs(z)))
    return z, p_value


def diff_ci(x1, n1, x2, n2, conf=0.95):
    """CI for p1 - p2 (Wald, unpooled SE - each group keeps its own rate)."""
    p1, p2 = x1 / n1, x2 / n2
    se = np.sqrt(p1 * (1 - p1) / n1 + p2 * (1 - p2) / n2)
    zcrit = stats.norm.ppf(1 - (1 - conf) / 2)
    d = p1 - p2
    return d - zcrit * se, d + zcrit * se


def main():
    CHARTS.mkdir(parents=True, exist_ok=True)
    r = run_sql_file(ROOT / "sql" / "02_ab_test.sql")
    arms = r["ab_by_arm"].set_index("arm")
    print(arms.to_string(), "\n")
    print(r["balance_check"].to_string(), "\n")

    with sqlite3.connect(DB_PATH) as con:
        df = pd.read_sql_query("SELECT segment, visit, conversion, spend FROM hillstrom", con)

    results = {"arms": arms.reset_index().to_dict(orient="records")}

    # ---------- SRM check ----------
    # Expect 1/3 of customers in each arm. Chi-square goodness-of-fit test.
    observed = arms["customers"].values
    chi2, srm_p = stats.chisquare(observed)
    results["srm"] = {"chi2": round(chi2, 3), "p_value": round(srm_p, 4),
                      "verdict": "OK (no evidence of uneven split)" if srm_p > 0.01 else "SRM PROBLEM"}
    print("SRM check:", results["srm"], "\n")

    # ---------- proportion tests ----------
    rows = []
    c = arms.loc[CONTROL]
    for t in TREATMENTS:
        a = arms.loc[t]
        for metric, col in [("visit", "visitors"), ("conversion", "buyers")]:
            x1, n1, x2, n2 = int(a[col]), int(a.customers), int(c[col]), int(c.customers)
            z, p = two_proportion_ztest(x1, n1, x2, n2)
            z_sm, p_sm = proportions_ztest([x1, x2], [n1, n2])           # cross-check
            assert abs(z - z_sm) < 1e-9, "hand-written z-test disagrees with statsmodels"
            lo, hi = diff_ci(x1, n1, x2, n2)
            lo_sm, hi_sm = confint_proportions_2indep(x1, n1, x2, n2, method="wald")
            assert abs(lo - lo_sm) < 1e-9
            p1, p2 = x1 / n1, x2 / n2
            rows.append({
                "treatment": t, "metric": metric,
                "treat_rate_pct": round(100 * p1, 3), "control_rate_pct": round(100 * p2, 3),
                "diff_pp": round(100 * (p1 - p2), 3),
                "diff_ci95_pp": [round(100 * lo, 3), round(100 * hi, 3)],
                "relative_lift_pct": round(100 * (p1 / p2 - 1), 1),
                "z": round(z, 2), "p_value": float(f"{p:.3g}"),
                "significant_bonferroni": bool(p < ALPHA_BONF),
            })
    tests = pd.DataFrame(rows)
    results["proportion_tests"] = rows
    print(tests.to_string(), "\n")

    # 95% CI for each arm's own conversion rate (Wilson interval - better than Wald for small p)
    arm_ci = {}
    for arm, row in arms.iterrows():
        for metric, col in [("visit", "visitors"), ("conversion", "buyers")]:
            lo, hi = proportion_confint(int(row[col]), int(row.customers), method="wilson")
            arm_ci[(arm, metric)] = (lo, hi)

    # ---------- revenue per customer (Welch t-test) ----------
    rev = []
    ctrl_spend = df.loc[df.segment == CONTROL, "spend"]
    for t in TREATMENTS:
        ts = df.loc[df.segment == t, "spend"]
        tstat, p = stats.ttest_ind(ts, ctrl_spend, equal_var=False)
        diff = ts.mean() - ctrl_spend.mean()
        se = np.sqrt(ts.var(ddof=1) / len(ts) + ctrl_spend.var(ddof=1) / len(ctrl_spend))
        rev.append({"treatment": t, "rev_per_customer": round(ts.mean(), 4),
                    "control_rev_per_customer": round(ctrl_spend.mean(), 4),
                    "diff": round(diff, 4), "diff_ci95": [round(diff - 1.96 * se, 4), round(diff + 1.96 * se, 4)],
                    "t": round(tstat, 2), "p_value": float(f"{p:.3g}"),
                    "extra_revenue_per_1000_emails": round(1000 * diff, 0)})
    results["revenue_tests"] = rev
    print(pd.DataFrame(rev).to_string(), "\n")

    # ---------- power & sample size ----------
    power = NormalIndPower()
    n_per_arm = int(arms.loc[CONTROL, "customers"])
    base_conv = arms.loc[CONTROL, "buyers"] / arms.loc[CONTROL, "customers"]
    # (a) smallest absolute lift in conversion detectable with 80% power at this sample size
    h_mde = power.solve_power(nobs1=n_per_arm, alpha=ALPHA, power=0.8, ratio=1.0)
    # convert Cohen's h back to a proportion:  h = 2*asin(sqrt(p1)) - 2*asin(sqrt(p0))
    p_mde = np.sin(np.arcsin(np.sqrt(base_conv)) + h_mde / 2) ** 2
    # (b) achieved power for the observed conversion effects
    achieved = {}
    for t in TREATMENTS:
        pt = arms.loc[t, "buyers"] / arms.loc[t, "customers"]
        h = proportion_effectsize(pt, base_conv)
        achieved[t] = round(power.power(effect_size=h, nobs1=n_per_arm, alpha=ALPHA, ratio=1.0), 3)
    # (c) users needed per arm to detect a 10%, 25%, 50% relative lift on conversion
    needed = {}
    for rel in [0.10, 0.25, 0.50]:
        h = proportion_effectsize(base_conv * (1 + rel), base_conv)
        needed[f"{int(rel * 100)}pct_lift"] = int(np.ceil(power.solve_power(effect_size=h, alpha=ALPHA, power=0.8)))
    results["power"] = {
        "n_per_arm": n_per_arm, "control_conversion_pct": round(100 * base_conv, 3),
        "mde_conversion_abs_pp": round(100 * (p_mde - base_conv), 3),
        "mde_conversion_relative_pct": round(100 * (p_mde / base_conv - 1), 1),
        "achieved_power_conversion": achieved,
        "n_per_arm_needed_80pct_power": needed,
    }
    print("Power:", json.dumps(results["power"], indent=2), "\n")

    # ---------- exploratory segment cut ----------
    seg = r["ab_by_past_category"]
    results["by_past_category"] = seg.to_dict(orient="records")
    print(seg.to_string(), "\n")

    # Extra comparisons used in the recommendations (exploratory, not pre-registered):
    #   (a) Mens vs Womens e-mail head to head
    #   (b) each e-mail vs control inside each past-purchase segment
    extra = []
    m, w = arms.loc["Mens E-Mail"], arms.loc["Womens E-Mail"]
    z, p = two_proportion_ztest(int(m.buyers), int(m.customers), int(w.buyers), int(w.customers))
    lo, hi = diff_ci(int(m.buyers), int(m.customers), int(w.buyers), int(w.customers))
    extra.append({"comparison": "Mens vs Womens e-mail (all customers)", "diff_pp": round(100 * (m.buyers / m.customers - w.buyers / w.customers), 3),
                  "diff_ci95_pp": [round(100 * lo, 3), round(100 * hi, 3)], "z": round(z, 2), "p_value": float(f"{p:.3g}")})
    s = seg.set_index(["past_purchases", "arm"])
    for grp in ["mens only", "womens only", "both"]:
        ctrl = s.loc[(grp, CONTROL)]
        for t in TREATMENTS:
            tr = s.loc[(grp, t)]
            z, p = two_proportion_ztest(int(tr.buyers), int(tr.customers), int(ctrl.buyers), int(ctrl.customers))
            lo, hi = diff_ci(int(tr.buyers), int(tr.customers), int(ctrl.buyers), int(ctrl.customers))
            extra.append({"comparison": f"{t} vs control | past buyers: {grp}",
                          "diff_pp": round(tr.conversion_rate_pct - ctrl.conversion_rate_pct, 3),
                          "diff_ci95_pp": [round(100 * lo, 3), round(100 * hi, 3)], "z": round(z, 2), "p_value": float(f"{p:.3g}")})
    results["exploratory_tests"] = extra
    print(pd.DataFrame(extra).to_string(), "\n")

    (OUT / "ab_results.json").write_text(json.dumps(results, indent=2, default=float))
    tests.to_csv(OUT / "ab_proportion_tests.csv", index=False)

    # ---------- charts ----------
    order = [CONTROL] + TREATMENTS
    colors = [cs.GREY, cs.BLUE, cs.ORANGE]
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.6))
    for ax, metric, col, title in [(axes[0], "visit", "visit_rate_pct", "Visit rate (2 weeks)"),
                                   (axes[1], "conversion", "conversion_rate_pct", "Conversion rate (2 weeks)")]:
        vals = [arms.loc[a, col] for a in order]
        err = np.array([[100 * (arms.loc[a, col] / 100 - arm_ci[(a, metric)][0]) for a in order],
                        [100 * (arm_ci[(a, metric)][1] - arms.loc[a, col] / 100) for a in order]])
        ax.bar(order, vals, color=colors, width=0.55, yerr=err, capsize=4,
               error_kw={"elinewidth": 1.2, "ecolor": cs.TEXT2})
        for i, v in enumerate(vals):
            ax.text(i, v + err[1][i] + max(vals) * 0.02, f"{v:.2f}%", ha="center", fontsize=9)
        ax.set_title(title)
        ax.set_ylim(0, max(vals) * 1.25)
        ax.grid(axis="x", visible=False)
    axes[0].set_ylabel("% of customers (95% CI)")
    fig.suptitle("Hillstrom e-mail test: both e-mails beat no e-mail", x=0.01, ha="left", fontweight="bold")
    fig.tight_layout()
    fig.savefig(CHARTS / "06_ab_rates_by_arm.png")
    plt.close(fig)

    # lift (difference vs control) with 95% CI
    fig, ax = plt.subplots(figsize=(7.5, 3))
    labels, mids, los, his, cols = [], [], [], [], []
    for row in rows:
        labels.append(f"{row['treatment']} - {row['metric']}")
        mids.append(row["diff_pp"]); los.append(row["diff_ci95_pp"][0]); his.append(row["diff_ci95_pp"][1])
        cols.append(cs.BLUE if row["treatment"] == "Mens E-Mail" else cs.ORANGE)
    y = np.arange(len(labels))[::-1]
    for yi, m, lo, hi, cl in zip(y, mids, los, his, cols):
        ax.plot([lo, hi], [yi, yi], color=cl, lw=2)
        ax.plot(m, yi, "o", color=cl, ms=8)
        ax.text(hi + 0.1, yi, f"+{m:.2f} pp  [{lo:.2f}, {hi:.2f}]", va="center", fontsize=9)
    ax.axvline(0, color=cs.TEXT2, lw=1)
    ax.set_yticks(y, labels)
    ax.set_xlim(min(0, min(los)) - 0.3, max(his) + 3.2)
    ax.set_xlabel("Difference vs No E-Mail (percentage points, 95% CI)")
    ax.grid(axis="y", visible=False)
    ax.set_title("Treatment effect vs control: no interval crosses zero")
    fig.savefig(CHARTS / "07_ab_lift_ci.png")
    plt.close(fig)

    # power curve: sample size needed per arm vs relative lift we want to detect
    rels = np.linspace(0.05, 0.8, 60)
    ns = [power.solve_power(effect_size=proportion_effectsize(base_conv * (1 + x), base_conv),
                            alpha=ALPHA, power=0.8) for x in rels]
    fig, ax = plt.subplots(figsize=(7, 3.4))
    ax.plot(100 * rels, ns, color=cs.BLUE, lw=2)
    ax.axhline(n_per_arm, color=cs.ORANGE, lw=1.5, ls="--")
    ax.text(60, n_per_arm * 1.25, f"this test: {n_per_arm:,} per arm", color=cs.TEXT, fontsize=9)
    ax.set_yscale("log")
    ax.set_xlabel(f"Relative lift in conversion to detect (baseline {100 * base_conv:.2f}%)")
    ax.set_ylabel("Customers needed per arm (log)")
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.set_title("Sample size for 80% power, alpha = 0.05")
    fig.savefig(CHARTS / "08_sample_size_curve.png")
    plt.close(fig)
    print("Charts saved to", CHARTS)


if __name__ == "__main__":
    main()
