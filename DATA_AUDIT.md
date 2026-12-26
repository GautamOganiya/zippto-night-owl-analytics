# Zippto Night Owl — Dataset Audit Report (`DATA_AUDIT.md`)

> **Mode:** Dataset Audit Only (No application/dashboard code built)  
> **Source Folder:** `1797833337810-zippto_night_owl_v1.1/`  
> **Audit Date:** 21 December 2026  
> **Verification Method:** Direct inspection and full-file Python audits across all 340,249 raw order rows and all supporting dimension/config files. Every count, range, and metric below is verified directly against the supplied files.

---

## 1. Executive Summary

The Zippto Night Owl (v1.1) dataset spans **16 exact weeks** of delivered order operations:
- **Pre-launch (Weeks 1–8):** `2026-08-03` to `2026-09-27` IST (56 days; operating hours `06:00–23:59` IST; **0** night orders).
- **Post-launch (Weeks 9–16):** `2026-09-28` to `2026-11-22` IST (56 days/nights; operating hours `00:00–03:59` IST **night** + `06:00–23:59` IST **day**; **0** delivered orders during `04:00–05:59` IST).

Seven critical data-engineering traps were uncovered that will silently break naive SQL/Python analyses if unhandled:

1. **Refund `order_id` suffix (`-R`) — `10,128` raw / `10,005` dedup rows:** `questions.md` states refunds are *"linked by `order_id`"*, but every refund row uses `O<N>-R` (e.g., `O0306630-R`), **not** `O<N>`. An exact join yields **0 matches**. Stripping `-R` links **100%** of refunds (`10,005 / 10,005`) to non-test `DELIVERED` orders with zero attribute mismatches.
2. **Refund timestamp offset (`+6 hours`) — `10,128` raw rows:** Every refund row's `created_at` is stamped **exactly +21,600 seconds (+6 hours)** after its parent delivered order. This shifts `3,894` refunds onto a different date, flips `1,376` night-order refunds into day hours, and flips `2,981` day-order refunds into night hours.
3. **Phantom 57th day (`2026-11-23`) — `36` raw rows:** All `36` rows stamped on `2026-11-23` (`00:00–05:03` IST) are `REFUNDED` rows shifted `+6 hours` from `2026-11-22` evening orders. Naive `MAX(created_at)` creates a **57th night** (`912` store-nights instead of `896`), distorting night store fixed-cost allocation by **₹36,800**.
4. **Non-exact duplicates — `3,702` excess rows:** Only `1,133` duplicate pairs are exact full-row duplicates. The remaining `2,569` differ on `city` spelling (`1,022`), `(created_at, source_system)` (`775`), or both (`772`). Calling `DROP_DUPLICATES()` / `SELECT DISTINCT *` leaves `2,569` duplicates behind. Once normalized to canonical city + IST, **0** duplicate pairs have any conflicting values.
5. **Mixed UTC vs IST timestamps — `102,224` raw rows (`30.04%`):** All `legacy_pos` rows are stamped in ISO-8601 UTC (`...Z`), while all `app` rows (`238,025`) are naive IST (`YYYY-MM-DD HH:MM:SS`). Ignoring UTC creates **3,483 fake pre-launch night orders** and misclassifies **12,296 post-launch delivered orders** across the night/day boundary.
6. **Non-canonical city spellings & trailing whitespace — `102,359` raw rows (`30.08%`):** `13` raw values represent `4` canonical cities, including trailing spaces (`'bengaluru '`, `'hyderabad '`), lowercase (`'mumbai'`, `'gurugram'`), and aliases (`'Bangalore'`, `'BLR'`, `'Bombay'`, `'Gurgaon'`, `'Hyd'`).
7. **Test orders — `917` raw / `900` dedup rows:** All carry `is_test = True`, `order_id` pattern `T<N>`, `customer_id = 'C_TEST_QA'` (the **only** orphan customer FK in the dataset), and `gmv = 1.0`. `168` test orders have `discount > gmv` (e.g., `SAVE15` giving `₹75` off a `₹1` order).

---

## 2. Complete Dataset Inventory

| File | Size (bytes) | Data Rows | Columns | Primary Key | Notes |
| --- | ---: | ---: | ---: | --- | --- |
| `orders.csv` | 36,922,116 | 340,249 | 15 | None raw (`order_id` after dedup) | 336,547 unique `order_id`s + 3,702 excess duplicate rows; 0 column-count anomalies |
| `customers.csv` | 1,172,579 | 42,000 | 3 | `customer_id` | 0 nulls, 0 duplicates, 4 clean cities; `signup_date` `2025-06-30` to `2026-08-03` |
| `stores.csv` | 628 | 28 | 3 | `store_id` | 7 stores/city (4 `night_enabled=True`, 3 `False`); 16 night-enabled total |
| `riders.csv` | 4,094 | 240 | 2 | `rider_id` | 60 riders/city; 0 nulls, 0 duplicates |
| `experiment_assignment.csv` | 1,260,629 | 42,000 | 3 | `customer_id` | Exact 1:1 match with `customers.csv`; all `assigned_at = 2026-09-28` |
| `cost_rider_by_hour.csv` | 208 | 24 | 2 | `hour` | Complete `0..23`: ₹58 (0–3), ₹42 (4–5, 22–23), ₹34 (6–21) |
| `cost_sheet.json` | 324 | 4 keys | — | — | `gross_margin_on_goods=0.22`, `packaging_cost_per_order=7.0`, `night_store_cost_per_store_per_night_inr=2300.0` |
| `questions.md` | 1,811 | 22 lines | — | — | Official definitions and 12 business questions |
| `README.md` | 810 | 11 lines | — | — | Dataset overview and v1.1 changelog |

