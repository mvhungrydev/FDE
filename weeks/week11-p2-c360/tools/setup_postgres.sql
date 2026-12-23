-- Run once as a Postgres superuser:
--   Mac (Homebrew):  psql postgres -f tools/setup_postgres.sql
--   WSL / Linux:     sudo -u postgres psql -f tools/setup_postgres.sql
CREATE ROLE shipfast LOGIN PASSWORD 'shipfast';
CREATE DATABASE shipfast OWNER shipfast;
