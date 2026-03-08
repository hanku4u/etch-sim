# Deploying etch-sim Pipeline on VPS

## Prerequisites

- Docker and Docker Compose installed on your VPS
- The `pangolin` external Docker network already exists
- Ports 8123 (ClickHouse HTTP), 9001 (ClickHouse native), and 3000 (Grafana) available

## Quick Start

```bash
# 1. Create the deploy directory
mkdir -p ~/etch-pipeline && cd ~/etch-pipeline

# 2. Clone the etch-sim repo
git clone https://github.com/hanku4u/etch-sim.git

# 3. Copy deploy files into position
cp etch-sim/deploy/docker-compose.yml .
cp -r etch-sim/deploy/clickhouse .
cp -r etch-sim/deploy/grafana .

# 4. Your directory should look like this:
# ~/etch-pipeline/
#   docker-compose.yml
#   etch-sim/              (cloned repo — Dockerfile is in here)
#   clickhouse/
#     init.sql
#   grafana/
#     provisioning/
#       datasources/clickhouse.yml
#       dashboards/provider.yml
#     dashboards/
#       etch-process.json

# 5. IMPORTANT: If ClickHouse already has existing data, the init.sql
#    only runs on first startup. Create the table manually:
docker exec -i clickhouse clickhouse-client --password clickhouse < clickhouse/init.sql

# 6. Start everything
docker compose up -d --build

# 7. Check that all 4 services are running
docker compose ps
```

## Verify the Pipeline

```bash
# Check simulator is generating data
docker logs etch-sim --tail 20

# Check ingestor is picking up files and inserting into ClickHouse
docker logs ingestor --tail 20

# Verify ClickHouse has data (wait ~30 seconds after startup)
docker exec clickhouse clickhouse-client --password clickhouse \
  --query "SELECT count() AS rows, uniqExact(wafer_id) AS wafers FROM etch_data"

# Check wafer quality distribution
docker exec clickhouse clickhouse-client --password clickhouse \
  --query "SELECT wafer_quality, count(DISTINCT wafer_id) AS wafers FROM etch_data GROUP BY wafer_quality"

# Check TTL is configured
docker exec clickhouse clickhouse-client --password clickhouse \
  --query "SHOW CREATE TABLE etch_data" | grep TTL
```

## Access Grafana

Open `https://grafana.cip-ninjas.com` (or `http://<vps-ip>:3000`).

- **Username**: admin
- **Password**: admin
- The ClickHouse datasource is auto-provisioned
- The "Etch Process Monitor" dashboard is in the "Etch Simulation" folder

## Customizing the Simulator

Edit the `etch-sim` service `command` in `docker-compose.yml`:

```yaml
command: >
  etch-sim recipes/oxide_etch.yaml
  --continuous
  --tools 2          # Number of etch chambers
  --time-scale 50    # 50x real-time (a 5-min etch takes ~6 sec)
  --output-dir /data/parquet
  --format parquet
  --excursion-rate 0.08   # 8% of wafers get anomalies
```

Available recipes: `oxide_etch.yaml`, `silicon_etch.yaml`, `poly_etch.yaml`

After changing, restart:
```bash
docker compose up -d --build etch-sim
```

## TTL Behavior

- **ClickHouse**: Rows where `timestamp` is older than 12 hours are automatically deleted during background merges. This happens periodically (default every ~4 hours). To force a TTL cleanup:
  ```bash
  docker exec clickhouse clickhouse-client --password clickhouse \
    --query "OPTIMIZE TABLE etch_data FINAL"
  ```

- **Parquet files**: Deleted immediately after successful ingestion into ClickHouse. The ingestor also cleans up empty lot directories.

## Troubleshooting

**Ingestor can't connect to ClickHouse**: It retries with exponential backoff for up to 30 attempts. Check `docker logs ingestor` for connection errors.

**No data in Grafana**: Check the time range picker (default: last 30 minutes). If using `--time-scale 50`, data timestamps advance 50x faster than wall clock — you may need to adjust the range.

**ClickHouse init.sql didn't run**: The `/docker-entrypoint-initdb.d/` scripts only execute on first container creation. If the `clickhouse_data` volume already exists, run the DDL manually:
```bash
docker exec -i clickhouse clickhouse-client --password clickhouse < clickhouse/init.sql
```

**Rebuild after code changes**:
```bash
cd ~/etch-pipeline/etch-sim && git pull
cd ~/etch-pipeline && docker compose up -d --build
```
