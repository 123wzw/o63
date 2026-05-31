CREATE EXTENSION IF NOT EXISTS timescaledb;

CREATE SCHEMA IF NOT EXISTS timeseries;

SELECT create_hypertable('timeseries.gateway_metrics', 'timestamp', if_not_exists => TRUE);
