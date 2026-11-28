# STUDY GUIDE: E-commerce Funnel & A/B Test

Read this before any interview where this project is on your resume. Every number here
comes from the scripts in `src/`, so if you re-run them you get the same numbers.

---

## 1. What the project does (in plain words)

1. **Download** two real public datasets (`src/00_download_data.py`).
2. **Load** them into one SQLite database file, `data/ecommerce.db` (`src/01_build_db.py`).
3. **Funnel analysis in SQL**: how many people go view → add to cart → purchase, where they drop off,
   and whether returning visitors behave differently (`sql/01_funnel.sql`, run by `src/02_funnel.py`).
4. **A/B test statistics in Python**: did sending an e-mail really increase visits, purchases and
   revenue, or could it be luck? (`sql/02_ab_test.sql` + `src/03_ab_test.py`).
5. **Write up** what a business should do (`RECOMMENDATIONS.md`).

### Why two datasets?
No free public dataset has both a full shopping funnel *and* a real randomized experiment.
Rather than fake an A/B test, the project uses:
- **RetailRocket**: a real online store's clickstream (2.76M events, May–Sep 2015) → funnel and cohorts.
- **Hillstrom (MineThatData)**: a real retailer's randomized e-mail experiment (64,000 customers) → A/B test.

If asked "why not simulate the A/B test on the funnel data?": *"Simulated results just show the
numbers I put in. With a real experiment, the stats actually tell us something."*

---

## 2. SQL concepts used (with the exact place they appear)

| Concept | What it means | Where |
|---|---|---|
| `GROUP BY` + aggregates | Collapse many rows into one per group (`COUNT`, `SUM`, `AVG`, `MIN`, `MAX`) | every query |
| Conditional aggregation | `SUM(event = 'view')` or `MAX(CASE WHEN ... THEN 1 ELSE 0 END)` counts only matching rows. In SQLite `event = 'view'` is 1 or 0 | `visitor_funnel`, `00_build_sessions.sql` |
| `COUNT(DISTINCT x)` | Count unique values (unique visitors, unique orders) | `overview` |
| CTE (`WITH name AS (...)`) | A named temporary result you can query like a table. Makes long queries readable | most queries |
| `JOIN ... USING (col)` | Combine two tables on a shared column | `weekly_cohort_retention`, `buyer_behaviour` |
| `HAVING` | Like `WHERE` but filters *after* `GROUP BY` (e.g. only items with 1,000+ views) | `top_items_cart_rate` |
| `LAG()` window function | Value from the *previous row* in the same partition. Used to get the time since the visitor's last event | `00_build_sessions.sql` |
| Running `SUM() OVER (... ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)` | Cumulative sum: adds up the "new session" flags to number each session | `00_build_sessions.sql` |
| `RANK() OVER (ORDER BY ...)` | Ranks rows. Ties get the same rank (vs `ROW_NUMBER`, which never ties; `DENSE_RANK`, which leaves no gaps) | `heavy_visitors` |
| `strftime()` / `unixepoch` | SQLite date functions: turn milliseconds into a month or weekday | `monthly_trend`, `weekday_conversion` |
| Indexes | `CREATE INDEX` on `(visitor_id, ts_ms)` makes the per-visitor window queries much faster | `01_build_db.py` |

### Sessionization (the most "senior" SQL in the project)
A **session** = one visit. Rule: if a visitor has done nothing for **30 minutes**, the next event starts
a new session.
```sql
LAG(ts_ms) OVER (PARTITION BY visitor_id ORDER BY ts_ms)   -- time of the previous event
CASE WHEN prev_ts IS NULL OR ts_ms - prev_ts > 1800000 THEN 1 ELSE 0 END  -- 1 = new session
SUM(is_new) OVER (PARTITION BY visitor_id ORDER BY ts_ms ...)            -- session number 1,2,3...
```
`PARTITION BY` = "restart the calculation for each visitor". `ORDER BY` inside `OVER` = "in time order".

**Window function vs GROUP BY:** `GROUP BY` collapses rows into one per group. A window function keeps
every row and adds a calculated column next to it.

---

## 3. Funnel metrics: definitions you must be able to say out loud

- **Funnel**: the ordered steps to a goal. Here: view → add to cart → purchase.
  (RetailRocket has no separate "checkout" event, so the funnel has 3 steps, not 4.)
- **Step conversion rate** = users at step N / users at step N-1. Example: cart → purchase.
- **Overall conversion rate** = purchasers / everyone who entered the funnel.
- **Drop-off** = 1 − step conversion rate.
- **Three levels of "user"**, which give different numbers (know why):
  - *Session level*: 2.50% of sessions with a view had an add-to-cart. 0.81% of sessions had a purchase.
  - *Visitor level*: 0.83% of unique visitors ever purchased.
  - *Visitor + product, in strict time order*: 2.13% of viewed (visitor, product) pairs were later carted,
    and 36.3% of those were later bought.
  Each level answers a different question. Sessions: "how good is one visit?" Visitors: "how good
  are we at turning people into customers?" Product pairs: "how good are our product pages?"