### 2.1 `orders.csv` Schema, Types, Nulls & Profiling

| Column | Raw Type / Pattern | Empty / Blank | Distinct | Min / Max or Values | Notes |
| --- | --- | ---: | ---: | --- | --- |
| `order_id` | String (`O<N>`, `O<N>-R`, `T<N>`) | 0 | 336,547 | `O000000`–`O0325641`, `-R` refunds, `T<N>` tests | Non-test non-refund `order_id`s are contiguous `0..325641` (325,642 total, 0 gaps) |
| `customer_id` | String (`C<6 digits>` or `C_TEST_QA`) | 0 | 40,403 | `C000000`–`C041999`, `C_TEST_QA` | 1,598 customers placed 0 orders; `C_TEST_QA` appears on 917 test rows only |
| `store_id` | String (`S<CITY><2 digits>`) | 0 | 28 | 7/city | 100% valid FK into `stores.csv` |
| `rider_id` | String (`R<CITY><3 digits>`) | 0 | 240 | 60/city | 100% valid FK into `riders.csv` |
| `city` | String (dirty) | 0 | 13 | 4 canonical cities | 102,359 raw rows (30.08%) non-canonical |
| `created_at` | String (mixed UTC/IST) | 0 | — | IST: `2026-08-03 06:00:31` to `2026-11-23 05:03:47` | 0 malformed; `2026-11-23` has 36 refund-only rows |
| `source_system` | Categorical string | 0 | 2 | `'app'` (238,025), `'legacy_pos'` (102,224) | Perfect 1:1 correspondence with timestamp format |
| `status` | Categorical string | 0 | 3 | `'DELIVERED'` (321,328), `'REFUNDED'` (10,128), `'CANCELLED'` (8,793) | Raw counts include duplicates and test rows |
| `gmv` | Float (INR) | 0 | — | `-3,166.67` to `4,088.40` (non-test delivered: `53.51` to `4,088.40`) | All 10,128 negative rows are `REFUNDED`; all 917 `1.0` rows are `is_test=True` |
| `discount` | Float (INR) | 0 | — | `0.0` to `75.0` | Exact rule: `min(15% × gmv, 75.0)` for `SAVE15`/`NIGHT15` (0 mismatches on non-test delivered) |
| `delivery_fee` | Float (INR) | 0 | 3 | `0.0` (26,806), `15.0` (299,102), `25.0` (14,341) | Exact breakdown by status below |
| `promo_code` | String | 280,899 | 3 | `''` (280,899), `'SAVE15'` (53,726), `'NIGHT15'` (5,624) | Expected empty when no promo used; `NIGHT15` night-only post-launch; `SAVE15` day-only |
| `promised_minutes` | Integer | 0 | 2 | `10` (day), `15` (night) | Exact SLA split: 100% of post-launch delivered night = 15m, day = 10m |
| `delivered_minutes` | Float | 18,921 | — | `4.0` to `27.0` | Empty **exactly** for `CANCELLED` (8,793) + `REFUNDED` (10,128) = `18,921`; 0 empty for `DELIVERED` |
| `is_test` | Boolean string | 0 | 2 | `'False'` (339,332), `'True'` (917) | 0 mixed `is_test` within any `order_id` |

> **Delivery Fee Exact Raw Counts (verified across all 340,249 rows):**
> - `DELIVERED`: `₹15.0` (`291,576`), `₹0.0` (`15,975`), `₹25.0` (`13,777`)
> - `CANCELLED`: `₹15.0` (`7,526`), `₹0.0` (`703`), `₹25.0` (`564`)
> - `REFUNDED`: `₹0.0` (`10,128`)
> - Total: `₹0.0` = `26,806`, `₹15.0` = `299,102`, `₹25.0` = `14,341` (Sum = `340,249`).

### 2.2 Dimension Files Profiling & Integrity

