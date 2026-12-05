# Airflow image extended with dbt.
#
# dbt lives in its own virtualenv (/opt/dbt-venv) instead of Airflow's Python
# environment: both projects pin many shared libraries (jinja2, protobuf,
# sqlparse, ...) and installing them together leads to resolver conflicts or
# subtle breakage. The DAG calls the dbt binary by its absolute path.
FROM apache/airflow:3.4.0-python3.12

USER root
RUN python -m venv /opt/dbt-venv \
    && chown -R airflow:0 /opt/dbt-venv

USER airflow
COPY docker/airflow/requirements-dbt.txt /tmp/requirements-dbt.txt
RUN /opt/dbt-venv/bin/pip install --no-cache-dir -r /tmp/requirements-dbt.txt \
    && /opt/dbt-venv/bin/dbt --version

# Our extract/load package is bind-mounted at /opt/airflow/src (see compose),
# so code changes are picked up without rebuilding the image.
ENV PYTHONPATH=/opt/airflow/src
