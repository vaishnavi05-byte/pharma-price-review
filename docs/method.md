# How the quote review works

[Back to the case study](../README.md) · [Open the report](QuoteReview.pdf)

## Data and selection

| CMS source | Pinned file | What it contributes |
|---|---|---|
| [2024 State Drug Utilization Data](https://data.medicaid.gov/dataset/61729e5a-7aa8-448c-8903-ba3e0cd0ea3c) | [November 24, 2026 revision](https://download.medicaid.gov/data/sdud2024_updated11242026.csv) | Prescriptions and units by package, quarter and utilization type |
| [2025 National Average Drug Acquisition Cost](https://data.medicaid.gov/dataset/f38d0706-1239-442c-a3cc-40ef1b686ac0) | [December 31, 2025 release](https://download.medicaid.gov/data/nadac-national-average-drug-acquisition-cost-12-31-2025.csv) | Weekly community pharmacy acquisition cost benchmarks per unit |

The [CMS methodology](https://www.medicaid.gov/sites/default/files/2024-12/nadacmethodology-december2024.pdf) explains the national benchmark. A buyer's invoices, negotiated prices and supplier availability can differ. The utilization data was revised after the year under review, so the replay cannot reproduce exactly what a buyer knew on each date.

1. **Count demand once.** Of 5,313,182 utilization rows, use only the 320,438 [national records coded XX](https://www.medicaid.gov/faq/2020-04-09/91811). Exclude 81,748 suppressed rows. Sum the remaining reported prescriptions and units across quarters, fee-for-service and managed care. Keep the 11-digit National Drug Code (NDC) as text to preserve leading zeroes.
2. **Define the market.** From 1,608,416 price rows and 53 release dates, select 14 snapshots spaced 28 days apart, starting January 1. Require a positive price, generic rate classification G, OTC flag N, pharmacy indicator C/I, and pricing unit EA. Keep descriptions containing TABLET, TAB, CAPSULE or CAP as separate words.
3. **Freeze the sample.** On January 1, 15,727 of 19,087 eligible NDCs matched disclosed utilization. Normalize case and spacing, then group by exact description. The 1,924 groups account for 432,144,307 reported prescriptions. Use the package with the most disclosed prescriptions to track each group. Break ties by ascending NDC. Grouping by description does not establish clinical equivalence.
4. **Respect gaps.** Require the same NDC and description on each observation. Of 26,936 possible price points, 446 were absent. Never fill a missing week with another package or compare across a longer interval. See [coverage by date](../results/coverage.csv).

## Ranking and scoring

Each round represents 300,000 units. In the main scenario, allocate 10,000 prescription fills by the group's share of disclosed prescriptions, then multiply by 30 units per fill. Fractional fills are expected values. This constant makes comparisons easy and can distort individual product ranks.

At a review, take the price 28 days earlier as the baseline. An alert requires the current price to be at least 105% of that baseline. MySQL ranks the same alerts three ways using only the baseline, current price and fixed weights.

| Rule | Rank from highest to lowest |
|---|---|
| Cost impact | (Current price − baseline) × modeled units |
| Price jump | (Current price − baseline) ÷ baseline |
| Rx volume | Disclosed 2024 prescriptions |

Ties go to the lower NDC. Each policy selects up to 5, 10 or 20 alerts independently. The [SQL](../sql/02_review.sql) creates the ranks before joining the follow-up prices.

Four weeks later, an alert counts as elevated if the follow-up price is at least 105% of the **original baseline**. The modeled extra cost then equals (follow-up price − baseline) × modeled units. It is zero below the threshold. The two observations cannot establish that the price remained elevated throughout the interval.

- **Coverage** divides the sum of selected extra cost by the sum across all priced alerts over the completed rounds. For ten cost-ranked slots, 2,087.4731 divided by 6,849.2648 gives 30.48%. The rounds share observations, so their summed values serve only to compare rules.
- **Hit rate** divides selected elevated alerts by selected alerts with a follow-up price.
- **Missing data** affects one alert within the observation period. Its outcome is unavailable. The 129 alerts from December 31 are open. Both categories have blank follow-up amounts and no weight in the score.

## How stable is the recommendation?

- **Review capacity.** Dollar-impact coverage rose from 23.41% at five slots to 30.48% at ten and 39.71% at twenty. Whether more reviews pay off depends on staff time and supplier responses.
- **An unusually busy date.** February 26 accounted for 53% of the modeled follow-up cost. After removing each completed round in turn, dollar impact ranked first in all [12 comparisons](../results/sensitivity.csv). Its coverage ranged from 27.10% to 43.41%.
- **Units per prescription.** The [alternative scenario](../src/quantities.py) allocates the same 300,000 units by each description's share of 2024 [reported units](https://www.medicaid.gov/faq/2020-04-09/92016). It assumes those unit types align with the EA prices. All four rankings use this revised mix for scoring. Ranking with unit shares covered 25.48%, versus 21.32% if the buyer kept the original cost ranking. The two scenarios have different cost totals. Compare rules within a scenario.

A useful next test would replace the public weights with local purchase orders, record the buyer's time and capture quotes from approved suppliers. That would allow a comparison of net purchase costs after contractual terms and review effort.

## Rebuild from source

Use Python 3.12 and the pinned packages in [requirements.txt](../requirements.txt). Run commands from the repository root. The raw download is optional.

| Step | Command | Output |
|---|---|---|
| Install | `python -m pip install -r requirements.txt` | pandas and NumPy |
| Rebuild the compact snapshot | `python src/prepare.py` | Two CMS downloads totaling about 649 MB, verified by SHA-256, then four files under `data/processed/` |
| Run SQL | `python src/run.py` | Five MySQL exports and `build/workbench.sql` |
| Check SQL independently | `python src/validate.py` | pandas and NumPy validation plus `results/sensitivity.csv` |
| Compare quantities | `python src/quantities.py` | `results/unit_mix.csv` and `results/shortlist_change.csv` |
| Rebuild Power BI source | `python src/report.py` | PBIP, report definitions, semantic model with the four embedded CSVs and the [coverage graphic](coverage.svg) from all nine comparisons |
| Run the tests | `python -m unittest discover -s tests -v` | Data, ranking, missing-value and report checks |

**MySQL.** Use MySQL 8 or later with both the server and client binaries. If detection fails, pass `--mysql-bin` followed by the full path to the bin directory. The runner creates a temporary data directory, uses local shared memory on Windows and shuts down the temporary server at the end. The Windows path was tested. A Unix socket option is included for other platforms.

**Workbench.** For a persistent local copy, run `python src/run.py --workbench-only`. In Workbench, use **File → Run SQL Script** to execute `build/workbench.sql` on a server without an existing `pharma_review` database. It creates the schema, inserts the snapshot and builds the tables and views. Open [03_results.sql](../sql/03_results.sql) to explore the five queries. This route leaves the existing CSVs in place.

**Power BI.** Open [QuoteReview.pbix](../powerbi/QuoteReview.pbix) for the saved analysis. To edit generated source, open [QuoteReview.pbip](../powerbi/QuoteReview.pbip) in Power BI Desktop, select **Home → Refresh** once and save as PBIX. Power Query reads compressed CSV snapshots embedded in the model. Regenerate the project before refreshing to pick up a changed export. The generator rewrites project definitions, so keep any manual edits separately. Re-export the PDF from Desktop after report changes. The notes on the pages describe the original snapshot.

## Reading the files

| File | One row represents | Important fields |
|---|---|---|
| [basket.csv](../data/processed/basket.csv) | January description and representative NDC | `scripts` covers all matched packages, `anchor_scripts` covers only the price-tracking package |
| [volume.csv](../data/processed/volume.csv) | Same description, keyed by its representative NDC | `units` sums disclosed units across all matched packages |
| [prices.csv](../data/processed/prices.csv) | Available NDC on a snapshot date | Divide `ticks` by 100,000 for USD per unit |
| [signals.csv](../results/signals.csv) | Alert for a product on a review date | `baseline`, `current_ticks` and `later` are ticks. `impact_usd` and `confirmed_usd` are scenario dollars |
| [rounds.csv](../results/rounds.csv) | Review date, rule and capacity | Filter to one rule and capacity before summing dollar amounts |
| [comparison.csv](../results/comparison.csv) | One rule and capacity across completed rounds | Coverage and hit rate are percentages from 0 to 100 |
| [queue.csv](../results/queue.csv) | Selected product on December 31 | Prior and current unit prices in dollars and three ranks |

Import NDC fields as text in spreadsheet tools. All numbers are from public aggregate records or the stated scenarios. No patient records or private supplier quotes are used.
