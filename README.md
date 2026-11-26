# VK Education — практическая №1, вариант 4 (Q16)

Локальный Lakehouse для анализа поставщиков деталей. Источник — детерминированный генератор TPC-H в Trino. Фактическая витрина показывает число уникальных поставщиков по бренду, типу и размеру после исключения жалоб.

## Запуск

В PowerShell из папки проекта:

```powershell
.\verify.ps1
```

Первый запуск скачивает образы и устанавливает две зависимости Python. Для запуска Trino нужен достаточный объём памяти Docker Desktop, в Compose контейнер ограничен 4 ГиБ. Прогон по умолчанию использует `sf1`, 2 прогона записи и 3 замера Q16 на каждую комбинацию. Контейнеры Trino, PostgreSQL и Silo остаются запущенными. База и объектное хранилище используют именованные тома, новый прогон создаёт отдельную схему.

Быстрая проверка полного сценария на меньшем наборе:

```powershell
.\verify.ps1 -Scale tiny -Repeats 1 -WriteRuns 1
```

Отдельные команды для Linux или macOS:

```bash
docker compose up -d --wait postgres silo trino
docker compose ps
docker compose run --rm --no-deps --build -T bench python run.py --scale sf1 --repeats 3 --write-runs 2
```

Адрес Trino Web UI выводит `docker compose port trino 8080`. Выполнить запросы из контейнера можно так:

```bash
docker compose exec trino trino --server http://localhost:8080 --user lakehouse-student
```

Для просмотра Bronze используй имя схемы из `results/runs.json` или `results/summary.md`:

```sql
SHOW SCHEMAS FROM lake;
SHOW TABLES FROM lake.<имя_схемы>;
SELECT partkey, brand, type, size FROM lake.<имя_схемы>.parquet_zstd_part LIMIT 10;
```

## Результаты

| Файл | Содержимое |
|---|---|
| `results/docker-evidence.md` | Образы, статусы сервисов, вывод запуска и проверок |
| `results/summary.md` | Таблицы замеров, строки по слоям, фактические выводы |
| `results/benchmark.csv` | Размер, число файлов и медианы времени по формату и кодеку |
| `results/runs.json` | Все прогоны, query ID, серверное время, сравнение результатов и проверка снапшота |
| `results/gold_q16.csv` | Полная витрина Q16 в порядке из задания |
| `results/layers.csv` | Слои и размеры файлов данных |

`docker compose down` останавливает контейнеры. Тома с данными сохраняются.

[Отчёт по форме VK Education](отчет.md)