- **Cohort**: a group of users who started in the same period (here: the same week). **Retention** =
  % of a cohort still active N weeks later. Cohorts let you compare like with like over time.
- **Data caveats**: (1) Timestamps are UTC and the store's country is not disclosed, so weekday
  effects may be shifted. (2) A few visitor IDs have thousands of events (one has 559 purchase events),
  probably resellers or bots. These are tiny compared with 1.4M visitors, but worth mentioning.
  (3) 2,219 product purchases had no recorded view (e.g. bought from the cart or via direct links), and
  2,365 purchase sessions had no add-to-cart in the same session (the cart was filled in an earlier
  session). So the funnel chart's last bar counts only sessions that carted *and* purchased (11,932).
- **Censoring in cohorts** (a good thing to mention in interviews):
  *Right-censoring*: late cohorts have not had 4 weeks yet, so those cells are hidden instead of shown
  as falsely low numbers. *Left-censoring*: "cohort 0" includes people who visited before the data
  starts (May 2015), so it looks more loyal (3.8% week-1 retention vs a median of 2.0%).

---

## 4. A/B testing statistics

### The setup
- **Control** = No E-Mail. **Treatments** = Mens E-Mail, Womens E-Mail. About 21,300 customers each,
  **randomly assigned**. Random assignment is what lets us say the e-mail *caused* the difference.
- **Metrics**: visit (0/1), conversion (0/1), spend ($), measured over 2 weeks.

### Step 1: sanity checks before looking at results
- **Sample Ratio Mismatch (SRM)**: do the arm sizes match the planned 1/3 split? Chi-square
  goodness-of-fit: χ² = 0.20, p = 0.90 → fine. (A tiny p-value here would mean broken
  assignment, and you should not trust the results.)
- **Covariate balance**: past spend, recency, % new customers are almost identical across arms
  (e.g. avg past spend $240.88 vs $242.84 vs $242.54). So randomization worked.

### Step 2: two-proportion z-test (written by hand in `two_proportion_ztest`)
- **Null hypothesis H0**: the e-mail has no effect (p_treatment = p_control).
- **Pooled rate**: p̂ = (x₁ + x₂)/(n₁ + n₂). Under H0, both groups share one rate.
- **Standard error**: SE = √( p̂(1−p̂)(1/n₁ + 1/n₂) )
- **z** = (p̂₁ − p̂₂)/SE. **p-value** = 2·(1 − Φ(|z|)) for a two-sided test.
- Result (conversion): Mens 1.253% vs control 0.573%, z = 7.39, p ≈ 1.5e-13.
  Womens 0.884% vs 0.573%, z = 3.78, p = 0.00016.

**p-value, in one sentence:** *the probability of seeing a difference at least this big if the
e-mail actually did nothing.* It is NOT "the probability the null is true."

### Step 3: confidence intervals
- **For the difference** (Wald, *unpooled* SE: each group uses its own rate because we are no longer
  assuming H0): diff ± 1.96·√( p₁(1−p₁)/n₁ + p₂(1−p₂)/n₂ ).
  Mens conversion lift = +0.68 pp, 95% CI [0.50, 0.86].
- **For one rate**: Wilson interval (behaves better than Wald when the rate is near 0%, like 0.57%).
- **95% CI meaning**: if we re-ran the experiment many times, 95% of intervals built this way would
  contain the true difference. If the CI for a difference excludes 0, the result is significant at 5%.
- **pp vs %**: going from 0.573% to 1.253% is +0.68 **percentage points**, or +119% **relative lift**.
  Always say which one you mean.

### Step 4: multiple comparisons
4 tests (2 e-mails × 2 metrics) → **Bonferroni** α = 0.05/4 = 0.0125. All four still pass.
Why it matters: run 20 tests at α = 0.05 and you expect about one "significant" result by pure luck.

### Step 5: revenue (a continuous metric) → Welch's t-test
Spend is mostly zeros with a few big orders, so the variances differ between groups. Welch's t-test
does not assume equal variances. Mens: +$0.77 per customer, 95% CI [$0.49, $1.05], p = 1.2e-7,
which is about **$770 extra revenue per 1,000 e-mails**. (With such skewed data, a bootstrap CI is a
good robustness check and a natural next step.)

### Step 6: power and sample size
- **α (Type I error)** = false positive rate (5%). **β (Type II error)** = false negative rate.
  **Power = 1 − β** = chance of detecting a real effect (standard target 80%).
- **MDE (minimum detectable effect)**: with 21,306 per arm and a 0.573% baseline, this test could
  reliably detect a conversion change of **+0.22 pp (a +39% relative lift)**. Smaller real effects could be missed.
