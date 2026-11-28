# E-commerce Funnel & A/B Test Analysis (SQL + Python)

Where do online shoppers drop off between viewing a product and buying it? And does a marketing e-mail
actually *cause* more purchases? Two **real public datasets**, SQLite for the funnel and cohort queries,
and Python (SciPy / statsmodels) for the experiment statistics. **No data in this project is simulated.**

![Session funnel](outputs/charts/01_session_funnel.png)

## Questions
1. Where is the biggest drop-off in the view → add-to-cart → purchase funnel?
2. Do returning visitors behave differently from first-time visitors? How well are visitors retained week to week?
3. In a randomized e-mail experiment, did the e-mails increase visits, conversion and revenue? By how much, and how sure are we?
4. How large an effect could the experiment detect, and how many users would a follow-up test need?

## Data
| Dataset | What it is | Size | Used for |
|---|---|---|---|
| [RetailRocket e-commerce dataset](https://www.kaggle.com/datasets/retailrocket/ecommerce-dataset) | Real clickstream from an online store (anonymized IDs), 3 May – 18 Sep 2015 | 2,756,101 events (460 exact duplicates removed), 1,407,580 visitors, 235,061 products, 17,672 orders | Funnel, sessions, cohorts |
| [Hillstrom MineThatData E-Mail Challenge](https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html) | Real randomized test by a retailer: 64,000 recent customers split into Mens E-Mail / Womens E-Mail / No E-Mail, tracked for 2 weeks | 64,000 customers (~21,300 per arm) | A/B test |

No public dataset has both a full funnel and a real experiment, so a separate real experiment is used instead of a
simulated one. RetailRocket has no separate "checkout" event, so its funnel has three steps.

## Method
1. **Load** both CSVs into one SQLite file, `data/ecommerce.db` ([src/01_build_db.py](src/01_build_db.py)). This DB is reused by the AI-engineering track.
2. **Sessionize** 2.76M events into 1,761,675 sessions (30-minute inactivity rule) with SQL window functions `LAG()` and a running `SUM() OVER` ([sql/00_build_sessions.sql](sql/00_build_sessions.sql)).
3. **Funnel and cohort SQL** at three levels (session, visitor, visitor × product in strict time order), plus new vs returning sessions, weekday and monthly trends, weekly cohort retention, and product-level cart rates ([sql/01_funnel.sql](sql/01_funnel.sql)).
4. **A/B statistics** ([src/03_ab_test.py](src/03_ab_test.py)):
   - Sample Ratio Mismatch check (chi-square) and covariate balance
   - Two-proportion z-tests, hand-written and cross-checked against statsmodels
   - Wald CIs for differences and Wilson CIs for rates
   - Bonferroni correction for 4 tests
   - Welch t-test on revenue per customer
   - Power analysis (minimum detectable effect, required sample sizes)
   - Exploratory segment cuts
5. **Recommendations**: [RECOMMENDATIONS.md](RECOMMENDATIONS.md) (1 page).

## Key findings

### Funnel (RetailRocket)
| Level | View → Cart | Cart → Purchase | Overall conversion |
|---|---|---|---|
| Session | 2.50% | 27.2% | 0.81% of sessions |
| Visitor | 2.45% | 29.7% | 0.83% of visitors |
| Visitor × product (strict order) | 2.13% | 36.3% | n/a |

- **The biggest leak is view → cart.** About 97.5% of product-viewing sessions never add anything to the cart.
- **8 of the 25 most-viewed products have a view-to-cart rate under 0.1%** (13,401 views, almost no carts). Others in the top 25 reach 7–12%.
- **Returning sessions convert 3.6x better** than first sessions (1.91% vs 0.54%). They are 20% of sessions but 47% of purchase sessions.
- **Retention is low:** the median cohort keeps 2.0% of its visitors in week 1 and 0.9% in week 4. 64% of buyers bought in their first session, and 9.1% of buyers ordered more than once.
- Weekday sessions convert better than weekend ones (Wed 0.94% vs Sat 0.60%, UTC). Monthly conversion is stable (0.76%–0.85%).

![Returning vs first sessions](outputs/charts/02_new_vs_returning.png)
![Cohort retention](outputs/charts/05_cohort_retention.png)

### A/B test (Hillstrom)
Randomization checks passed: SRM χ² = 0.20, p = 0.90. Past spend, recency and the share of new customers are almost identical across arms.

| Arm | Customers | Visit rate | Conversion | Revenue / customer |
|---|---|---|---|---|
| No E-Mail (control) | 21,306 | 10.62% | 0.573% | $0.65 |
| Mens E-Mail | 21,307 | 18.28% | 1.253% | $1.42 |
| Womens E-Mail | 21,387 | 15.14% | 0.884% | $1.08 |

| Treatment vs control | Conversion lift (95% CI) | Relative lift | z | p |
|---|---|---|---|---|
| Mens E-Mail | +0.68 pp [0.50, 0.86] | +119% | 7.39 | 1.5e-13 |
| Womens E-Mail | +0.31 pp [0.15, 0.47] | +54% | 3.78 | 0.00016 |

- All 4 tests (2 e-mails × visit/conversion) stay significant after Bonferroni (α = 0.0125).
- **Revenue:** the Mens e-mail adds **+$0.77 per customer** (95% CI $0.49–$1.05, Welch p = 1.2e-7), about **$770 per 1,000 e-mails**. The Womens e-mail adds +$0.42 (p = 0.001).
- Mens beat Womens head to head on conversion: +0.37 pp, p = 0.0002.
- **Segment cut (exploratory):** the Womens e-mail had **no detectable effect on menswear-only buyers** (+0.06 pp, p = 0.56). The Mens e-mail lifted every segment.
- **Power:** with 21,306 per arm and a 0.57% baseline, the test could detect conversion lifts of **+0.22 pp (+39% relative)** at 80% power. Detecting a +10% lift would need about **286,000 customers per arm**.

![A/B lift](outputs/charts/07_ab_lift_ci.png)
![Sample size](outputs/charts/08_sample_size_curve.png)

## Recommendations (short version)
1. Make the Mens e-mail the default campaign.
2. Stop sending the Womens e-mail to menswear-only buyers. Confirm this with a pre-registered follow-up test (about 49k per arm for a 25% lift).
3. Fix the top of the funnel: audit high-traffic, near-zero-cart product pages.
4. Test cart and browse reminder e-mails to bring visitors back.

Full version: [RECOMMENDATIONS.md](RECOMMENDATIONS.md).

## Limitations
- The two datasets come from different businesses. The funnel and A/B findings are not one company's story.
- RetailRocket timestamps are UTC and the store's location is unknown, so weekday effects may be shifted.
- A few RetailRocket visitor IDs look like bots or resellers (thousands of events each). They have a negligible effect on totals.
- Segment results were not pre-registered. Treat them as hypotheses.
- Returning-visitor conversion is a correlation, not a causal effect.

## How to run (Windows / PowerShell)
```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python src\00_download_data.py   # ~100 MB download, checks row counts
.venv\Scripts\python src\01_build_db.py        # builds data\ecommerce.db (~280 MB, ~1.5 min)
.venv\Scripts\python src\02_funnel.py          # funnel + cohort SQL, charts (~3 min)
.venv\Scripts\python src\03_ab_test.py         # A/B statistics + charts (seconds)
```
Results are written to `outputs/`: one CSV per query, `funnel_summary.json`, `ab_results.json`, and charts in `outputs/charts/`.
The raw data and the database are not committed (GitHub's file limit is 100 MB). The scripts rebuild them.

## Project structure
```
data/raw/            downloaded CSVs (git-ignored)
data/ecommerce.db    SQLite database (git-ignored)
sql/                 session build, funnel/cohort queries, A/B summary queries
src/                 Python scripts 00-03, shared chart style, SQL runner
outputs/             query results (CSV/JSON) and charts
STUDY_GUIDE.md       concepts, formulas, interview Q&A, 2-minute pitch
RECOMMENDATIONS.md   one-page business write-up
```

## Resume bullets (from the real results above)
- Built an e-commerce funnel analysis in **SQL (SQLite)** on 2.76M real clickstream events. Used **window functions (LAG, running SUM)** to sessionize 1.76M visits and found that 97.5% of product-viewing sessions never add to cart, while returning sessions convert 3.6x better than first visits.
- Analyzed a real randomized e-mail **A/B test (64,000 customers)** in **Python (SciPy, statsmodels)**. Ran SRM and balance checks, two-proportion z-tests, 95% CIs and a Bonferroni correction. Showed the men's e-mail lifted conversion from 0.57% to 1.25% (p < 1e-12) and revenue by $0.77 per customer (~$770 per 1,000 e-mails).
- Ran a **power and sample-size analysis** (MDE +39% at n = 21k per arm; ~286k per arm needed for a 10% lift). Wrote a 1-page recommendation to roll out the winning e-mail, stop a variant with no measurable effect on one segment, and fix 8 high-traffic products with under 0.1% cart rates.

*Built November 2026 by Pranav Narula.*
