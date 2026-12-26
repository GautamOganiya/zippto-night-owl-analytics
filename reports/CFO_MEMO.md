# MEMORANDUM — Zippto Night Owl: Fix Economics Before Scaling

**To:** Chief Financial Officer  
**From:** Data Analytics & Product Architecture Team  
**Date:** 21 December 2026  
**Subject:** Night Owl 8-Week Performance Review & Path to Profitability  
**Data Basis:** `316,981` cleaned delivered orders (`16` weeks, `28 Sep – 22 Nov 2026 IST` = `56` post-launch nights, `896` store-nights), validated DuckDB warehouse (`pytest`: `8/8` passed)

---

### Bottom Line
**Do not shut down Night Owl — and do not expand it as-is.** Night Owl delivers strong demand (**`16.89%`** of post-launch orders, **`85.72%`** repeat rate, **`0`** day cannibalization) and beats day SLA (**`80.31%`** vs `66.58%`), but lost **`₹631,513.43`** (`−₹21.52/order`) over its first 56 nights (*`−₹24.36/order` if deducting 22% margin on refunds*).

**The loss is solvable through two targeted changes:**
1. **End blanket free night delivery** (which drove **`41.7%`** of the total loss).
2. **Consolidate low-density dark stores in Hyderabad and Gurugram** (which drove **`83.8%`** of the total loss).

---

### Verified Evidence (Facts Only)

| Metric | Night (`00:00–04:00 IST`) | Day (`06:00–23:59 IST`) | CFO Implication |
| --- | ---: | ---: | --- |
| Delivered orders (post-launch) | **29,343** (`16.89%`) | **144,383** (`83.11%`) | Meaningful incremental demand |
| AOV (pre-discount GMV) | **₹475.08** | **₹575.30** | `₹100` smaller basket reduces gross margin ₹22/order |
| Variable CM / order (blended) | **₹48.71** | **₹97.17** | Night rider payout (`₹58`) vs day (`₹34–42`) |
| Fixed store cost / order (`₹2,300`/sn) | **₹70.23** | **₹0.00** | Break-even requires **`47.2`** orders/store-night |
| **Total CM / order (56 nights)** | **−₹21.52** | **₹97.17** | Total 56-night loss: **−₹631,513.43** |
| On-time SLA (`<=` promised) | **80.31%** (15m SLA) | **66.58%** (10m SLA) | Faster SLA does not explain higher refunds |
| Refund rate (% of GMV) | **2.72%** (`4.62%` orders) | **1.81%** (`2.99%` orders) | **+50%** higher; independent of late delivery |

**1. Two cities create 83.8% of the loss (low fixed-cost utilization, not pricing):**
- **Hyderabad:** `22.59` orders/store-night → `₹101.80` store cost/order → **`−₹52.14`/order** (`−₹263,896.17`)
- **Gurugram:** `23.39` orders/store-night → `₹98.34` store cost/order → **`−₹50.65`/order** (`−₹265,379.95`)
- **Mumbai:** `40.06` orders/store-night → `₹57.42` store cost/order → **`−₹9.41`/order** (`−₹84,421.58`)
- **Bengaluru:** `44.96` orders/store-night → `₹51.16` store cost/order → **`−₹1.77`/order** (`−₹17,815.72`)
- **Store level:** `15` of `16` night-enabled stores lose money; only **`SBEN01`** (`46.21`/sn) is profitable (`+₹0.25`/order).

**2. Free delivery works for volume, fails for profit (clean RCT, SRM `p = 0.34`, A/A `p = 0.83`):**
- `free_delivery` (`₹0` night fee) lifted night orders/user **`+14.85%`** (`0.74671` vs `0.65013`, 95% CI `[+10.3%, +19.4%]`, `p = 1.66e-10`), with **no day cannibalization** (`+0.95%`, `p = 0.28`).
- However, it primarily subsidized repeat users (`3.469` vs `3.070` orders/active user) rather than new activation (`21.53%` vs `21.18%`), and cut variable CM/assigned user by **`−30.96%`** (`₹40.30 → ₹27.82`, `p = 5.5e-48`).
- **Counterfactual estimate:** Had all `42,000` users paid the control `₹25` fee, estimated variable CM would be **`₹1,692,600`** vs actual **`₹1,429,287`** — **`₹263,313`** lost (**`41.7%`** of Night Owl's total 56-night loss), cutting break-even from **`47.2`** to **`37.1` orders/store-night**.

---

### Recommended 3-Step Action Plan (Next 60 Days)

| Priority | Action | Verified Basis / Hypothesis Caveat |
| --- | --- | --- |
| **1. Immediate** | **Replace blanket free delivery with ₹25 standard night fee** (optionally test fee waiver only above a high basket threshold, e.g. `≥₹650`, via a new A/B test). | **Verified:** At `control` variable CM (`₹61.99/order`), break-even drops to **`37.1` orders/sn**. All 4 Bengaluru and 4 Mumbai stores already run `38.7–46.2`/sn (*Caveat: verify churn/volume sensitivity after reverting `free_delivery` cohort*). |
| **2. 30 Days** | **Pilot night hub consolidation (4 → 2 night stores) in Hyderabad and Gurugram**, keeping full 7-store coverage during daytime. | **Hypothesis requiring SLA test:** Current volume (`5,061` HYD; `5,239` GUR) split across 2 stores = **`45.2`** and **`46.8`** orders/sn — *only if* demand is retained within wider delivery radius without breaching 15m SLA. |
| **3. Instrument** | **Add `refund_reason` logging and audit night-shift picking accuracy.** | **Verified gap:** Night refunds (`4.68%` on-time vs `4.40%` late) are **not** caused by late delivery. Root cause cannot be confirmed until reason codes exist. |

---

### Key Risks & Data Notes
- **CM sensitivity:** Deducting `22%` gross margin on refunded GMV lowers night CM/order from `−₹21.52` to `−₹24.36`; ranking (`Hyderabad` worst) and recommendations are unchanged.
- **No `refund_reason` or store-radius coordinates** exist in v1.1; consolidation savings depend on retaining demand and keeping rider cost/order near `₹58`.
- **Reproducibility:** Full SQL queries (`sql/questions/q01..q12.sql`), audit trail (`DATA_AUDIT.md`), and interactive simulator (`app/app.py`) are included in this submission.