- **`stores.csv` (28 rows):** 0 nulls, 0 duplicates. Each city (`Bengaluru`, `Mumbai`, `Gurugram`, `Hyderabad`) has **4** `night_enabled = True` stores and **3** `night_enabled = False` stores. All 28 stores appear in cleaned delivered orders (`164,720` day orders at night-enabled stores, `122,918` day orders at non-night stores, `29,343` night orders at night-enabled stores, **0** night orders at non-night stores).
- **`riders.csv` (240 rows):** 0 nulls, 0 duplicates. Exactly 60 riders per city. All 240 appear in cleaned delivered orders.
- **`customers.csv` (42,000 rows):** 0 nulls, 0 duplicates, 4 canonical cities (`Bengaluru`: 14,374; `Mumbai`: 12,641; `Gurugram`: 7,527; `Hyderabad`: 7,458). `signup_date` strictly valid `YYYY-MM-DD`, range `2025-06-30` to `2026-08-03`. **0** orders were placed before the customer's `signup_date`. **1,598** customers placed 0 orders of any kind (`40,402` placed ≥1 non-test order; `40,334` placed ≥1 delivered non-test order).
- **`experiment_assignment.csv` (42,000 rows):** 0 nulls, 0 duplicates, **exact 1:1** match with `customers.csv`. `assigned_at` = `'2026-09-28'` for all 42,000 rows.
  - `free_delivery`: `21,098` (`50.23%`) — Bengaluru 7,255, Mumbai 6,387, Gurugram 3,729, Hyderabad 3,727.
  - `control`: `20,902` (`49.77%`) — Bengaluru 7,119, Mumbai 6,254, Gurugram 3,798, Hyderabad 3,731.
  - **SRM check:** χ² = `0.9147` (`p = 0.3389`) — **no Sample Ratio Mismatch**.
  - **Pre-launch A/A check (day delivered orders/user):** `free_delivery` `3.4076` vs `control` `3.4141` (`-0.19%`, Welch `t = -0.220`, `p = 0.8257`) — **clean randomization**.
  - **Treatment compliance (100% exact):**
    - Pre-launch day: both groups paid `₹15.0` (100%).
    - Post-launch day: both groups paid `₹15.0` (100%).
    - Post-launch night: `free_delivery` paid **`₹0.0`** (15,754/15,754); `control` paid **`₹25.0`** (13,589/13,589).
- **`cost_rider_by_hour.csv` (24 rows):** Hours `0–23` complete, no duplicates.
  - Hours `0–3` (night): **₹58.0 / order**
  - Hours `4–5` & `22–23` (late/shoulder): **₹42.0 / order** *(hours 4–5 have 0 delivered orders)*
  - Hours `6–21` (day): **₹34.0 / order**
- **`cost_sheet.json`:**
  - `gross_margin_on_goods`: `0.22` (22%)
  - `packaging_cost_per_order`: `₹7.0`
  - `night_store_cost_per_store_per_night_inr`: `₹2,300.0`
  - Note: *"Net revenue = 22% of (GMV - discount) + delivery fee. Night store cost applies to night-enabled stores for every night (00:00-04:00 IST) since launch, spread over that store-night's orders."*

### 2.3 Sample Raw Records (`orders.csv`)

```text
# UTC legacy_pos row
O0070731,C035633,SGUR06,RGUR039,Gurugram,2026-08-24T13:17:47Z,legacy_pos,DELIVERED,675.72,0.0,15.0,,10,13.0,False

# Dirty city casing + naive IST app row
O0281663,C000552,SMUM04,RMUM037,mumbai,2026-11-10 18:02:19,app,DELIVERED,491.49,0.0,15.0,,10,9.0,False

# Trailing whitespace city spelling
O0012332,C028320,SBEN02,RBEN015,bengaluru ,2026-08-04 12:01:43,app,DELIVERED,881.92,0.0,15.0,,10,9.0,False

# Refund row (-R suffix, negative gmv, +6h timestamp shift)
O0306630-R,C006894,SMUM00,RMUM035,Mumbai,2026-11-19 17:30:18,app,REFUNDED,-369.65,0.0,0.0,,10,,False

# Test order row (T prefix, C_TEST_QA, gmv=1.0, discount>gmv)
T0034652,C_TEST_QA,SGUR04,RGUR049,Gurugram,2026-08-10 18:31:44,app,DELIVERED,1.0,75.0,15.0,SAVE15,10,12.0,True
```

---

## 3. Data-Quality Issues Catalog (with Exact Affected Row Counts)

