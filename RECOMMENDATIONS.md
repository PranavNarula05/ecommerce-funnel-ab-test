# Recommendations (1 page)

**Data:** RetailRocket clickstream (real, 2.76M events, 1.41M visitors, May–Sep 2015) and the Hillstrom/MineThatData
e-mail experiment (real, randomized, 64,000 customers). Both are public datasets; none of the numbers are simulated.

## What we found

| # | Finding | Evidence |
|---|---|---|
| 1 | **The biggest leak is view → cart.** Only 2.5% of product-viewing sessions add anything to cart. Once something is in the cart, 27% of those sessions end in a purchase. | Sessions: 1,755,781 viewed → 43,924 carted → 11,932 carted and purchased |
| 2 | **Some heavily viewed products almost never get carted.** 8 of the 25 most-viewed products have a view-to-cart rate under 0.1%, while others in the top 25 reach 7–12%. | `outputs/top_items_cart_rate.csv` |
| 3 | **Returning visits convert 3.6x better** (1.91% vs 0.54%). They are 20% of sessions but 47% of purchase sessions. Weekly retention is low: about 2% of a cohort returns the next week. | `new_vs_returning`, cohort heatmap |
| 4 | **E-mail works, and the men's e-mail works best.** Conversion: 1.25% (Mens) and 0.88% (Womens) vs 0.57% (no e-mail). All 4 tests (2 e-mails × visit/conversion) are significant after Bonferroni. | z = 7.39 and 3.78; 95% CIs exclude 0 |
| 5 | **Revenue:** the men's e-mail adds about **$0.77 per customer** (95% CI $0.49–$1.05), about $770 per 1,000 e-mails. The women's e-mail adds $0.42. | Welch t-test, p = 1.2e-7 and 0.001 |
| 6 | **The women's e-mail does nothing detectable for menswear-only buyers** (+0.06 pp, p = 0.56). The men's e-mail lifted every segment. | Exploratory segment tests |

## What to do

1. **Roll out the men's e-mail as the default campaign** for this customer base. It has the largest effect on visits,
   conversion and revenue, and it beat the women's e-mail head to head (+0.37 pp conversion, p = 0.0002).
2. **Stop sending the women's e-mail to menswear-only buyers.** Run a follow-up test to confirm, because this was found by
   slicing the data after the fact. Pre-register the test: "targeted by past category" vs "men's e-mail to all".
   Size it properly: detecting a 25% relative lift on a 0.57% baseline needs about 49,000 customers per arm.
3. **Fix the top of the funnel first.** Audit the high-traffic, near-zero-cart products (photos, price, stock, description)
   and A/B test page changes on view-to-cart rate. That is where most users are lost.
4. **Invest in bringing visitors back** (cart-abandonment and browse-reminder e-mails). The returning-visit gap is a
   correlation, not proof, so test a reminder e-mail with a holdout group before scaling it.

## Caveats
- The two datasets come from different businesses. The A/B findings apply to the Hillstrom retailer. The funnel findings
  apply to RetailRocket. They are combined here to show the method, not as one company's story.
- RetailRocket timestamps are UTC and the store's location is not disclosed, so the weekend dip (0.60% Sat vs 0.94% Wed)
  could be shifted by the time zone.
- A handful of RetailRocket visitor IDs look like bots or resellers (thousands of events each). This has a negligible
  effect on totals over 1.4M visitors.
