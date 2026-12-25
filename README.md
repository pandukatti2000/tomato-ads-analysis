# Tomato Ads analytics

Does Boost, the pay-per-click ad product of a food delivery app, really bring restaurants more orders? Built for India AI Open, Round 2, Data Analyst track.

**Boost works, but it returns 0.53x and not the 3x that sales claims.** Only about 18% of the orders credited to Boost were really extra.

| | |
|---|---|
| Live site: dashboards and AI analyst | <https://tomato-ads-0uno.onrender.com> |
| Full report: CFO memo, readout and the 15 answers | [report.pdf](app/web/report.pdf) |
| Executive readout only, 2 pages | [readout.pdf](app/web/readout.pdf) |
| The 15 answers, with queries | [docs/answers.md](docs/answers.md) |
| Data dictionary and metric definitions | [docs/data_dictionary.md](docs/data_dictionary.md) |
| Working, root cause and incrementality | [analysis.ipynb](analysis.ipynb) |
| Accuracy of the AI analyst | [eval/README.md](eval/README.md) |

## Main findings

**Incrementality.** Boost launched in 4 cities on 1 June and in 5 more on 27 July. Between those dates, advertisers in the early cities are compared with restaurants in the late cities that bought Boost later (difference-in-differences).

| Early cities, weeks 9 to 16 | Estimate | 95% range |
|---|---|---|
| ROAS the way sales counts it | 2.99x | 2.70 to 3.29 |
| Incremental ROAS | 0.53x | 0.27 to 0.79 |
| Credited orders that were extra | 18% | 9% to 26% |
| Ad cost per extra order | ₹1,051 | ₹706 to ₹2,092 |

**Kolkata, week 21.** GMV fell by ₹396,176. Android version 7.4.0 went live only in Kolkata on 24 August and 64% of its UPI payments failed, until 7.4.1 replaced it on 30 August. This cost about ₹3.35 lakh. It also rained heavily that week, but payments fail at the normal rate on other rainy days.

## What is here

| Path | What it does |
|---|---|
| `load_data.py` | Loads the CSV files into Postgres, unchanged |
| `models/`, `build_models.py` | Clean orders and the star schema |
| `incrementality.py` | The Boost estimate, its ranges and its checks |
| `semantic/metrics.yml` | Metric definitions the AI analyst must use |
| `app/` | Dashboards, AI analyst and API (FastAPI) |
| `eval/` | Questions that measure how accurate the AI analyst is |
| `readout/build.py` | Makes the PDF from the database |
| `publish.py` | Copies the star schema to the hosted database |
| `tests/` | Tests for the data, the analyst, the dashboards and the documents |

## The AI analyst

`POST /api/ask` with `{"question": "What was total GMV?"}` returns `{"answer", "value", "sql"}`.

1. Requests to change data are refused before the model is called.
2. The model writes one query from the definitions in `semantic/metrics.yml`. If the question is unclear, it asks back.
3. `app/guard.py` parses the query. It allows a single `select` on the `mart` tables, and blocks joins that would count rows twice.
4. The query runs on a read-only connection with a 15-second limit. If it fails, the model gets the error and tries again, up to 3 times.
5. The model writes the answer and points to the headline cell. The value itself is always read from the database.

It got 20 of the 20 test questions right in its last run, and 19 of 20 in its first. The mistakes and fixes are in [eval/README.md](eval/README.md).

## Run it

Needs Python 3.13, PostgreSQL and the 7 dataset CSV files in this folder. The CSV files are not in the repository.

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

Fill in `.env`, then:

```
python load_data.py
python build_models.py
pytest
uvicorn app.main:app
```

To deploy, run `publish.py` to copy the tables to a hosted Postgres, then create a Render Blueprint from `render.yaml`. It asks for `DATABASE_URL` and `OPENAI_API_KEY`.

## Limits

- Restaurants chose to buy Boost, so the estimate is not a controlled experiment. It covers the first 8 weeks in 4 cities and measures sales, not profit.
- Click times look unreliable at night, so nothing here depends on the hour of a click. See the [data dictionary](docs/data_dictionary.md#problems-found-in-the-raw-data).
- The data shows which app version and payment method failed, but not the bug itself.
- The AI analyst can still make mistakes. It always shows its SQL so that the answer can be checked.