| # | Issue | Severity | Affected Rows | Details / Proof |
| --- | --- | --- | ---: | --- |
| DQ-01 | **Refund `order_id` uses `-R` suffix** | Critical | `10,128` raw / `10,005` dedup | Exact join on `order_id` gives **0** matches. Stripping `-R` matches **100%** of non-test `DELIVERED` orders (`66` full, `10,062` partial raw; ratio `0.20–1.00`, median `0.60`), **0** mismatches on customer/store/rider/city, max 1 refund per order. |
| DQ-02 | **Refund `created_at` shifted `+6h`** | Critical | `10,128` raw / `10,005` dedup | Every refund timestamp = parent `created_at + 21,600s` (no exceptions). Causes `3,894` date changes, `1,376` night→day flips, and `2,981` day→night flips if bucketed by refund timestamp instead of parent order timestamp. |
| DQ-03 | **Phantom `2026-11-23` date** | High | `36` raw | All 36 rows on `2026-11-23` (`00:00–05:03` IST) are `REFUNDED` rows from `2026-11-22` evening orders. Delivered ops end at `2026-11-22 23:59:33` IST (exact 56 post-launch nights). |
| DQ-04 | **Mixed UTC (`legacy_pos`) vs IST (`app`)** | Critical | `102,224` raw (`101,970` non-test) | `legacy_pos` = 100% `YYYY-MM-DDTHH:MM:SSZ` (`DELIVERED`: 96,584; `REFUNDED`: 2,996; `CANCELLED`: 2,644; `is_test=True`: 254). Raw `legacy_pos` peaks at `14:00` and dips at `23:00`; after `+05:30` conversion it matches `app` (`19:00–20:00` peak, `04:00–05:00` dip, `0` pre-launch night orders). Without conversion: `3,483` fake pre-launch night orders, `8,938` night→day flips, `3,358` day→night flips (non-test delivered). |
| DQ-05 | **Duplicate `order_id` rows (incl. non-exact)** | Critical | `3,702` excess rows (`3,702` pairs) | Group sizes: all size 2. Exact full-row: `1,133`. Diff `city` only: `1,022`. Diff `(created_at, source_system)` only: `775`. Diff `(city, created_at, source_system)`: `772`. **After city + IST normalization (ignoring `source_system`), 0 groups differ on any column.** Breakdown: `DELIVERED/False`: `3,461`, `DELIVERED/True`: `16`, `CANCELLED/False`: `101`, `CANCELLED/True`: `1`, `REFUNDED/False`: `123`. |
| DQ-06 | **Non-canonical city spellings & trailing spaces** | High | `102,359` raw (`30.08%`) | `Bengaluru`: `'Bengaluru'` (80,300), `'bengaluru '` (11,624), `'Bangalore'` (11,578), `'BLR'` (11,501). `Mumbai`: `'Mumbai'` (72,839), `'Bombay'` (15,687), `'mumbai'` (15,577). `Gurugram`: `'Gurugram'` (42,640), `'Gurgaon'` (9,228), `'gurugram'` (9,088). `Hyderabad`: `'Hyderabad'` (42,111), `'hyderabad '` (9,041), `'Hyd'` (9,035). Trailing spaces affect `20,665` rows. |
| DQ-07 | **Test / QA orders** | High | `917` raw / `900` dedup | `is_test='True'`, `order_id`=`T<N>`, `customer_id='C_TEST_QA'`, `gmv=1.0`. Dedup: `870 DELIVERED`, `30 CANCELLED`, `0 REFUNDED`. `168` have `discount > gmv` (negative net goods value). |
| DQ-08 | **Cancelled orders** | Medium | `8,793` raw / `8,661` dedup non-test | Excluded per `questions.md` ("delivered orders only"). All have empty `delivered_minutes`. Cancellation rate = `8,661 / 325,642 = 2.66%`. |
| DQ-09 | **Missing `delivered_minutes`** | Info | `18,921` raw | Exact sum of `CANCELLED` (8,793) + `REFUNDED` (10,128). **0** missing on `DELIVERED`. |
| DQ-10 | **Missing `promo_code`** | Info | `280,899` raw | Legitimately empty when no promo applied (`discount = 0.0` in 100% of empty-promo rows). |
| DQ-11 | **Cross-table city mismatches** | Verified Clean | `0` | After standardizing `orders.city`, **0** mismatches against `customers.city`, `stores.city`, or `riders.city`. |
| DQ-12 | **Operating-hour gap `04:00–05:59` IST** | Info | `0` delivered | Pre-launch runs `06:00–23:59`; post-launch runs `00:00–03:59` + `06:00–23:59`. The ₹42/hr rider tier at hours 4–5 is never triggered for delivered orders. |
| DQ-13 | **Zero-order store-nights check** | Verified Clean | `0` of `896` | Across 16 night-enabled stores × 56 nights (`2026-09-28` to `2026-11-22`), **all 896** store-nights have ≥10 delivered orders (min `10`, p10 `19`, p50 `31`, max `66`). |
| DQ-14 | **Orders before `signup_date`** | Verified Clean | `0` | All orders occur on or after customer `signup_date`. |
| DQ-15 | **Night orders at non-night stores** | Verified Clean | `0` | All `29,343` night delivered orders belong to the 16 `night_enabled=True` stores. |

### 3.1 Row Reconciliation Waterfall (`orders.csv`)

