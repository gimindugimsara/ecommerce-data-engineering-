# E-Commerce Data Engineering Pipeline

A batch data engineering project that generates realistic e-commerce data, extracts and transforms it using Python and pandas, validates data quality, and prepares the cleaned datasets for loading into a PostgreSQL database.

The project includes SQL queries for business analysis, automated data validation, and an Apache Airflow DAG for workflow orchestration. Docker Compose configuration is also included for setting up the local environment.

## Business problem and objectives

Retail teams need trustworthy answers about sales, customers, products, and order trends. Raw exports can contain duplicate keys, missing descriptive values, invalid dates, and broken references. This project demonstrates how to make those inputs useful and auditable by:

- Producing repeatable customer, product, and order source data.
- Applying documented cleaning rules and calculating an order-level sales fact.
- Rejecting invalid transformed data before it reaches the warehouse.
- Loading relational PostgreSQL tables safely with transactional upserts.
- Scheduling, monitoring, and retrying ETL stages with Airflow.
- Providing business SQL and Power BI dashboard guidance.

## Architecture

```mermaid
flowchart LR
    A[Seeded CSV generator] --> B[Raw CSV files]
    B --> C[Python extraction]
    C --> D[Pandas cleaning and joins]
    D --> E[Data quality validation]
    E --> F[Processed CSV datasets]
    F --> G[SQLAlchemy transactional upserts]
    G --> H[(PostgreSQL ecommerce_db)]
    H --> I[SQL analytics]
    H --> J[Power BI dashboard]
    K[Apache Airflow] -. schedules and monitors .-> C
    K -. schedules and monitors .-> D
    K -. schedules and monitors .-> E
    K -. schedules and monitors .-> G
    K -. post-load checks .-> H
```

## Technology stack

| Component | Version / purpose |
| --- | --- |
| Python | 3.11 for the Docker/Airflow environment |
| pandas | CSV processing and transformations |
| PostgreSQL | Relational warehouse |
| SQLAlchemy + psycopg2 | PostgreSQL connectivity and transactional upserts |
| Apache Airflow | Daily scheduling, retries, and task monitoring |
| Docker Compose | Local PostgreSQL and Airflow services |
| pytest | Transformation and validation tests |
| Power BI Desktop | Dashboard and business reporting |

Airflow 2.10.5 is pinned to its compatible Python 3.11 Docker image. Use Python 3.10–3.12 for local work; newer Python versions may not be supported by this Airflow release.

## Repository layout

```text
ecommerce-data-engineering/
├── data/
│   ├── raw/                 # Generated source CSVs (gitignored)
│   └── processed/           # Cleaned datasets for loading (gitignored)
├── dags/
│   └── ecommerce_pipeline.py
├── docker/
│   ├── Dockerfile
│   ├── airflow-init.sh
│   └── init-databases.sh
├── logs/                    # Airflow task logs (gitignored)
├── sql/
│   ├── analysis.sql
│   └── create_tables.sql
├── src/
│   ├── __init__.py
│   ├── extract.py
│   ├── generate_data.py
│   ├── load.py
│   ├── main.py
│   ├── transform.py
│   └── validate.py
├── tests/
│   ├── test_transform.py
│   └── test_validation.py
├── .env.example
├── .gitignore
├── docker-compose.yml
└── requirements.txt
```

## Data and business rules

The generator creates at least 1,000 customers, 100 products, and 5,000 unique orders with deterministic seed `42`. It adds one duplicate row per CSV and controlled missing or invalid values to exercise the cleaning logic. Dates are generated against a fixed reference period, so repeating a run produces the same sample data.

| Input issue | Transformation behavior |
| --- | --- |
| Duplicate customer, product, or order key | Keep the first row for that business key |
| Missing customer city | Set city to `Unknown` |
| Missing product stock | Set stock to `0`; reject nonnumeric or negative stock |
| Missing order status | Set status to `pending` |
| Invalid/missing required identity, name, email, price, or date | Drop the affected record |
| Invalid order date, status, or nonpositive quantity | Drop the order |
| Order points at a missing customer/product | Drop the order |
| Valid order | Join customer and product attributes and calculate `quantity * unit_price` |

The final `sales` dataset has one row per order. Only `delivered` orders count as recognized revenue in the analytics examples; cancelled orders are reported separately. The SQL schema also enforces keys, relationships, allowed statuses, and numeric checks.

## Setup and configuration

### Option A: Docker Compose (recommended)

Install Docker Desktop and make sure its Docker Engine is running. From the project directory:

```powershell
Copy-Item .env.example .env
# Edit .env and replace all placeholder passwords and the Airflow secret key.
docker compose up --build -d
docker compose ps
```

The first startup builds the Airflow image, starts PostgreSQL, creates the `airflow` metadata database, migrates Airflow metadata, and creates the configured Airflow admin user. PostgreSQL initializes `ecommerce_db` and persists data in the `postgres_data` volume.

- Airflow UI: <http://localhost:8080>
- Sign in with `AIRFLOW_ADMIN_USERNAME` and `AIRFLOW_ADMIN_PASSWORD` from `.env`.
- Enable the `ecommerce_pipeline` DAG in the UI, then trigger it to run immediately.
- Monitor task state, retries, logs, and post-load checks from the DAG's Graph or Grid view.

