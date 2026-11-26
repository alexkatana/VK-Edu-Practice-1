# Docker evidence

Run at 2026-11-26T14:13:01.4251065+03:00
Scale: sf1, query trials: 3, write trials: 2

## docker compose up -d --wait --wait-timeout 180 postgres silo trino

~~~text
 Container vk-p1-q16-silo-1  Running
 Container vk-p1-q16-postgres-1  Recreate
 Container vk-p1-q16-postgres-1  Recreated
 Container vk-p1-q16-trino-1  Recreate
 Container vk-p1-q16-trino-1  Recreated
 Container vk-p1-q16-postgres-1  Starting
 Container vk-p1-q16-postgres-1  Started
 Container vk-p1-q16-postgres-1  Waiting
 Container vk-p1-q16-postgres-1  Healthy
 Container vk-p1-q16-trino-1  Starting
 Container vk-p1-q16-trino-1  Started
 Container vk-p1-q16-postgres-1  Waiting
 Container vk-p1-q16-trino-1  Waiting
 Container vk-p1-q16-silo-1  Waiting
 Container vk-p1-q16-silo-1  Healthy
 Container vk-p1-q16-postgres-1  Healthy
 Container vk-p1-q16-trino-1  Healthy
~~~

Exit code: 0

## docker compose ps -a

~~~text
NAME                   IMAGE                                     COMMAND                  SERVICE    CREATED          STATUS                    PORTS
vk-p1-q16-postgres-1   postgres:17.12-bookworm                   "docker-entrypoint.s…"   postgres   27 seconds ago   Up 25 seconds (healthy)   5432/tcp
vk-p1-q16-silo-1       pgsty/silo:RELEASE.2026-11-12T00-00-00Z   "/usr/bin/docker-ent…"   silo       13 hours ago     Up 46 seconds             9000/tcp
vk-p1-q16-trino-1      trinodb/trino:480                         "/usr/lib/trino/bin/…"   trino      27 seconds ago   Up 21 seconds (healthy)   127.0.0.1:57350->8080/tcp
~~~

Exit code: 0

## docker ps --filter label=com.docker.compose.project=vk-p1-q16

~~~text
CONTAINER ID   IMAGE                                     COMMAND                  CREATED          STATUS                    PORTS                       NAMES
e8091857ebaf   trinodb/trino:480                         "/usr/lib/trino/bin/…"   27 seconds ago   Up 21 seconds (healthy)   127.0.0.1:57350->8080/tcp   vk-p1-q16-trino-1
a263fc5861d2   postgres:17.12-bookworm                   "docker-entrypoint.s…"   27 seconds ago   Up 25 seconds (healthy)   5432/tcp                    vk-p1-q16-postgres-1
5005756f2ba5   pgsty/silo:RELEASE.2026-11-12T00-00-00Z   "/usr/bin/docker-ent…"   13 hours ago     Up 47 seconds             9000/tcp                    vk-p1-q16-silo-1
~~~

Exit code: 0

## docker compose port trino 8080

~~~text
127.0.0.1:57350
~~~

Exit code: 0

## docker compose run --rm --no-deps --build -T bench python run.py --scale sf1 --repeats 3 --write-runs 2

~~~text
#1 [internal] load local bake definitions
#1 reading from stdin 405B 0.0s done
#1 DONE 0.0s

#2 [internal] load build definition from Dockerfile
#2 transferring dockerfile: 209B done
#2 DONE 0.1s

#3 [internal] load metadata for docker.io/library/python:3.13-slim
#3 ...

#4 [auth] library/python:pull token for registry-1.docker.io
#4 DONE 0.0s

#3 [internal] load metadata for docker.io/library/python:3.13-slim
#3 DONE 3.2s

#5 [internal] load .dockerignore
#5 transferring context: 94B done
#5 DONE 0.1s

#6 [internal] load build context
#6 transferring context: 15.89kB done
#6 DONE 0.1s

#7 [1/6] FROM docker.io/library/python:3.13-slim@sha256:7249d5587b78209a006dc4a3b5340678f84ea729239193aa559962cd8c1fce50
#7 resolve docker.io/library/python:3.13-slim@sha256:7249d5587b78209a006dc4a3b5340678f84ea729239193aa559962cd8c1fce50 0.0s done
#7 DONE 0.0s

#8 [3/6] COPY requirements.txt .
#8 CACHED

#9 [4/6] RUN pip install --no-cache-dir -r requirements.txt
#9 CACHED

#10 [5/6] COPY run.py .
#10 CACHED

#11 [2/6] WORKDIR /app
#11 CACHED

#12 [6/6] COPY sql ./sql
#12 CACHED

#13 exporting to image
#13 exporting layers done
#13 exporting manifest sha256:69193846c07ccd79d70f5e350feab22a88825d311a432e624521669053363348 done
#13 exporting config sha256:46892abf4e0e7a6eab71a74c04b0c4eaa1dfe7277e8bfa2a3666ffe3d7ce1397 done
#13 exporting attestation manifest sha256:1f00cc67227e1a9291bb854e8894f0b3557a6c386f04ab377de6fcd49220a5b9 0.0s done
#13 exporting manifest list sha256:24bfea3146206f1f269b308a327b3f49cae81ee0a749effaf3678a883879b0bd
#13 exporting manifest list sha256:24bfea3146206f1f269b308a327b3f49cae81ee0a749effaf3678a883879b0bd 0.0s done
#13 naming to docker.io/library/vk-p1-q16-bench:latest done
#13 unpacking to docker.io/library/vk-p1-q16-bench:latest 0.0s done
#13 DONE 0.2s

#14 resolving provenance for metadata file
#14 DONE 0.0s
Reference Q16: 18314 rows, {'part': 200000, 'partsupp': 800000, 'supplier': 10000}
Bronze parquet_zstd, write trial 1: 4605.25 ms
Bronze parquet_gzip, write trial 1: 2164.03 ms
Bronze orc_zstd, write trial 1: 1889.37 ms
Bronze orc_snappy, write trial 1: 1423.82 ms
Bronze parquet_gzip, write trial 2: 1862.28 ms
Bronze orc_zstd, write trial 2: 1334.30 ms
Bronze orc_snappy, write trial 2: 1381.52 ms
Bronze parquet_zstd, write trial 2: 1396.89 ms
{"schema": {"demo_table": "lake.q16_261126_111336_79543.silver_evolution_demo", "snapshot_id": 6593689809034562691, "null_after_add": 50, "rows_before": 50, "rows_current": 51, "rows_restored": 50, "restored_table": "lake.q16_261126_111336_79543.silver_snapshot_copy"}, "duckdb": {"engine": "DuckDB 1.4.3", "table": "lake.q16_261126_111336_79543.parquet_zstd_part", "files": 1, "rows": 200000, "top_brands": [["Brand#35", 8233], ["Brand#12", 8167], ["Brand#52", 8158], ["Brand#33", 8141], ["Brand#53", 8088]]}}
Q16 pipeline, benchmark, schema evolution, snapshot and DuckDB checks passed.
~~~

Exit code: 0

Result: pipeline and benchmark passed.