```text
340,249  Raw rows in orders.csv
 -3,702  Excess duplicate order_id rows (3,702 pairs -> retain 1 per normalized order_id)
-------
336,547  Unique order_id rows
   -900  Test orders (is_test = True; 870 DELIVERED + 30 CANCELLED)
-------
335,647  Unique non-test order_id rows
-10,005  REFUNDED adjustment rows (O<N>-R -> pivoted/joined to parent DELIVERED orders!)
-------
325,642  Unique non-test order placements (order_id O000000..O0325641, zero gaps)
 -8,661  CANCELLED orders
-------
316,981  CLEAN DELIVERED ORDERS (16 weeks: 2026-08-03 to 2026-11-22 IST)
  ├── 143,255  Pre-launch day   (Weeks 1–8:  2026-08-03 to 2026-09-27, 0 night)
  └── 173,726  Post-launch      (Weeks 9–16: 2026-09-28 to 2026-11-22)
        ├── 144,383  Day   (06:00–23:59 IST)
        └──  29,343  Night (00:00–03:59 IST)
```

---

## 4. Recommended Cleaning Rules

1. **Preserve raw metrics before filtering** (needed for Q10 & Q11):
   - Flag `is_utc_raw = (created_at LIKE '%Z')` (`102,224` raw rows).
   - Store `raw_row_count = 340,249`.
2. **Standardize city (`city_clean`):**
   - `TRIM(LOWER(city))` mapped strictly to `{'bengaluru','bangalore','blr'} -> 'Bengaluru'`, `{'mumbai','bombay'} -> 'Mumbai'`, `{'gurugram','gurgaon'} -> 'Gurugram'`, `{'hyderabad','hyd'} -> 'Hyderabad'`. Assert 0 unmapped values.
3. **Convert timestamps to IST (`created_at_ist`):**
   - If `source_system = 'legacy_pos'` / ends with `'Z'`: parse as UTC and convert `+05:30` to IST.
   - If `source_system = 'app'` / naive space-separated: parse directly as IST.
   - Derive `order_date_ist`, `order_hour_ist` (`0..23`), `is_night` (`order_hour_ist BETWEEN 0 AND 3`), `is_post_launch` (`created_at_ist >= '2026-09-28 00:00:00'`), `week_num` (`1..16` starting `2026-08-03`).
4. **Deduplicate on `order_id` AFTER normalizing city + IST (ignoring `source_system`):**
   - Partition by `order_id`, order by `CASE WHEN source_system = 'app' THEN 0 ELSE 1 END` (deterministic tie-breaker; all normalized attributes are identical within every pair).
   - Assert duplicate excess count = `3,702`.
5. **Quarantine test orders:**
   - Separate `is_test = 'True'` (also assert `order_id LIKE 'T%'` and `customer_id = 'C_TEST_QA'` match 100%). Log `900` dedup (`917` raw) test rows in audit table.
6. **Split fact table and refund table:**
   - **`fact_orders`**: `is_test = False AND status IN ('DELIVERED','CANCELLED')` (`325,642` rows); **`fact_delivered_orders`**: `status = 'DELIVERED'` (`316,981` rows).
   - **`fact_refunds`**: `is_test = False AND status = 'REFUNDED'` (`10,005` rows), deriving `parent_order_id = REGEXP_REPLACE(order_id, '-R$', '')` and `refund_amount_inr = ABS(gmv)`.
   - **Rule:** Always attribute refunds to the parent order's `created_at_ist`, `order_date_ist`, `is_night`, `is_post_launch`, and `city_clean` — **never** the refund row's `+6h` timestamp!
7. **Join cost & dimension tables:**
   - Left join `fact_refunds` onto `fact_delivered_orders` via `order_id = parent_order_id`.
   - Join `stores`, `riders`, `customers`, `experiment_assignment`, `cost_rider_by_hour` (on `order_hour_ist = hour`).
   - Build a **store-night calendar spine**: `CROSS JOIN` of `stores WHERE night_enabled = TRUE` (16 stores) × generated date series from `MIN(order_date_ist)` to `MAX(order_date_ist)` **of delivered orders** starting `2026-09-28` (`2026-09-28` to `2026-11-22` = **56 nights**, **896 store-nights**). Using `LEFT JOIN` to aggregated night orders ensures zero-order store-nights are still counted if filtered/sliced.
8. **Data quality assertions (fail-fast tests):**
   - Zero orphan FKs in `fact_orders` (`customer_id`, `store_id`, `rider_id`, `experiment_group`).
   - Zero duplicate `order_id`s in `fact_orders`, zero duplicate `parent_order_id`s in `fact_refunds`.
   - Zero `gmv - discount < 0` in `fact_delivered_orders`.
   - Zero `REFUNDED` rows failing to match a non-test `DELIVERED` order.
   - Zero night delivered orders before `2026-09-28` or at `night_enabled = False` stores.

---

## 5. Table Relationships (ERD)

