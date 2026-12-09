import json
import os
import random
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

import pandas as pd
from pyspark.sql import Observation, SparkSession, Window
from pyspark.sql import functions as F
from pyspark.sql.types import LongType, StringType, StructField, StructType

DERBY = "org.apache.derby.jdbc.EmbeddedDriver"


def session(**conf):
    builder = (SparkSession.builder.master("local[2]").config("spark.driver.memory", "1g")
               .config("spark.ui.enabled", "false").config("spark.sql.shuffle.partitions", "4")
               .config("spark.sql.session.timeZone", "UTC"))
    for key, value in conf.items():
        builder = builder.config(key, value)
    return builder.getOrCreate()


def rows_per_task(df):
    tagged = df.withColumn("_task", F.spark_partition_id())
    counted = tagged.groupBy("_task").agg(F.count(F.lit(1)).alias("rows"), F.max(F.hash(*df.columns))).collect()
    return {row["_task"]: row["rows"] for row in sorted(counted)}


def python_udf_nodes(df):
    plan = df._jdf.queryExecution().executedPlan().toString()
    return {node: plan.count(node) for node in ("BatchEvalPython", "ArrowEvalPython")}


class NotToOne(AssertionError):
    pass


def checked_to_one_join(fact, dim, key, measure):
    joined = fact.join(dim, key, "left")
    before = fact.agg(F.count(F.lit(1)), F.sum(measure)).first()
    after = joined.agg(F.count(F.lit(1)), F.sum(measure)).first()
    if tuple(before) != tuple(after):
        raise NotToOne(f"rows {before[0]} -> {after[0]}, {measure} {before[1]} -> {after[1]}")
    return joined


@contextmanager
def settings(spark, values):
    saved = {key: spark.conf.get(key, None) for key in values}
    for key, value in values.items():
        spark.conf.set(key, value)
    try:
        yield
    finally:
        for key, value in saved.items():
            if value is None:
                spark.conf.unset(key)
            else:
                spark.conf.set(key, value)


def write_lines(path, rows):
    Path(path).write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return str(path)


def first_error_line(action):
    try:
        action()
    except Exception as error:
        return str(error).strip().splitlines()[0]
    return "accepted"


def case_nullable_relaxed(spark, tmp):
    path = write_lines(Path(tmp) / "orders.json", [{"order_id": 1, "status": "paid"},
                                                   {"order_id": None, "status": "paid"}])
    schema = StructType([StructField("order_id", LongType(), False), StructField("status", StringType(), True)])
    df = spark.read.schema(schema).json(path)
    return {"declared_nullable": schema["order_id"].nullable, "read_nullable": df.schema["order_id"].nullable,
            "null_keys_read": df.filter(F.col("order_id").isNull()).count(),
            "rejected_by_filter": df.count() - df.filter(F.col("order_id").isNotNull()).count(),
            "create_data_frame": first_error_line(lambda: spark.createDataFrame([(None, "paid")], schema))}


def case_repartition_by_day(spark, tmp):
    day = spark.range(100_000).withColumn("order_date", F.lit("2026-11-28"))
    day.createOrReplaceTempView("one_day")
    with settings(spark, {"spark.sql.adaptive.advisoryPartitionSizeInBytes": "64k"}):
        rebalanced = rows_per_task(spark.sql("select /*+ REBALANCE(order_date) */ * from one_day"))
    return {"by_day": rows_per_task(day.repartition(8, "order_date")),
            "round_robin": rows_per_task(day.repartition(8)),
            "salted": rows_per_task(day.repartition(8, "order_date", F.pmod(F.xxhash64("id"), F.lit(8)))),
            "rebalance_sql_hint": rebalanced,
            "rebalance_string": first_error_line(lambda: day.hint("rebalance", "order_date").collect()),
            "rebalance_column": first_error_line(lambda: day.hint("rebalance", F.col("order_date")).collect())}


def latest(df, window=None):
    window = window or Window.partitionBy("order_id").orderBy(F.col("version").desc())
    return df.withColumn("_rank", F.row_number().over(window)).filter("_rank = 1").drop("_rank")


def valid(df):
    return df.filter(F.col("amount_cents") >= 0)


def by_order(frame):
    return {r["order_id"]: (r["version"], r["amount_cents"]) for r in frame.collect()}


def case_clean_order(spark, tmp):
    df = spark.createDataFrame([("o-1", 1, 5000), ("o-1", 2, -500), ("o-2", 1, 700)],
                               "order_id string, version int, amount_cents long")
    newest = latest(df)
    return {"clean_then_dedup": by_order(latest(valid(df))), "dedup_then_clean": by_order(valid(newest)),
            "rejected_latest": sorted(r["order_id"] for r in newest.subtract(valid(newest)).collect())}


