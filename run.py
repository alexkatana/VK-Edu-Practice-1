import argparse
import csv
import json
import os
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from uuid import uuid4

ROOT = Path(__file__).resolve().parent
RESULTS = Path(os.getenv("RESULTS_DIR", "/results"))
TRINO_URL = os.getenv("TRINO_URL", "http://trino:8080").rstrip("/")
BUCKET = "lakehouse"
LAYOUTS = [
    ("parquet_zstd", "PARQUET", "ZSTD"),
    ("parquet_gzip", "PARQUET", "GZIP"),
    ("orc_zstd", "ORC", "ZSTD"),
    ("orc_snappy", "ORC", "SNAPPY"),
]
COLUMNS = {
    "part": "partkey, brand, type, size",
    "partsupp": "partkey, suppkey, availqty, supplycost",
    "supplier": "suppkey, name, comment",
}
HEADERS = {"X-Trino-User": "lakehouse-student", "X-Trino-Source": "p1-q16"}


def query(sql):
    start = time.perf_counter()
    request = Request(f"{TRINO_URL}/v1/statement", data=sql.encode("utf-8"), headers=HEADERS)
    rows = []
    while True:
        with urlopen(request, timeout=120) as response:
            page = json.load(response)
        if error := page.get("error"):
            raise RuntimeError(f"{page.get('id')}: {error.get('errorName')}: {error['message']}\n{sql}")
        rows.extend(page.get("data") or [])
        if not page.get("nextUri"):
            break
        uri = urlsplit(page["nextUri"])
        suffix = uri.path + (f"?{uri.query}" if uri.query else "")
        request = Request(TRINO_URL + suffix, headers=HEADERS)
    stats = page.get("stats") or {}
    return rows, {
        "query_id": page.get("id"),
        "wall_ms": round((time.perf_counter() - start) * 1000, 2),
        "server_ms": stats.get("elapsedTimeMillis"),
        "processed_rows": stats.get("processedRows"),
        "processed_bytes": stats.get("processedBytes"),
    }


def execute(sql):
    return query(sql)[0]


def load_sql(name, **tables):
    return (ROOT / "sql" / f"{name}.sql").read_text(encoding="utf-8").format(**tables)


def wait_for(check, service):
    deadline = time.monotonic() + 150
    while True:
        try:
            return check()
        except Exception as error:
            if time.monotonic() >= deadline:
                raise RuntimeError(f"{service} не готов: {error}") from error
            time.sleep(3)


def prepare_storage():
    from minio import Minio
    from minio.error import S3Error

    store = Minio(
        os.environ["MINIO_ENDPOINT"],
        access_key=os.environ["MINIO_ACCESS_KEY"],
        secret_key=os.environ["MINIO_SECRET_KEY"],
        secure=False,
    )
    found = wait_for(lambda: store.bucket_exists(BUCKET), "Silo")
    if not found:
        try:
            store.make_bucket(BUCKET)
        except S3Error as error:
            if error.code != "BucketAlreadyOwnedByYou":
                raise
    return store


def qualified(namespace, table):
    return f"lake.{namespace}.{table}"


def metadata_table(table, suffix):
    catalog, schema, name = table.split(".")
    metadata_name = "$".join((name, suffix))
    return f'{catalog}.{schema}."{metadata_name}"'


def table_stats(table):
    file_table = metadata_table(table, "files")
    rows = execute(f"SELECT count(*) FROM {table}")[0][0]
    files, file_bytes = execute(
        f"SELECT count(*), coalesce(sum(file_size_in_bytes), 0) FROM {file_table} WHERE content = 0"
    )[0]
    return {"rows": rows, "files": files, "bytes": file_bytes}


def create_table(table, selection, fmt="PARQUET", codec="ZSTD"):
    _, stats = query(
        f"CREATE TABLE {table} WITH (format = '{fmt}', compression_codec = '{codec}') AS\n{selection}"
    )
    return stats


def write_csv(path, headers, values):
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(headers)
        writer.writerows(values)


def matched(actual, expected, stage):
    if actual != expected:
        raise RuntimeError(f"{stage}: results differ (actual={len(actual)}, expected={len(expected)})")


def schema_demo(namespace, silver):
    sample = qualified(namespace, "silver_evolution_demo")
    copy = qualified(namespace, "silver_snapshot_copy")
    create_table(sample, f"SELECT partkey, suppkey, supply_cost FROM {silver} ORDER BY partkey, suppkey LIMIT 50")
    snapshots = metadata_table(sample, "snapshots")
    snapshot = execute(f"SELECT snapshot_id FROM {snapshots} ORDER BY committed_at DESC LIMIT 1")[0][0]
    original = execute(f"SELECT count(*) FROM {sample}")[0][0]
    execute(f"ALTER TABLE {sample} ADD COLUMN quality_status varchar")
    old_nulls = execute(f"SELECT count(*) FROM {sample} WHERE quality_status IS NULL")[0][0]
    execute(f"INSERT INTO {sample} SELECT partkey, suppkey, supply_cost, 'verified' FROM {sample} LIMIT 1")
    create_table(copy, f"SELECT partkey, suppkey, supply_cost FROM {sample} FOR VERSION AS OF {snapshot}")
    current = execute(f"SELECT count(*) FROM {sample}")[0][0]
    restored = execute(f"SELECT count(*) FROM {copy}")[0][0]
    if old_nulls != original or current != original + 1 or restored != original:
        raise RuntimeError("Schema evolution / snapshot checks failed")
    return {
        "demo_table": sample, "snapshot_id": snapshot, "null_after_add": old_nulls,
        "rows_before": original, "rows_current": current, "rows_restored": restored,
        "restored_table": copy,
    }


