from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from airflow.providers.standard.sensors.filesystem import FileSensor
from airflow.sdk import Asset, Param, dag, task
from airflow.timetables.interval import CronDataIntervalTimetable

from orders_tasks import Interval, run_interval

ORDERS = Asset("file:///data/warehouse/orders")

DEFAULT_ARGS: dict[str, Any] = {
    "owner": "data-platform-orders",
    "retries": 2,
    "retry_delay": timedelta(minutes=2),
    "retry_exponential_backoff": True,
    "max_retry_delay": timedelta(minutes=20),
    "execution_timeout": timedelta(minutes=30),
}


@dag(
    schedule=CronDataIntervalTimetable("0 0 * * *", timezone="UTC"),
    start_date=datetime(2026, 11, 1, tzinfo=timezone.utc),
    catchup=True,
    max_active_runs=1,
    dagrun_timeout=timedelta(minutes=360),
    default_args=DEFAULT_ARGS,
    params={
        "export_root": Param("/data/exports/orders", type="string"),
        "warehouse_root": Param("/data/warehouse", type="string"),
    },
    tags=["orders", "tier-1"],
)
def orders_daily() -> None:
    wait_for_export = FileSensor(
        task_id="wait_for_export",
        filepath="{{ params.export_root }}/{{ data_interval_start | ds }}/_SUCCESS",
        deferrable=True,
        poke_interval=300,
        timeout=240 * 60,
    )

    @task(pool="orders_partitions", outlets=[ORDERS])
    def load(
        params: dict[str, Any] | None = None,
        data_interval_start: datetime | None = None,
        data_interval_end: datetime | None = None,
    ) -> dict[str, object]:
        if not (params and data_interval_start and data_interval_end):
            raise ValueError("load needs params and a data interval")
        interval = Interval(data_interval_start, data_interval_end)
        return run_interval(interval, Path(params["export_root"]), Path(params["warehouse_root"]))

    wait_for_export >> load()


orders_daily()