Useful commands:

```powershell
docker compose logs -f airflow-scheduler
docker compose logs -f postgres
docker compose down
```

`docker compose down` retains the PostgreSQL volume. To intentionally remove local database contents as well, use `docker compose down -v`; this is destructive.

### Option B: Run Python locally

Use Python 3.11 (recommended for compatibility with the pinned Airflow version):

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit DB_HOST, DB_PORT, DB_NAME, DB_USER, and DB_PASSWORD for your PostgreSQL instance.
python -m src.main
```

For local Python, `DB_HOST` should normally be `localhost`. The Airflow metadata URL is only used by the Dockerized Airflow services. The database loader reads credentials from `.env` or the process environment and constructs the SQLAlchemy URL safely; no real credentials belong in source control.

The full pipeline writes:

- `data/raw/customers.csv`, `products.csv`, and `orders.csv`
- `data/processed/customers.csv`, `products.csv`, `orders.csv`, and `sales.csv`
- PostgreSQL tables in `ecommerce_db`

The run is safe to retry: primary-key conflicts update the matching row within one transaction; existing rows not present in the current batch are not deleted.

## Pipeline stages

1. **Generate** deterministic CSV sources and controlled quality issues.
2. **Extract** all required files with explicit missing/empty-file errors and row-count logs.
3. **Transform** copied DataFrames, deduplicate, normalize types/dates, apply the documented rules, join dimensions, and calculate sales.
4. **Validate** primary keys, mandatory values, foreign keys, dates, statuses, positive prices/quantities, and nonnegative sales amounts.
5. **Load** PostgreSQL DDL if needed, then transactionally upsert customers, products, orders, and sales using SQLAlchemy.
6. **Post-load checks** verify row counts and warehouse referential-integrity/revenue invariants.

The Airflow DAG has one task per stage, runs daily, allows one active run, and retries failed tasks twice with a five-minute delay.

## Tests

```powershell
python -m pytest -q
```

The tests cover duplicate-key handling, missing-value defaults, date and numeric conversion, invalid row removal, sales calculation, primary-key uniqueness, foreign keys, status/date checks, and negative revenue. They do not require a running PostgreSQL server. The database and Airflow integration should be exercised with Docker Compose.

## SQL analytics

Run all ten documented PostgreSQL queries from `sql/analysis.sql`:

```powershell
Get-Content .\sql\analysis.sql -Raw | docker compose exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

Alternatively, connect with a PostgreSQL client and open `sql/analysis.sql`. The query set covers total revenue, order count, monthly revenue, best-selling products, top customers, city and category performance, average order value, cancellations, and daily sales trends. Revenue metrics filter to `delivered` orders.

## Power BI dashboard

1. Start the PostgreSQL service and install the PostgreSQL database driver if Power BI prompts for it.
2. In Power BI Desktop, choose **Get data → PostgreSQL database**.
3. Enter server `localhost:5432`, database `ecommerce_db`, and the credentials from `.env`. Choose **Import** for a simple portfolio model, or **DirectQuery** when you want queries to run against PostgreSQL.
4. Load `sales`, `customers`, `products`, and `orders`. Relate `sales[customer_id]` to `customers[customer_id]`, `sales[product_id]` to `products[product_id]`, and `sales[order_id]` to `orders[order_id]` as many-to-one relationships. The `sales` table already has customer and product labels to make the starter visuals straightforward.
5. Create these measures (the measures use delivered orders for recognized revenue):

```DAX
Total Revenue =
CALCULATE(SUM(sales[total_amount]), sales[order_status] = "delivered")

Total Orders =
DISTINCTCOUNT(sales[order_id])

Total Customers =
DISTINCTCOUNT(customers[customer_id])

Average Order Value =
DIVIDE([Total Revenue], CALCULATE(DISTINCTCOUNT(sales[order_id]), sales[order_status] = "delivered"))
```

6. Add KPI cards for **Total Revenue**, **Total Orders**, **Total Customers**, and **Average Order Value**.
7. Add a **line chart** with `sales[order_date]` (month hierarchy) and `[Total Revenue]` for monthly revenue.
8. Add a **bar chart** with `sales[product_name]` and `[Total Revenue]`; apply a Top N visual filter of 10 by `[Total Revenue]`.
9. Add a **bar/map chart** with `sales[city]` and `[Total Revenue]` for sales by city.
10. Add a **bar/donut chart** with `sales[category]` and `[Total Revenue]` for revenue by category.
11. Add a **line chart** with `sales[order_date]` at day granularity and `[Total Revenue]` for the daily trend.
12. Format currency measures, apply a consistent theme, and add date and category slicers.

## Screenshots

Add dashboard and Airflow screenshots here before publishing, for example `docs/images/sales-dashboard.png` and `docs/images/airflow-dag.png`. Do not include credentials or personal data in screenshots.

## Future improvements

- Add incremental/API ingestion, schema evolution, and database migrations.
- Introduce a staging layer and richer reconciliation metrics.
- Add CI checks, linting, container health monitoring, and production secrets management.
- Model order line items and slowly changing customer/product dimensions.
- Publish a Power BI `.pbix` with curated date dimensions and row-level security.
