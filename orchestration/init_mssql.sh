#!/bin/bash
set -euo pipefail
: "${SQLCMDPASSWORD:?SQL Server password is required}"
if [[ -x /opt/mssql-tools18/bin/sqlcmd ]]; then
  SQLCMD=/opt/mssql-tools18/bin/sqlcmd
elif [[ -x /opt/mssql-tools/bin/sqlcmd ]]; then
  SQLCMD=/opt/mssql-tools/bin/sqlcmd
else
  echo 'sqlcmd was not found' >&2; exit 1
fi
for script in \
  /setup/database/01_create_database.sql \
  /setup/database/02_seed_cities.sql \
  /setup/database/03_backfill_city_coordinates.sql \
  /setup/analytics.sql; do
  echo "Initializing: $script"
  "$SQLCMD" -S mssql -U sa -C -b -l 30 -i "$script"
done

if [[ -n "${DASHBOARD_DB_USER:-}" && -n "${DASHBOARD_DB_PASSWORD:-}" && "${DASHBOARD_DB_USER,,}" != "sa" ]]; then
  echo "Initializing: /setup/database/04_create_dashboard_readonly_user.sql"
  "$SQLCMD" -S mssql -U sa -C -b -l 30 \
    -v DASHBOARD_DB_USER="${DASHBOARD_DB_USER}" \
    -v DASHBOARD_DB_PASSWORD="${DASHBOARD_DB_PASSWORD}" \
    -i /setup/database/04_create_dashboard_readonly_user.sql
fi