def case_unordered_window(spark, tmp):
    rows = [(f"o-{k:03d}", "2026-11-28 10:00:00", seq, f"payload-{seq}") for k in range(200) for seq in (1, 2)]
    tie = Window.partitionBy("order_id").orderBy(F.col("updated_at").desc())
    total = Window.partitionBy("order_id").orderBy(F.col("updated_at").desc(), F.col("ingest_seq").desc())

    def picks(window, ordered_rows, partitions):
        with settings(spark, {"spark.sql.shuffle.partitions": str(partitions)}):
            df = spark.createDataFrame(ordered_rows, "order_id string, updated_at string, ingest_seq int, body string")
            return {r["order_id"]: r["body"] for r in latest(df.repartition(3), window).collect()}

    shuffled = rows[:]
    random.Random(7).shuffle(shuffled)
    def differing(window):
        first, second = picks(window, rows, 2), picks(window, shuffled, 7)
        return sum(first[k] != second[k] for k in first)

    return {"tie_keys_differing": differing(tie), "total_order_keys_differing": differing(total)}


def case_fan_out(spark, tmp):
    fact = spark.createDataFrame([(f"c-{i % 20}", 10) for i in range(100)], "customer_id string, amount long")
    dims = [(f"c-{i}", "retail") for i in range(20)] + [("c-3", "wholesale")]
    dim = spark.createDataFrame(dims, "customer_id string, segment string")
    joined = fact.join(dim, "customer_id", "left")
    try:
        checked_to_one_join(fact, dim, "customer_id", "amount")
        guard = "passed"
    except NotToOne as error:
        guard = str(error)
    return {"rows_in": fact.count(), "rows_out": joined.count(), "sum_in": fact.agg(F.sum("amount")).first()[0],
            "sum_out": joined.agg(F.sum("amount")).first()[0], "guard": guard}


def case_ansi_off(spark, tmp):
    row = spark.sql("select cast(2147483647 as int) + 1 as wrapped, "
                    "cast(12345678901 as decimal(10, 2)) as too_wide").first()
    with settings(spark, {"spark.sql.ansi.enabled": "true"}):
        try:
            spark.sql("select cast(2147483647 as int) + 1").collect()
            ansi_on = "no error"
        except Exception as error:
            ansi_on = type(error).__name__
    return {"ansi_default": spark.conf.get("spark.sql.ansi.enabled"), "int_max_plus_one": row["wrapped"],
            "decimal_too_wide": row["too_wide"], "ansi_on": ansi_on}


def case_session_tz(spark, tmp):
    dates = {}
    for zone in ("UTC", "America/New_York"):
        with settings(spark, {"spark.sql.session.timeZone": zone}):
            dates[zone] = spark.sql("select cast(to_date(cast('2026-11-28T23:30:00-05:00' as timestamp)) as string)"
                                    ).first()[0]
    return dates


def case_python_udf_plan(spark, tmp):
    plus_one = F.udf(lambda v: v + 1, "long")

    @F.pandas_udf("long")
    def plus_one_vectorised(v: pd.Series) -> pd.Series:
        return v + 1

    frame = spark.range(10)
    return {"row_udf": python_udf_nodes(frame.select(plus_one("id"))),
            "pandas_udf": python_udf_nodes(frame.select(plus_one_vectorised("id")))}


def case_coalesce_advisory(spark, tmp):
    wide = spark.range(400_000).selectExpr("id % 1000 as k", "sha2(cast(id as string), 256) as pad")
    counts = {}
    for label, first in (("parallelism_first", "true"), ("advisory_size", "false")):
        with settings(spark, {"spark.sql.shuffle.partitions": "200",
                              "spark.sql.adaptive.advisoryPartitionSizeInBytes": "64m",
                              "spark.sql.adaptive.coalescePartitions.parallelismFirst": first}):
            counts[label] = len(rows_per_task(wide.repartition("k")))
    return counts


def case_broadcast_estimate(spark, tmp):
    path = write_lines(Path(tmp) / "customers.json", [{"customer_id": i, "name": f"customer-{i:012d}",
                                                       "segment": "retail"} for i in range(200_000)])
    schema = "customer_id long, name string, segment string"
    one = spark.read.schema(schema).json(path).filter("customer_id = 1")
    estimate = int(str(one._jdf.queryExecution().optimizedPlan().stats().sizeInBytes()))
    return {"file_bytes": os.path.getsize(path), "filtered_estimate": estimate, "rows_after_filter": one.count(),
            "threshold": int(spark.conf.get("spark.sql.autoBroadcastJoinThreshold").rstrip("b"))}


def final_plan(joined):
    joined.collect()
    return joined._jdf.queryExecution().executedPlan().toString().split("Initial Plan")[0]


