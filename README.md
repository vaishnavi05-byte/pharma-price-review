# Which generic drug prices deserve a supplier quote?

**[Explore the report and ask the analyst](https://retail-customer-studio.vercel.app/pharma/)**

Try “Compare 5 vs 10 vs 20 reviews” in **Ask analyst**. Expand the calculation for its scope and source rows, or save a report. The shared [FastAPI service](https://github.com/vaishnavi05-byte/retail-customer-analytics-sql-python-excel/tree/main/portfolio) matches questions with MiniLM. This project supplies the [analysis functions](analyst/pharma_analysis.py) and aggregate evidence. Run `python -m unittest discover -s analyst/tests` to test the calculations.

A pharmacy purchasing team can investigate **ten price increases every four weeks**. With 982 alerts in one February review alone, which products should buyers investigate first?

This historical case study uses public US Medicaid data to compare three ways of allocating those ten slots. Python (pandas and NumPy) prepares the data and verifies the results. MySQL ranks and scores the alerts. Power BI lets a buyer change the review limit and inspect the products behind each result.

[View the three-page report](docs/QuoteReview.pdf) · [Download Power BI](https://github.com/vaishnavi05-byte/pharma-price-review/raw/refs/heads/main/powerbi/QuoteReview.pbix) · [See the shortlist](results/queue.csv) · [Read the SQL](sql/02_review.sql)

[![At 5, 10 and 20 review slots, dollar impact covers 23.41%, 30.48% and 39.71% of modeled extra cost. It leads all three comparisons.](docs/coverage.svg)](results/comparison.csv)

## A perfect hit rate missed most of the dollars

Across 12 completed rounds in 2025, all 111 alerts selected by percentage increase were still above the threshold four weeks later. Together they accounted for just **4.22%** of the modeled extra cost. Ranking by the increase in cost per unit multiplied by expected quantity covered **30.48%** with the same workload.

| How the buyer chooses | Still elevated at follow-up | Hit rate | Share of modeled extra cost covered |
|---|---:|---:|---:|
| Largest dollar impact | 95 of 111 | 85.59% | **30.48%** |
| Most prescriptions | 93 of 111 | 83.78% | 15.88% |
| Largest percentage increase | 111 of 111 | 100.00% | 4.22% |

The July 16 review had only one qualifying alert. Each rule left the other nine slots empty. All dollar figures use a scenario of 10,000 prescriptions per round and 30 units per prescription. The analysis measures how much cost exposure the team could review. It cannot establish savings from negotiation.

## Why the buyer needs actual quantities

On December 31, aprepitant 40 mg ranked **110th** by percentage increase and **2nd** by modeled dollar impact. Its benchmark had risen from $45.07387 to $47.49212 per unit.

When the calculation used each product's share of reported Medicaid units, aprepitant fell to **38th**. Eight of the ten products stayed on the list. [Compare the two shortlists](results/shortlist_change.csv) and [the four rankings under the revised mix](results/unit_mix.csv).

**Recommendation.** Rank by dollar impact using local purchase quantities. Then check the invoice price, contract terms and supplier eligibility before requesting a quote. Use the public benchmark as a signal to investigate.

## Explore the analysis

[![Saved Power BI report showing the three policies, the timeline and the ten-slot results](docs/policy-comparison.png)](docs/QuoteReview.pdf)

1. **Policy comparison** shows how coverage changes with 5, 10 or 20 slots. Select a single limit. The default is 10.
2. **Quote shortlist** shows the ten highest modeled impacts on December 31, 2025. This last round has no follow-up within the data.
3. **Alert detail** lets you filter 3,123 alerts by review date and status and compare all three ranks.

The [Power BI file](powerbi/QuoteReview.pbix) includes the data. Open it in Power BI Desktop without configuring a database. The [editable project](powerbi/QuoteReview.pbip) includes Power Query, the model, DAX and all three pages.

## Reproduce the results

The repository includes a compact snapshot. With Python 3.12, run these commands from the project folder.

```shell
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python src/validate.py
python src/quantities.py
```

To regenerate the main result tables, install MySQL Server and its command-line client, then run `python src/run.py` before the validation commands. The script uses a temporary instance with TCP disabled. [Full setup, Workbench instructions and field definitions](docs/method.md).

## Data and evidence

The analysis joins [CMS 2025 National Average Drug Acquisition Cost](https://data.medicaid.gov/dataset/f38d0706-1239-442c-a3cc-40ef1b686ac0) with [CMS 2024 State Drug Utilization Data](https://data.medicaid.gov/dataset/61729e5a-7aa8-448c-8903-ba3e0cd0ea3c). It uses the revised 2024 release and a fixed set of 1,924 generic tablet and capsule descriptions. This is a retrospective purchasing scenario using public aggregates.

[Data audit](data/processed/audit.json) · [All nine comparisons](results/comparison.csv) · [Results by round](results/rounds.csv) · [Leave-one-round-out analysis](results/sensitivity.csv) · [Calculation details](docs/method.md)