def duckdb_probe(store, part_table, expected_count):
    import duckdb

    file_table = metadata_table(part_table, "files")
    urls = execute(f"SELECT file_path FROM {file_table} WHERE content = 0 ORDER BY file_path")
    with TemporaryDirectory() as folder, duckdb.connect() as db:
        paths = []
        for index, (url,) in enumerate(urls):
            uri = urlsplit(url)
            target = Path(folder) / f"part-{index:04}.parquet"
            store.fget_object(uri.netloc, uri.path.lstrip("/"), str(target))
            paths.append(str(target))
        count = db.execute("SELECT count(*) FROM read_parquet(?)", [paths]).fetchone()[0]
        brands = db.execute(
            "SELECT brand, count(*) AS parts FROM read_parquet(?) GROUP BY brand ORDER BY parts DESC, brand LIMIT 5",
            [paths],
        ).fetchall()
    if count != expected_count:
        raise RuntimeError(f"DuckDB Bronze count {count} != Trino {expected_count}")
    return {"engine": f"DuckDB {duckdb.__version__}", "table": part_table, "files": len(urls), "rows": count, "top_brands": brands}


def write_summary(namespace, scale, benchmark, layers, reference, checks):
    lines = [
        "# Результаты замеров", "",
        f"Масштаб **{scale}**. Схема **lake.{namespace}**. Строк в Gold: **{len(reference)}**.", "",
        "| Формат | Кодек | Байт | МБ | Файлов | CTAS, мс (медиана) | Q16, мс (медиана) | Строк Q16 |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in benchmark:
        lines.append(f"| {row['format']} | {row['codec']} | {row['bytes']} | {row['bytes']/1_000_000:.3f} | {row['files']} | {row['write_ms']:.2f} | {row['query_ms']:.2f} | {row['q16_rows']} |")
    lines.extend([
        "", "| Слой | Таблица | Строк | Байт | Файлов | Формат | Кодек |",
        "|---|---|---:|---:|---:|---|---|",
    ])
    for row in layers:
        lines.append(f"| {row['layer']} | {row['table']} | {row['rows']} | {row['bytes']} | {row['files']} | {row['format']} | {row['codec']} |")
    smallest = min(benchmark, key=lambda row: row["bytes"])
    writer = min(benchmark, key=lambda row: row["write_ms"])
    fastest = min(benchmark, key=lambda row: row["query_ms"])
    by_name = {row["layout"]: row for row in benchmark}
    zstd, gzip = by_name["parquet_zstd"], by_name["parquet_gzip"]
    compared = (zstd["bytes"] / gzip["bytes"] - 1) * 100
    lines.extend([
        "", f"Минимальный объём показал **{smallest['layout']}**. Быстрее всего по медиане записался **{writer['layout']}**, "
        f"а Q16 быстрее выполнился на **{fastest['layout']}**. "
        f"Разница объёма Parquet/ZSTD относительно Parquet/GZIP составила **{compared:+.2f}%**. "
        "Результаты относятся к этому окружению и масштабу.", "",
        f"Из снапшота {checks['schema']['snapshot_id']} восстановлено {checks['schema']['rows_restored']} строк. "
        f"После добавления колонки у {checks['schema']['null_after_add']} старых строк значение NULL.", "",
        f"DuckDB прочитал {checks['duckdb']['rows']} строк Bronze из {checks['duckdb']['files']} файлов Silo. "
        "Число строк совпало с Trino.",
    ])
    (RESULTS / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def rotated(index):
    offset = index % len(LAYOUTS)
    return LAYOUTS[offset:] + LAYOUTS[:offset]


def run(scale, repeats, write_runs):
    RESULTS.mkdir(parents=True, exist_ok=True)
    store = prepare_storage()
    wait_for(lambda: execute("SELECT version()"), "Trino")
    namespace = "q16_" + datetime.now(UTC).strftime("%y%m%d_%H%M%S") + "_" + uuid4().hex[:5]
    execute(f"CREATE SCHEMA lake.{namespace} WITH (location = 's3://{BUCKET}/{namespace}/')")
    sources = {name: f"tpch.{scale}.{name}" for name in COLUMNS}
    expected_counts = {name: execute(f"SELECT count(*) FROM {table}")[0][0] for name, table in sources.items()}
    reference = execute(load_sql("q16", **sources))
    if not reference:
        raise RuntimeError("TPC-H Q16 returned no groups")
    print(f"Reference Q16: {len(reference)} rows, {expected_counts}", flush=True)

    layouts = {}
    write_samples = {name: [] for name, _, _ in LAYOUTS}
    for trial in range(write_runs):
        for tag, fmt, codec in rotated(trial):
            tables = {}
            samples = {}
            for name, columns in COLUMNS.items():
                suffix = "" if trial == 0 else f"_r{trial + 1}"
                table = qualified(namespace, f"{tag}_{name}{suffix}")
                tables[name] = table
                samples[name] = create_table(table, f"SELECT {columns} FROM {sources[name]}", fmt, codec)
            write_samples[tag].append(samples)
            if trial == 0:
                layouts[tag] = tables
            print(f"Bronze {tag}, write trial {trial + 1}: {sum(row['wall_ms'] for row in samples.values()):.2f} ms", flush=True)

    baseline = layouts["parquet_zstd"]
    silver = qualified(namespace, "silver_parts_suppliers")
    gold = qualified(namespace, "gold_q16")
    create_table(silver, load_sql("silver", **baseline))
    create_table(gold, load_sql("gold", silver=silver))
    gold_rows = execute(f"SELECT * FROM {gold} ORDER BY supplier_cnt DESC, brand, type, size")
    matched(gold_rows, reference, "Gold / TPC-H")

    benchmark = []
    query_samples = {name: [] for name, _, _ in LAYOUTS}
    raw_stats = {}
    for tag, _, _ in LAYOUTS:
        raw_stats[tag] = {name: table_stats(table) for name, table in layouts[tag].items()}
        for name, info in raw_stats[tag].items():
            if info["rows"] != expected_counts[name]:
                raise RuntimeError(f"Bronze row count differs for {tag}/{name}")
        matched(execute(load_sql("q16", **layouts[tag])), reference, f"Warm-up {tag}")

    for attempt in range(repeats):
        for tag, _, _ in rotated(attempt):
            rows, stats = query(load_sql("q16", **layouts[tag]))
            matched(rows, reference, tag)
            query_samples[tag].append(stats)

    for tag, fmt, codec in LAYOUTS:
        benchmark.append({
            "layout": tag, "format": fmt, "codec": codec,
            "bytes": sum(row["bytes"] for row in raw_stats[tag].values()),
            "files": sum(row["files"] for row in raw_stats[tag].values()),
            "write_ms": round(median(sum(row["wall_ms"] for row in trial.values()) for trial in write_samples[tag]), 2),
            "query_ms": round(median(row["wall_ms"] for row in query_samples[tag]), 2),
            "q16_rows": len(reference),
        })
    layers = [
        {"layer": "Bronze", "table": name, "format": "PARQUET", "codec": "ZSTD", **raw_stats["parquet_zstd"][name]}
        for name in COLUMNS
    ]
    layers.extend(
        {"layer": layer, "table": table.split(".")[-1], "format": "PARQUET", "codec": "ZSTD", **table_stats(table)}
        for layer, table in (("Silver", silver), ("Gold", gold))
    )
    checks = {"schema": schema_demo(namespace, silver), "duckdb": duckdb_probe(store, baseline["part"], expected_counts["part"])}
    print(json.dumps(checks, ensure_ascii=False), flush=True)

    write_csv(RESULTS / "gold_q16.csv", ["brand", "type", "size", "supplier_cnt"], gold_rows)
    write_csv(RESULTS / "benchmark.csv", list(benchmark[0]), [list(row.values()) for row in benchmark])
    write_csv(RESULTS / "layers.csv", list(layers[0]), [list(row.values()) for row in layers])
    report = {
        "scale": scale, "namespace": namespace, "trino": execute("SELECT version()")[0][0],
        "source_counts": expected_counts, "write_trials": write_samples, "query_trials": query_samples,
        "bronze_table_stats": raw_stats, "checks": checks, "q16_matches_source": True,
    }
    (RESULTS / "runs.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_summary(namespace, scale, benchmark, layers, reference, checks)
    print("Q16 pipeline, benchmark, schema evolution, snapshot and DuckDB checks passed.", flush=True)


def schema_name(value):
    if value != "tiny" and not re.fullmatch(r"sf[1-9][0-9]{0,2}", value):
        raise argparse.ArgumentTypeError("Use tiny or sf followed by an integer from 1 to 999")
    return value


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scale", default="sf1", type=schema_name)
    parser.add_argument("--repeats", default=3, type=int)
    parser.add_argument("--write-runs", default=2, type=int)
    args = parser.parse_args()
    if not 1 <= args.repeats <= 10 or not 1 <= args.write_runs <= 5:
        parser.error("Use 1–10 read repetitions and 1–5 write repetitions")
    run(args.scale, args.repeats, args.write_runs)


if __name__ == "__main__":
    main()
