
"""Airflow metadata URL with credentials safely URL-encoded (not the warehouse)."""
import os
from urllib.parse import quote


def metadata_url(env=os.environ):
    user, password, database = (quote(env[key], safe="") for key in
                                ("POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB"))
    return f"postgresql+psycopg2://{user}:{password}@postgres/{database}"


if __name__ == "__main__":
    print(metadata_url(), end="")
