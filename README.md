# Personal Finance Dashboard

A web app for following your money across banks, in one place and on your own computer. Your accounts, balances and investments live in a local Postgres database, and the app draws their history as interactive charts.

![Overview page with demo data](docs/images/overview.png)

## Features

* **Dashboard** of balances by bank and account over time, in light and dark themes
* **Investments** valued at daily market prices, with gains, dividends and comparisons
* **Bank file imports** with small Python scripts, which an AI assistant can write for you
* **Coverage** that shows which periods each account is missing data for
* **Full history:** look at any past version, and undo the latest change
* **Several currencies**, with totals in pounds at each day's rate
* **Excel workbook** to start from, backups to download and restore
* **Private:** each user signs in and sees only their own Books

Learn to use it in the **[user guide](docs/user-guide.md)**.

## Installation

Requires:

* Python 3.13+ and [uv](https://docs.astral.sh/uv/)
* [Docker](https://docs.docker.com/get-docker/) for the local Postgres database
* Node.js 24 (or 22.22+) to build the web UI. `web/.node-version` pins 24 for version managers such as [fnm](https://github.com/Schniz/fnm).

```bash
git clone <repository_url>
cd personal-finance
cp .env.example .env        # DATABASE_URL for the local database
docker compose up -d        # Postgres 17 on 127.0.0.1:5432, data in a named volume
uv sync
cd web
npm ci
npm run build
cd ..
uv run personal-finance users add <name>   # your account; asks for a password
```

The first account you add takes over any Books already in the database.

The database schema is migrated automatically each time the app starts.

Rebuild the UI (`npm run build` in `web/`) after pulling frontend changes. The build output in `web/dist/` is not committed.

With fnm on Windows, run the npm commands through the pinned version, e.g. `fnm exec --using=24 -- npm.cmd ci`.

To install it on a server instead, with everything in Docker and nightly database dumps, see [docs/server.md](docs/server.md).

### Optional: EODHD API key

Holding prices are fetched from Yahoo Finance first. For assets Yahoo doesn't cover, the app falls back to [EODHD](https://eodhd.com/) by ISIN. To enable it, add this line to the `.env` file in the project root:

```
EODHD_API_KEY=your_key_here
```

If neither source has a price, the transaction price is used.

## Running the app

```bash
docker compose up -d        # if Postgres isn't running
uv run personal-finance
```

It opens `http://127.0.0.1:8000` in your browser. Use `--port 8080` for another port and `--no-browser` to not open a tab. Stop it with Ctrl+C.

To try it with sample data, create a Book from `data/demo_data.xlsx`.

## Documentation

* [User guide](docs/user-guide.md): everything you can do in the app, and the workbook format
* [Running on a server](docs/server.md): install, backups and updates
* [Changelog](CHANGELOG.md): what changed in each version
* [Ideas](docs/improvements.md) and [designs](docs/specs/): for development

## Development

`main` has the released versions, each with a tag; work in progress is on `development`.

For hot reload while changing the UI, run the API and the Angular dev server side by side:

```bash
uv run uvicorn personal_finance.api.main:create_app --factory --reload   # API on :8000 (does not migrate)
cd web && npm start                                                       # UI on :4200, proxies /api to :8000
```

The API-only command does not run migrations (only `uv run personal-finance` does). After pulling schema changes, run `uv run personal-finance --no-browser` once or `uv run alembic upgrade head`.

To add a migration, change `personal_finance/db/tables.py` and run `uv run alembic revision --autogenerate -m "message"` (config in `alembic.ini`, scripts in `personal_finance/db/migrations/`).

Tests need Postgres running. They use a separate `personal_finance_test` database (the helpers refuse any database whose name doesn't end in `_test`) and stub price fetching, so they run offline:

```bash
uv run python -m unittest discover tests                 # Python tests (run from the repo root)
cd web && npx ng test --watch=false                       # Angular unit tests
uv run python debug.py --workbook data/demo_data.xlsx    # print each pipeline stage
```

The API's interactive docs are at `http://127.0.0.1:8000/docs` while the server runs.

The server (`personal_finance/`) is FastAPI on Postgres, and the UI (`web/`) is Angular. Settings for development:

* `PF_DATA_DIR`: the folder for the price and exchange-rate caches (`price_cache.csv`, `fx_rates.csv`), instead of the project folder
* `PF_DEBUG`: when set, writes the computed holdings to `holdings.csv`
