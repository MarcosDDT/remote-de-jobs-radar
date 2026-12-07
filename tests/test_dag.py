"""DAG integrity: runs where Airflow is installed (CI), skipped elsewhere."""

from __future__ import annotations

from pathlib import Path

import pytest

pytest.importorskip("airflow")

DAGS_DIR = Path(__file__).parents[1] / "dags"


@pytest.fixture(scope="module")
def dagbag():
    from airflow.dag_processing.dagbag import DagBag

    return DagBag(dag_folder=str(DAGS_DIR))


@pytest.fixture(scope="module")
def dag(dagbag):
    return dagbag.dags["remote_de_jobs"]


def test_no_import_errors(dagbag):
    assert dagbag.import_errors == {}


def test_dependencies(dag):
    downstream = {t.task_id: t.downstream_task_ids for t in dag.tasks}
    assert downstream == {"extract_load": {"dbt_build"}, "dbt_build": {"notify"}, "notify": set()}


def test_schedule_and_safety_settings(dag):
    assert dag.timezone.name == "Europe/Madrid"
    assert dag.catchup is False
    assert dag.max_active_runs == 1
    assert all(t.retries == 2 for t in dag.tasks)


def test_one_failed_source_does_not_block_dbt(dag):
    assert dag.get_task("dbt_build").trigger_rule == "all_done"
