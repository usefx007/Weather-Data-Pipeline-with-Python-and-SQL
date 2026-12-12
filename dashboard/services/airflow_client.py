"""Verified Apache Airflow REST API v1 client for Pipeline Monitoring.

Retrieves actual DAG metadata, recent DAG runs, and task instance statuses
directly from Airflow's REST API. Never fabricates task or DAG outcomes when
Airflow is unreachable or credentials are not configured.
"""
from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

import requests
import streamlit as st

from services.database import get_cache_ttl_seconds


def get_airflow_public_url() -> str:
    return os.getenv("AIRFLOW_PUBLIC_URL", "http://localhost:8080").strip().rstrip("/")


def get_airflow_api_url() -> str:
    return os.getenv("AIRFLOW_API_URL", "http://airflow-webserver:8080").strip().rstrip("/")


def get_airflow_dag_id() -> str:
    return os.getenv("AIRFLOW_DAG_ID", "weather_pipeline_dag").strip()


def fetch_airflow_status_live(
    api_url: Optional[str] = None,
    dag_id: Optional[str] = None,
    username: Optional[str] = None,
    password: Optional[str] = None,
    timeout_seconds: float = 5.0,
) -> Dict[str, Any]:
    """Query Airflow REST API v1 for verified DAG and task status."""
    base_url = (api_url or get_airflow_api_url()).rstrip("/")
    target_dag = dag_id or get_airflow_dag_id()
    user = username if username is not None else os.getenv("AIRFLOW_API_USERNAME", "").strip()
    pwd = password if password is not None else os.getenv("AIRFLOW_API_PASSWORD", "")

    if not user or not pwd:
        return {
            "available": False,
            "configured": False,
            "dag_id": target_dag,
            "error": (
                "Airflow REST API credentials are not configured "
                "(set AIRFLOW_API_USERNAME and AIRFLOW_API_PASSWORD)."
            ),
            "dag_info": None,
            "recent_runs": [],
            "latest_tasks": [],
        }

    auth = (user, pwd)
    headers = {"Accept": "application/json"}

    try:
        dag_resp = requests.get(
            f"{base_url}/api/v1/dags/{target_dag}",
            auth=auth,
            headers=headers,
            timeout=timeout_seconds,
        )
        dag_resp.raise_for_status()
        dag_info = dag_resp.json()

        runs_resp = requests.get(
            f"{base_url}/api/v1/dags/{target_dag}/dagRuns",
            params={"limit": 10, "order_by": "-execution_date"},
            auth=auth,
            headers=headers,
            timeout=timeout_seconds,
        )
        runs_resp.raise_for_status()
        recent_runs: List[Dict[str, Any]] = runs_resp.json().get("dag_runs", [])

        latest_tasks: List[Dict[str, Any]] = []
        if recent_runs:
            latest_run_id = recent_runs[0].get("dag_run_id")
            if latest_run_id:
                tasks_resp = requests.get(
                    f"{base_url}/api/v1/dags/{target_dag}/dagRuns/{latest_run_id}/taskInstances",
                    auth=auth,
                    headers=headers,
                    timeout=timeout_seconds,
                )
                tasks_resp.raise_for_status()
                latest_tasks = tasks_resp.json().get("task_instances", [])

        return {
            "available": True,
            "configured": True,
            "dag_id": target_dag,
            "error": None,
            "dag_info": {
                "dag_id": dag_info.get("dag_id", target_dag),
                "is_paused": dag_info.get("is_paused"),
                "is_active": dag_info.get("is_active"),
                "schedule_interval": dag_info.get("schedule_interval"),
                "next_dagrun": dag_info.get("next_dagrun"),
            },
            "recent_runs": [
                {
                    "dag_run_id": r.get("dag_run_id"),
                    "state": r.get("state"),
                    "run_type": r.get("run_type"),
                    "logical_date": r.get("logical_date") or r.get("execution_date"),
                    "start_date": r.get("start_date"),
                    "end_date": r.get("end_date"),
                }
                for r in recent_runs
            ],
            "latest_tasks": [
                {
                    "task_id": t.get("task_id"),
                    "state": t.get("state"),
                    "try_number": t.get("try_number"),
                    "duration_seconds": t.get("duration"),
                    "start_date": t.get("start_date"),
                    "end_date": t.get("end_date"),
                }
                for t in latest_tasks
            ],
        }
    except requests.exceptions.RequestException as exc:
        return {
            "available": False,
            "configured": True,
            "dag_id": target_dag,
            "error": f"Could not reach Airflow REST API ({type(exc).__name__}).",
            "dag_info": None,
            "recent_runs": [],
            "latest_tasks": [],
        }


@st.cache_data(ttl=min(get_cache_ttl_seconds(), 120), show_spinner=False)
def get_airflow_status() -> Dict[str, Any]:
    return fetch_airflow_status_live()
