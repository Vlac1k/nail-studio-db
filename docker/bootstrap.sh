#!/usr/bin/env bash
set -euo pipefail

psql --set=ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
\getenv owner_password STUDIO_OWNER_PASSWORD
\getenv app_password STUDIO_APP_PASSWORD
CREATE ROLE studio_owner LOGIN PASSWORD :'owner_password';
CREATE ROLE studio_runtime NOLOGIN;
CREATE ROLE studio_app LOGIN PASSWORD :'app_password';
GRANT studio_runtime TO studio_app;
REVOKE ALL ON DATABASE studio FROM PUBLIC;
GRANT CONNECT ON DATABASE studio TO studio_owner, studio_app;
GRANT TEMPORARY ON DATABASE studio TO studio_owner;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
CREATE EXTENSION btree_gist WITH SCHEMA public;
CREATE SCHEMA studio AUTHORIZATION studio_owner;
ALTER ROLE studio_owner IN DATABASE studio SET search_path = studio, public;
ALTER ROLE studio_app IN DATABASE studio SET search_path = studio, public;
SET ROLE studio_owner;
ALTER DEFAULT PRIVILEGES REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
RESET ROLE;
SQL