```mermaid
erDiagram
    CUSTOMERS ||--o{ ORDERS_CLEAN : "places (customer_id)"
    CUSTOMERS ||--|| EXPERIMENT_ASSIGNMENT : "assigned 1:1 (customer_id)"
    STORES ||--o{ ORDERS_CLEAN : "fulfills (store_id)"
    RIDERS ||--o{ ORDERS_CLEAN : "delivers (rider_id)"
    ORDERS_CLEAN ||--o| REFUNDS_CLEAN : "parent_order_id = order_id"
    COST_RIDER_BY_HOUR ||--o{ ORDERS_CLEAN : "hour = order_hour_ist"
    STORES ||--o{ STORE_NIGHT_SPINE : "night_enabled = True (16 stores)"

    CUSTOMERS {
        string customer_id PK
        string city
        date signup_date
    }
    EXPERIMENT_ASSIGNMENT {
        string customer_id PK, FK
        string experiment_group
        date assigned_at
    }
    STORES {
        string store_id PK
        string city
        bool night_enabled
    }
    RIDERS {
        string rider_id PK
        string city
    }
    COST_RIDER_BY_HOUR {
        int hour PK
        float rider_cost_per_order
    }
    ORDERS_CLEAN {
        string order_id PK
        string customer_id FK
        string store_id FK
        string rider_id FK
        string city_clean
        timestamp created_at_ist
        bool is_night
        bool is_post_launch
        string status
        float gmv
        float discount
        float delivery_fee
        int promised_minutes
        float delivered_minutes
    }
    REFUNDS_CLEAN {
        string refund_order_id PK
        string parent_order_id FK
        float refund_amount_inr
        timestamp refunded_at_ist
    }
    STORE_NIGHT_SPINE {
        string store_id FK
        date night_date_ist
        float fixed_cost_inr
    }
```

---

## 6. Business Rules & Ambiguities Audit

| Rule | Official Definition | Audit Finding & Potential Ambiguity |
| --- | --- | --- |
| **Night window** | `00:00–04:00` IST (`hour IN (0,1,2,3)`) | Clean: `0` orders occur at `04:00–05:59` IST, so inclusive vs exclusive `04:00:00` makes no difference. |
| **Launch date** | `>= 2026-09-28 00:00:00` IST | Clean: 8 exact pre-launch weeks + 8 exact post-launch weeks (`16 × 7 = 112` days). Last delivered order is `2026-11-22 23:59:33` IST. |
| **Delivered orders** | Cleaned, non-test, `status = 'DELIVERED'` | Clean: `316,981` total (`143,255` pre-launch, `173,726` post-launch). |
| **GMV & Net GMV** | `GMV - refunds` | **Ambiguity A:** Does Q2 Net GMV use **pre-discount** `gmv - refund` or subtract `discount`? Official Q2 wording says *"GMV minus refunds"*. **Ambiguity B:** Refund rows have `discount=0, delivery_fee=0` and negative `gmv` (`20–100%` of original `gmv`). |
| **Net Revenue & CM/order** | `22% × (GMV − discount) + delivery_fee − rider_cost − packaging − night_store_cost` | **Ambiguity C (Refunds in CM):** Neither `questions.md` nor `cost_sheet.json` deducts refunds from contribution margin. **Both** definitions (no refund adj vs `22%` margin clawback on refunded GMV) must be reported transparently. Note: city ranking in Q7 (`Hyderabad` worst) is **unchanged** across all variants. |
| **Night store cost** | `₹2,300` / night-enabled store / night since launch | **Ambiguity D (56 vs 57 nights):** Correct delivered-order span is **56 nights** (`896` store-nights = `₹2,060,800`). Naive `MAX(created_at)` including `2026-11-23` refund rows gives **57 nights** (`912` store-nights = `₹2,097,600`). |
| **On-time %** | "delivered within the promised minutes" | **Ambiguity E (`<=` vs `<`):** Standard SLA is `delivered_minutes <= promised_minutes`. Exact ties are substantial (`2,539` night orders, `15,823` day orders — `<=` vs `<` shifts day on-time % from `66.58%` to `55.62%`!). |
| **Duplicate count (Q10)** | "How many duplicate order rows did you remove?" | **Ambiguity F:** All raw excess duplicates = **`3,702`**; non-test only = **`3,685`**; delivered only = **`3,477`**; non-test delivered = **`3,461`**. Must state all layers clearly, recommending `3,702` as the headline raw deduplication count. |
| **UTC count (Q11)** | "How many raw rows have timestamps stamped in UTC?" | Unambiguous wording ("raw rows"): **`102,224`** (`101,970` excluding `254` test rows). |
| **Experiment (Q12)** | Night orders per assigned user (`free_delivery` vs `control`) | Clean: denominator is **all assigned users** (`21,098` `free_delivery`, `20,902` `control`), NOT just active night users. Check whether to also report unit-economics impact (fee waiver destroys ~31% of variable CM/assigned user!). |
| **Refund rate (Q9)** | "refunded GMV as % of GMV" | Clean using `ABS(refund.gmv) / SUM(delivered.gmv)`, attributed to parent order's time bucket. Report order-count refund % (`4.62%` night vs `2.99%` day) as secondary context alongside GMV refund % (`2.72%` vs `1.81%`). |

---

## 7. Mapping of All 12 Official Business Questions

