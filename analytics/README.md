# Member 4 - Data Analytics

Insights extracted from the weather data in the `WeatherDataWarehouse` SQL Server database (`daily_summary`, `cities`), built on top of the SQL Server schema.

## Deliverables

| File | Purpose |
|---|---|
| `analytics.sql` | Analytical views using CTEs and window functions |
| `weather_analysis.ipynb` | Loads the views, analyses them and draws the time-series charts |
| `analytics/charts/` | PNG charts exported by the notebook |

## Analyses

| Topic | View |
|---|---|
| Daily Average Temperature | `vw_daily_avg_temperature` |
| Minimum & Maximum Temperature | `vw_daily_min_max_temperature` |
| 7-Day Moving Average | `vw_temperature_moving_avg_7d` |
| Precipitation Statistics | `vw_daily_precipitation`, `vw_precipitation_statistics` |
| Humidity Analysis | `vw_humidity_analysis` |
| Day-over-Day Changes | `vw_day_over_day_changes` |
| Monthly Trends | `vw_monthly_trends` |
| Hottest & Coldest Days | `vw_extreme_days` |

## Run

```bash
pip install -r analytics/requirements.txt
cd analytics
jupyter notebook weather_analysis.ipynb
```

The notebook uses the same `DB_*` environment variables as Member 3 (`DB_SERVER`, `DB_PORT`, `DB_NAME`, `DB_AUTH`, `DB_USER`, `DB_PASSWORD`, `DB_DRIVER`, `DB_ENCRYPT`, `DB_TRUST_SERVER_CERTIFICATE`) and loads the repository-root `.env` (`../.env`) when the notebook is run from `analytics/`.

To create the views manually instead, run `analytics.sql` in SSMS or:

```bash
sqlcmd -S localhost -E -C -i analytics/analytics.sql
```

The database must already be populated by the pipeline (`daily_summary` filled).
