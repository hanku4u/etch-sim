FROM python:3.12-slim

WORKDIR /app

# Copy project files
COPY pyproject.toml .
COPY src/ src/
COPY recipes/ recipes/

# Install the etch-sim package plus the ingestor dependency
RUN pip install --no-cache-dir . clickhouse-connect

# Copy the ingestor script
COPY scripts/ scripts/

# Default: run the simulator (overridden per-service in compose)
CMD ["etch-sim", "recipes/oxide_etch.yaml", "--continuous", "--tools", "2", "--time-scale", "50"]