*(Verified baseline figures computed directly from the supplied CSV/JSON files for cross-checking future SQL/DuckDB pipelines.)*

| Q# | Question | Tables / Sources | Key Calculation & SQL Logic | Verified Audit Baseline | Key Ambiguity / Check |
| ---: | --- | --- | --- | --- | --- |
| **Q1** | Delivered orders after cleaning (16 weeks) | `orders.csv` | `COUNT(*)` from `fact_delivered_orders` | **316,981** | None (contiguous `0..325641` minus 8,661 cancelled) |
| **Q2** | Net GMV by city since launch (ranked) | `fact_delivered_orders` + `fact_refunds` | `SUM(o.gmv) - COALESCE(SUM(r.refund_amt), 0)` where `o.is_post_launch`, grouped by `city_clean`, `ORDER BY net_gmv DESC` | 1. **Bengaluru:** ₹32,123,771.74<br>2. **Mumbai:** ₹29,164,027.49<br>3. **Gurugram:** ₹17,017,372.66<br>4. **Hyderabad:** ₹16,815,852.52 | Verify `-R` join & pre-discount GMV wording |
| **Q3** | Night share of orders since launch (%) | `fact_delivered_orders` | `100.0 * SUM(is_night::INT) / COUNT(*)` where `is_post_launch` | **16.89%** (`29,343 / 173,726`) | None |
| **Q4** | AOV (GMV) of night vs day since launch | `fact_delivered_orders` | `AVG(gmv)` grouped by `is_night` where `is_post_launch` | **Night:** ₹475.08<br>**Day:** ₹575.30 | Pre-discount `gmv` specified by question |
| **Q5** | On-time % night vs day since launch | `fact_delivered_orders` | `100.0 * AVG((delivered_minutes <= promised_minutes)::INT)` by `is_night` | **Night:** `80.31%` (`23,566/29,343`)<br>**Day:** `66.58%` (`96,136/144,383`) | Strict `<` drops to `71.66%` night / `55.62%` day |
| **Q6** | Contribution margin/order (night vs day) | `fact_delivered_orders` + `cost_sheet.json` + `cost_rider_by_hour.csv` + `store_night_spine` | `(SUM(0.22*(gmv-discount)+delivery_fee) - SUM(rider_cost) - 7*n - 2300*store_nights) / n` (night only has store cost) | **Day:** ₹97.17<br>**Night (56n, no ref):** **−₹21.52** | Sensitivity: 57n = `−₹22.78`; w/ 22% refund adj (56n) = `−₹24.36` (day `₹94.88`) |
| **Q7** | City with most negative night CM/order | Same as Q6 + `stores.csv` | Same CM/order grouped by `city_clean` (`4 × 56 × 2300 = ₹515,200` store cost/city) | **Hyderabad** (`−₹52.14`)<br>Gurugram (`−₹50.65`)<br>Mumbai (`−₹9.41`)<br>Bengaluru (`−₹1.77`) | Unchanged under 57n or refund-adjusted variants |
| **Q8** | Night repeat rate (% with ≥2 night orders) | `fact_delivered_orders` | Subquery `COUNT(*)` per `customer_id` where post-launch & night; `% WHERE cnt >= 2` | **85.72%** (`7,687 / 8,968`) | `control`: `83.26%`, `free_delivery`: `88.11%` |
| **Q9** | Refund rate (refunded GMV / GMV) night vs day | `fact_delivered_orders` + `fact_refunds` | `100.0 * SUM(r.refund_amt) / SUM(o.gmv)` grouped by `o.is_night` (parent timestamp!) | **Night:** `2.72%` (`₹378,998.28 / ₹13,940,154.26`)<br>**Day:** `1.81%` (`₹1,503,782.75 / ₹83,063,651.18`) | By order count: Night `4.62%` (`1,357`), Day `2.99%` (`4,320`) |
| **Q10** | Duplicate order rows removed | `orders.csv` (raw) | `COUNT(*) - COUNT(DISTINCT order_id)` | **3,702** (all raw excess pairs) | Non-test=`3,685`; delivered=`3,477`; non-test deliv=`3,461` |
| **Q11** | Raw rows stamped in UTC | `orders.csv` (raw) | `SUM((created_at LIKE '%Z')::INT)` | **102,224** (`legacy_pos`) | Non-test=`101,970` |
| **Q12** | Experiment night orders/user & % lift | `experiment_assignment.csv` LEFT JOIN `fact_delivered_orders` | `COUNT(night_orders) / COUNT(DISTINCT assigned_users)` by `experiment_group`; lift = `(fd/ct - 1)*100` | **free_delivery:** `0.74671` (`15,754/21,098`)<br>**control:** `0.65013` (`13,589/20,902`)<br>**Lift:** **+14.85%** (`t=+6.391`, `p=1.64e-10`) | Secondary insight: variable CM/user drops **`-30.96%`** (`₹40.30` → `₹27.82`) due to waived `₹25` fee |

