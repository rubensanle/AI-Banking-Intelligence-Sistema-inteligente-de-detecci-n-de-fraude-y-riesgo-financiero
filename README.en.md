**English** · [Español](README.md)

# BANKGUARD AI

[![CI](https://github.com/rubensanle/AI-Banking-Intelligence-Sistema-inteligente-de-detecci-n-de-fraude-y-riesgo-financiero/actions/workflows/ci.yml/badge.svg)](https://github.com/rubensanle/AI-Banking-Intelligence-Sistema-inteligente-de-detecci-n-de-fraude-y-riesgo-financiero/actions/workflows/ci.yml)

**Which transactions to review when a fraud team cannot review them all.** A complete platform: from the raw
data to the executive dashboard, with a model that is explained, deployed and monitored.

[Case study](docs/CASE_STUDY.pdf) · [Two-minute video](docs/demo/bankguard-demo.mp4) ·
[Technical documentation](docs/BANKGUARD_AI_TECHNICAL_DOCUMENTATION.pdf) · [Model Card](docs/MODEL_CARD.md)
(all in Spanish)

> Educational portfolio project with public data. It is not a certified banking solution and must not be used to
> make decisions about real customers.

![Power BI dashboard: executive summary](docs/figures/dashboard/resumen.jpg)

## Result

Measured only once, on four weeks that had no influence on any decision: 61,585 transactions and 2,277 fraud cases.

| | Simple rules | Model, 100 reviews a day |
|---|---|---|
| Alerts per day | 715 | **100** |
| Alerts that are fraud | 8.8% | **55.5%** |
| Fraud cases detected | **60.6%** | 53.6% |
| Simulated cost compared with no review | 91.4% | **60.9%** |

With as many alerts as the rules, the model detects 89.1% of the fraud cases. Its PR-AUC is 0.575; a random order
would have 0.037. The costs are assumptions: there are no real savings.

## What it includes

| A transaction and its reasons | How many alerts to review |
|---|---|
| ![Transaction with its reasons](docs/figures/app/operation.png) | ![Alert simulator](docs/figures/app/simulation.png) |

- **Data:** validated ingestion, a PostgreSQL warehouse with dbt and analytical queries. 590,540 labelled
  transactions.
- **Model:** calibrated XGBoost, compared with rules, logistic regression, Random Forest and LightGBM, always in
  time order.
- **Explanations:** the reasons for each alert with SHAP, the error analysis and the governance.
- **Business:** Power BI dashboard, [executive report](docs/reports/executive_report.md) and cost simulator.
- **Use:** an API with FastAPI, an interface with Streamlit and an assistant that can only run eight predefined queries.
- **Operation:** containers, model versions, monitoring and continuous integration.

## Architecture

![Containers, ports and permissions](docs/diagrams/deployment.png)

The [data flow](docs/diagrams/architecture.png) and the
[dependencies between modules](docs/diagrams/modules.png) have their own diagrams. The reasoning behind each
important decision is in an [ADR](docs/adr/).

## Decisions that define it

- **Validation in time order.** It learns from the past and is examined on the future. The test set was opened once.
- **No variable uses earlier fraud cases.** It could improve the figures, but a bank does not know those labels right
  away ([ADR 0005](docs/adr/0005-leakage-rules.md)).
- **The choice is based on review capacity and cost,** not on accuracy.
- **Monitoring does not claim what it does not know.** On 506,691 later transactions without labels, the data
  change, the predictions barely do, and performance is reported as "cannot be known".
- **The method is checked against other data.** Two more datasets put the conclusions to the test, and one of them
  had to be qualified ([comparison](docs/reports/benchmark.md)).
- **The language model does not touch the database** and every figure it writes is checked.

## Limits

- 74.4% of the model's weight comes from variables that the provider does not explain. This is its greatest limit.
- With 100 reviews a day, 46.4% of the fraud cases are missed, above all those of product W and those without device
  data.
- The highest probabilities are inflated: they are useful for ranking, not as a certainty.
- **The assistant has not been evaluated with a real language model.** Only its queries and controls are tested.
- The model has only been tested with data from one company and about six months. Fairness between people cannot be
  measured.

## Getting started

You need Git, [uv](https://docs.astral.sh/uv/) 0.14 and [Docker](https://docs.docker.com/get-started/get-docker/).

```powershell
git clone <repository-url> bankguard
cd bankguard
uv sync --locked
uv run bankguard check
```

It must end with `Configuration OK`. To see it with data you have to download the Kaggle dataset, which cannot be
redistributed: the [deployment guide](docs/guides/deployment.md) explains every step. Without it you can run the
tests, which use artificial transactions:

```powershell
uv run pytest tests/unit
```

## Documentation

The documents are in Spanish.

| If you want to... | Read |
|---|---|
| Understand it in five minutes | [Case study](docs/CASE_STUDY.md) |
| See it working | [Demo guide](docs/guides/demo.md) |
| Study it in depth | [Technical documentation](docs/BANKGUARD_AI_TECHNICAL_DOCUMENTATION.pdf) |
| Know how much and when the model fails | [Model Card](docs/MODEL_CARD.md) and [explanations](docs/reports/explainability.md) |
| Review the controls | [Governance](docs/governance.md) and [monitoring](docs/reports/monitoring.md) |
| Install it | [Deployment](docs/guides/deployment.md), [development](docs/guides/development.md) and [configuration](docs/guides/configuration.md) |
| Know the data | [Exploratory analysis](notebooks/01_ieee_cis_eda.ipynb), [quality](docs/reports/data_quality.md) and [dictionary](docs/data_dictionary.md) |
| See the rest of the results | [Reports](docs/reports/) |
| Contribute | [Conventions](CONTRIBUTING.md) and [tests](docs/guides/testing.md) |

## Structure

```text
src/bankguard/    package: data, features, models, explanations, API, interface and monitoring
warehouse/        dbt project: SQL models and tests
dashboard/        Power BI project, without data
sql/              initial schema and analytical queries
docker/           images of PostgreSQL, the API and the interface
notebooks/        exploratory analysis
configs/          versioned configuration, without secrets
tests/            unit and integration tests
scripts/          documentation, measurements and deployment check
docs/             documentation, reports, guides, ADRs and diagrams
data/             local datasets, never versioned
```