def case_broadcast_final_plan(spark, tmp):
    path = write_lines(Path(tmp) / "customers.json", [{"customer_id": i, "name": f"customer-{i:012d}",
                                                       "segment": "retail"} for i in range(200_000)])
    one = spark.read.schema("customer_id long, name string, segment string").json(path).filter(
        "name = 'customer-000000000001'")
    fact = spark.range(3_000_000).withColumn("customer_id", F.col("id") % 1000)
    plans = {}
    for label, adaptive in (("aqe_on", "true"), ("aqe_off", "false")):
        with settings(spark, {"spark.sql.adaptive.enabled": adaptive}):
            plan = final_plan(fact.join(one, "customer_id"))
        plans[label] = {"broadcast_join": "BroadcastHashJoin" in plan, "sort_merge_join": "SortMergeJoin" in plan,
                        "big_side_shuffled": "Exchange hashpartitioning" in plan.split("Range (0, 3000000")[0]}
    return plans


def case_count_jobs(spark, tmp):
    path = write_lines(Path(tmp) / "orders.json", [{"order_id": i % 50, "amount": -1 if i % 13 == 0 else i}
                                                   for i in range(500)])
    raw = spark.read.schema("order_id long, amount long").json(path)

    def jobs(group, action):
        spark.sparkContext.setJobGroup(group, group)
        result = action()
        spark.sparkContext.setLocalProperty("spark.jobGroup.id", None)
        return len(spark.sparkContext.statusTracker().getJobIdsForGroup(group)), result

    separate, by_count = jobs("a5-counts", lambda: (raw.count(), raw.filter("amount < 0").count()))
    tagged = raw.withColumn("outcome", F.when(F.col("amount") < 0, "rejected").otherwise("kept"))
    one_pass, by_group = jobs("a5-aggregate", lambda: {row["outcome"]: row["count"]
                                                       for row in tagged.groupBy("outcome").count().collect()})
    return {"separate_counts_jobs": separate, "one_aggregate_jobs": one_pass, "read": by_count[0],
            "rejected": by_count[1], "aggregate": by_group}


def derby(name):
    return f"jdbc:derby:memory:{name};create=true"


def jdbc_read(spark, url, table, lower, upper, partitions=4):
    return spark.read.jdbc(url, table, column="id", lowerBound=lower, upperBound=upper, numPartitions=partitions,
                           properties={"driver": DERBY})


def case_jdbc_stride(spark, tmp):
    url = derby("a5_stride")
    ids = list(range(1, 1001)) + list(range(5001, 5011))
    spark.createDataFrame([(i,) for i in ids], "id long").write.jdbc(url, "dense", "overwrite", {"driver": DERBY})
    bounded = jdbc_read(spark, url, "dense", 1, 1000)
    last = bounded.withColumn("_task", F.spark_partition_id()).filter("_task = 3 and id > 1000").count()
    gappy = list(range(1, 991)) + list(range(10**9, 10**9 + 10))
    spark.createDataFrame([(i,) for i in gappy], "id long").write.jdbc(url, "gappy", "overwrite", {"driver": DERBY})
    return {"bounds_1_1000": rows_per_task(bounded), "above_bounds_in_last_task": last,
            "min_max_on_gappy_ids": rows_per_task(jdbc_read(spark, url, "gappy", 1, 10**9 + 9))}


def case_jdbc_partial_write(spark, tmp):
    url = derby("a5_partial")
    jvm = spark.sparkContext._jvm
    jvm.java.lang.Class.forName(DERBY)
    connection = jvm.java.sql.DriverManager.getConnection(url)
    connection.createStatement().execute("create table target (id bigint not null, v varchar(8) not null)")
    first, second = (spark.createDataFrame([(i, "ok") for i in ids], "id long, v string").coalesce(1)
                     for ids in (range(10), range(10, 20)))
    failing = spark.createDataFrame([(i, "ok" if i < 4_019 else None) for i in range(20, 4_020)],
                                    "id long, v string").coalesce(1)
    try:
        first.union(second).union(failing).write.jdbc(url, "target", "append", {"driver": DERBY})
        failed = False
    except Exception:
        failed = True
    left = connection.createStatement().executeQuery("select count(*) from target")
    left.next()
    rows_left = left.getLong(1)
    connection.close()
    return {"job_failed": failed, "rows_left": rows_left}


def case_observe(spark, tmp):
    df = spark.createDataFrame([(None if i % 150 == 0 else i,) for i in range(1000)], "order_id long")
    seen = Observation("orders")
    observed = df.observe(seen, F.count(F.lit(1)).alias("rows"),
                          F.sum(F.col("order_id").isNull().cast("int")).alias("null_keys"))
    spark.sparkContext.setJobGroup("a5-observe", "observe")
    observed.write.format("noop").mode("overwrite").save()
    jobs = len(spark.sparkContext.statusTracker().getJobIdsForGroup("a5-observe"))
    spark.sparkContext.setLocalProperty("spark.jobGroup.id", None)
    return dict(seen.get, jobs=jobs)


CASES = {name[len("case_"):]: fn for name, fn in globals().items() if name.startswith("case_")}


def main(argv=None):
    names = (argv if argv is not None else sys.argv[1:]) or list(CASES)
    os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
    spark = session()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            for name in names:
                folder = Path(tmp) / name
                folder.mkdir()
                print(json.dumps({"case": name, **CASES[name](spark, folder)}, default=str))
    finally:
        spark.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