### 7.1 Early Strategic Insights Worth Highlighting Later
- **Profitability gap is fixed-cost utilization, not pricing:** Gurugram (`23.39` orders/store-night) and Hyderabad (`22.59` orders/store-night) carry `₹98.34–₹101.80` in fixed store cost per order — nearly **double** Bengaluru (`44.96`, `₹51.16`/order) and Mumbai (`40.06`, `₹57.42`/order). Break-even at current blended variable CM (`₹48.71`/night order) is **`47.2` orders/store-night** (note: `₹48.71 − ₹70.23 fixed cost/order = −₹21.52`).
- **Free delivery drives volume but erodes unit economics:** `free_delivery` lifts night orders/user by **`+14.85%`** (`p = 1.64e-10`), primarily via **frequency** (`3.469` vs `3.070` orders per active night user) rather than new-user activation (`4,542` vs `4,426`), while dropping variable CM/order from **`₹61.99`** to **`₹37.26`** (waiving the `₹25` fee).
- **No cannibalization detected:** Post-launch day orders/user shows no statistically significant change (`3.4539` vs `3.4213`, `+0.95%`, `p = 0.2752`).
- **Night refund rate is 50% higher than day** (`2.72%` vs `1.81%` of GMV; `4.62%` vs `2.99%` of orders), despite better SLA on-time performance (`80.31%` vs `66.58%`) — worth investigating by city, store, and delivery time!

---

## 8. Risks, Ambiguities & Validation Requirements

1. **Refund attribution trap:** Any downstream SQL or dashboard chart filtering `REFUNDED` rows directly on their own `created_at` will misattribute `4,357` refunds across day/night and invent a 57th day (`2026-11-23`).
2. **Contribution margin definition sign-off:** Confirm whether the official submission expects:
   - Exact `cost_sheet.json` formula (no refund deduction), or
   - Refund-adjusted CM (`-22% × refunded_gmv`, or `-100% × refunded_gmv`).
3. **56 vs 57 nights sign-off:** Confirm the store-night spine ends on `2026-11-22` (last delivered order date, exact 16 weeks) rather than `2026-11-23` (refund-only spillover).
4. **Duplicate count reporting (Q10):** State the full hierarchy (`3,702` raw / `3,685` non-test / `3,477` delivered / `3,461` non-test delivered) so evaluators see complete transparency.
5. **On-time SLA inequality (Q5):** Confirm `<=` (inclusive) is expected.
6. **Validation gate before building UI:** Every SQL query must pass automated reconciliation assertions against the exact verified counts above before any chart or AI summary consumes it.

---

## 9. Proposed Technical Architecture (For Next Phase — Not Built Yet)

A clean, auditable, SQL-first analytical architecture tailored for Round 2 evaluation:

```text
Raw Data (CSV / JSON)
        │
        ▼
[1] Ingestion & ETL Layer (Python + DuckDB)
    ├── raw_* views (immutable audit trail for Q10, Q11, data quality KPIs)
    ├── sql/01_clean_orders.sql   (city map, UTC->IST, dedup, test quarantine, -R refund split)
    ├── sql/02_marts.sql          (fact_delivered_orders, fact_refunds, store_night_spine, dim_*)
    └── tests/validate_data.py    (fail-fast row reconciliation, FK, null, & boundary assertions)
        │
        ▼
[2] Verified Analytics Layer (DuckDB database: zippto_night_owl.duckdb)
    ├── sql/questions/q01.sql ... q12.sql  (1 standalone, reproducible SQL file per question)
    ├── sql/analytics/*.sql                (store-night utilization, break-even, cohort, SLA, exp economics)
    └── output/answer_table.csv + .md      (auditable Q1–Q12 answers with exact SQL attached)
        │
        ▼
[3] Interactive Decision Dashboard & AI Analyst Layer (Streamlit — next phase after approval)
    ├── Executive Overview & 12-Question Official Answer Table (with expandable SQL)
    ├── Unit Economics & City Break-Even Simulator (orders/store-night, fee, rider cost, night store cost)
    ├── Operations & SLA Deep Dive (hourly curves, on-time %, refund drivers, pre/post launch)
    ├── Free-Delivery Experiment Lab (A/A check, SRM, lift, CI, p-value, CM/user trade-off)
    ├── Data Quality & Cleaning Pipeline Audit (raw→clean waterfall, UTC proof, dedup breakdown)
    └── Grounded AI Analyst Q&A (queries verified DuckDB marts only — zero hallucinated metrics)
```

**Why DuckDB + SQL files + Streamlit?**
- **Reproducibility:** Evaluators can inspect and re-run `q01.sql`–`q12.sql` directly with exact answers.
- **Speed:** 340k rows execute in <50ms in DuckDB (no lag, instant interactive slicing).
- **Zero drift:** Dashboard, answer table, and AI layer all read from the **single validated DuckDB warehouse**.

---

*Audit complete. Awaiting user confirmation on the open ambiguities (Section 6) and next-step instruction before building the pipeline or dashboard.*
