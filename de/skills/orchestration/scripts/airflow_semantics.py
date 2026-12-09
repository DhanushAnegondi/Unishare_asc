from __future__ import annotations

import json
import os
import sys
import tempfile
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

UTC = timezone.utc
HERE = Path(__file__).resolve().parent


def isolated_home() -> None:
    home = Path(tempfile.mkdtemp(prefix="airflow-semantics-"))
    os.environ["AIRFLOW_HOME"] = str(home)
    os.environ["AIRFLOW__CORE__LOAD_EXAMPLES"] = "False"
    os.environ["AIRFLOW__DATABASE__SQL_ALCHEMY_CONN"] = "sqlite:///" + (home / "airflow.db").as_posix()


def schedules() -> dict[str, object]:
    from airflow.models.dag import DAG
    from airflow.timetables.base import DataInterval, TimeRestriction
    from airflow.timetables.interval import CronDataIntervalTimetable

    out: dict[str, object] = {}
    start = datetime(2026, 11, 1, tzinfo=UTC)
    for label, schedule in (("cron_string", "0 0 * * *"), ("timedelta", timedelta(days=1))):
        timetable = DAG(dag_id=f"semantics_{label}", schedule=schedule, start_date=start).timetable
        manual = timetable.infer_manual_data_interval(run_after=datetime(2026, 11, 28, tzinfo=UTC))
        out[label] = {"timetable": type(timetable).__name__, "manual_width_s": (manual.end - manual.start).total_seconds()}
    interval = CronDataIntervalTimetable("0 0 * * *", timezone="UTC")
    manual = interval.infer_manual_data_interval(run_after=datetime(2026, 11, 28, tzinfo=UTC))
    out["data_interval_manual"] = [manual.start.isoformat(), manual.end.isoformat()]
    after = DataInterval(datetime(2026, 11, 20, tzinfo=UTC), datetime(2026, 11, 21, tzinfo=UTC))
    for catchup in (True, False):
        info = interval.next_dagrun_info(last_automated_data_interval=after,
                                         restriction=TimeRestriction(earliest=start, latest=None, catchup=catchup))
        out[f"next_after_11_20_catchup_{catchup}"] = info.data_interval.start.date().isoformat()
    sydney = CronDataIntervalTimetable("0 0 * * *", timezone="Australia/Sydney")
    info = sydney.next_dagrun_info(
        last_automated_data_interval=DataInterval(datetime(2026, 4, 3, 13, tzinfo=UTC), datetime(2026, 4, 4, 13, tzinfo=UTC)),
        restriction=TimeRestriction(earliest=None, latest=None, catchup=True))
    out["sydney_2026_04_05_hours"] = (info.data_interval.end - info.data_interval.start).total_seconds() / 3600
    return out


def defaults() -> dict[str, object]:
    from airflow.configuration import conf

    return {
        "catchup_by_default": conf.getboolean("scheduler", "catchup_by_default"),
        "sensor_default_timeout_s": conf.getfloat("sensors", "default_timeout"),
        "min_file_process_interval_s": conf.getint("dag_processor", "min_file_process_interval"),
        "max_map_length": conf.getint("core", "max_map_length"),
    }


def retry_delay_ratio() -> list[float]:
    from airflow.models.taskinstance import TaskInstance

    base = timedelta(minutes=2)
    worst = []
    for try_number in (1, 2, 3):
        ratios = []
        for day in range(200):
            instance = types.SimpleNamespace(
                task=types.SimpleNamespace(retry_delay=base, retry_exponential_backoff=True, max_retry_delay=timedelta(hours=1)),
                try_number=try_number, dag_id="orders_daily", task_id="load", log=None,
                logical_date=datetime(2026, 1, 1, tzinfo=UTC) + timedelta(days=day), end_date=datetime(2026, 1, 1, tzinfo=UTC))
            ratios.append((TaskInstance.next_retry_datetime(instance) - instance.end_date) / (base * 2 ** (try_number - 1)))
        worst.append(round(max(ratios), 3))
    return worst


def backfill_dry_run(dag_folder: Path) -> dict[str, object]:
    from airflow.dag_processing.bundles.manager import DagBundlesManager
    from airflow.models.backfill import ReprocessBehavior, _do_dry_run
    from airflow.models.dag import DAG
    from airflow.models.dagbag import DagBag
    from airflow.models.serialized_dag import SerializedDagModel
    from airflow.serialization.serialized_objects import LazyDeserializedDAG, SerializedDAG
    from airflow.utils import db
    from airflow.utils.session import create_session
    from airflow.utils.state import DagRunState
    from airflow.utils.types import DagRunTriggeredByType, DagRunType

    bag = DagBag(dag_folder=str(dag_folder), include_examples=False)
    dag = bag.dags["orders_daily"]
    db.initdb()
    DagBundlesManager().sync_bundles_to_db()
    DAG.bulk_write_to_db("dags-folder", None, [SerializedDAG.from_dict(SerializedDAG.to_dict(dag))])
    SerializedDagModel.write_dag(LazyDeserializedDAG(data=SerializedDAG.to_dict(dag)), bundle_name="dags-folder")
    counts: dict[str, int] = {}
    with create_session() as session:
        serialized = SerializedDagModel.get_dag(dag.dag_id, session=session)
        for day in range(5):
            start = datetime(2026, 11, 20 + day, tzinfo=UTC)
            serialized.create_dagrun(
                run_id=f"scheduled__{start:%Y-%m-%d}", logical_date=start, data_interval=(start, start + timedelta(days=1)),
                run_after=start + timedelta(days=1), run_type=DagRunType.SCHEDULED,
                state=DagRunState.FAILED if day == 2 else DagRunState.SUCCESS,
                triggered_by=DagRunTriggeredByType.TIMETABLE, session=session)
        session.commit()
        for behaviour in ReprocessBehavior:
            counts[behaviour.value] = len(_do_dry_run(
                dag_id=dag.dag_id, from_date=datetime(2026, 11, 20, tzinfo=UTC), to_date=datetime(2026, 11, 24, tzinfo=UTC),
                reverse=False, reprocess_behavior=behaviour, session=session))
    tasks = {t.task_id: {"retries": t.retries, "pool": t.pool, "deferrable": getattr(t, "deferrable", None)} for t in dag.tasks}
    return {"import_errors": bag.import_errors, "timetable": type(dag.timetable).__name__, "tasks": tasks,
            "dry_run_runs_of_5_with_1_failed": counts}


def main() -> int:
    isolated_home()
    sys.path.insert(0, str(HERE))
    import airflow

    report = {"airflow": airflow.__version__, **schedules(), **defaults(), "retry_delay_max_ratio": retry_delay_ratio(),
              **backfill_dry_run(HERE.parent / "assets")}
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