- **Sample size needed per arm** (80% power, α = 0.05, baseline 0.573%):
  +10% lift → 285,959. +25% → 48,877. +50% → 13,473.
  Lesson: **low baseline rates and small lifts need huge samples.**
- Effect size for proportions = **Cohen's h** = 2·asin√p₁ − 2·asin√p₂ (what `statsmodels` uses).

### Step 7: segment cuts (exploratory, so treat with care)
- Womens e-mail to customers who had **only bought menswear**: +0.06 pp, CI [−0.15, 0.28], p = 0.56,
  so **no detectable effect**.
- Mens e-mail lifted conversion in every segment (mens-only, womens-only, both).
- These cuts were not planned before the test, so they are *hypotheses to confirm*, not conclusions.

---

## 5. Likely interview questions (with answers)

**Q: Walk me through how you'd analyze an A/B test.**
A: Check the design first: randomization unit, primary metric, planned sample size. Then sanity checks:
SRM and covariate balance. Then the primary metric with a two-proportion z-test and a CI for the
difference. Correct for multiple metrics or arms. Look at guardrail metrics like revenue. Segment
only as exploration. Finally, recommend a decision based on the size of the effect, not just the p-value.

**Q: Your p-value is 0.03. What does it mean?**
A: If there were truly no effect, we'd see a difference this large or larger about 3% of the time.
It doesn't tell us the effect is big or important. For that, look at the CI and the business value.

**Q: What's statistical vs practical significance?**
A: Statistical = unlikely to be chance. Practical = big enough to matter. With millions of users, a
+0.01 pp lift can be "significant" but worthless. Here the Mens e-mail is both: +0.68 pp is more than
double the baseline, about $770 per 1,000 e-mails.

**Q: What is SRM and why check it?**
A: Sample Ratio Mismatch: the arm sizes differ from the planned split more than chance allows. It
signals a bug in assignment or logging, which can bias everything. I checked it with a chi-square test (p = 0.90, fine).

**Q: How do you decide sample size before a test?**
A: Pick the baseline rate, the minimum effect worth detecting, α (0.05) and power (0.8), then solve for
n. Example from this project: detecting a 10% relative lift on a 0.57% baseline needs about 286k users per arm.

**Q: Why pooled SE for the test but unpooled for the CI?**
A: The test assumes H0 (both groups share one rate), so we pool. The CI estimates the actual difference,
so each group keeps its own rate.

**Q: What's peeking and why is it bad?**
A: Checking results repeatedly and stopping when p < 0.05 inflates false positives a lot. Fix the
sample size in advance, or use sequential testing methods designed for repeated looks.

**Q: Session vs visitor conversion: which would you report?**
A: Depends on the decision. Product-page changes → session or product-level. Marketing and
lifetime value → visitor-level. I report both and say which one I'm using.

**Q: How did you build sessions from raw events?**
A: Window functions. `LAG` gets the previous timestamp per visitor, a `CASE` flags a gap over 30
minutes as a new session, and a running `SUM` of the flags numbers the sessions.

**Q: What's the difference between ROW_NUMBER, RANK and DENSE_RANK?**
A: For values 10, 10, 8: ROW_NUMBER gives 1, 2, 3. RANK gives 1, 1, 3. DENSE_RANK gives 1, 1, 2.

**Q: Returning sessions convert 3.6x better. Does that mean we should push people to come back?**
A: Not necessarily. It's correlation. People who already intend to buy come back to finish. To prove
causation you'd run an experiment, e.g. A/B test a cart-reminder e-mail.

**Q: What would you do next?**
A: (1) Bootstrap CI for revenue. (2) A pre-registered follow-up test of "Mens e-mail to everyone" vs
"targeted e-mail by past category". (3) Remove suspected bot accounts and re-check the funnel.
(4) Item-level look at high-view, zero-cart products.

---

## 6. Two-minute pitch (practice saying this out loud)

> "I built an e-commerce analytics project on two real public datasets. First, I loaded 2.7 million
> clickstream events from the RetailRocket store into SQLite, and used SQL window functions to split
> them into 1.76 million sessions. The funnel showed the biggest leak is right at the top: only 2.5%
> of product-viewing sessions add anything to cart, but about 27% of cart sessions end in a purchase.
> Returning sessions converted 3.6 times better than first visits, and eight of the 25 most-viewed
> products almost never got added to cart, so product pages are the place to start.
>
> Second, I analyzed a real randomized e-mail experiment with 64,000 customers. I checked the
> randomization first: no sample ratio mismatch, balanced groups. Then I ran two-proportion z-tests
> with confidence intervals and a Bonferroni correction. The men's e-mail more than doubled
> conversion, from 0.57% to 1.25%, and added about $770 of revenue per thousand e-mails. The women's
> e-mail worked too, but showed no effect on customers who had only bought menswear. I also did a
> power analysis: this test could only detect lifts of about 39% or more, so smaller effects would
> need a much larger sample. My recommendation was to roll out the men's e-mail and re-test the
> targeted version properly."
