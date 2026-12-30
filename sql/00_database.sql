-- Run once by a PostgreSQL superuser. setup.ps1 does this for you.
-- The two passwords arrive through environment variables, so they never appear in a file or a command.
\set ON_ERROR_STOP on
\getenv owner_pw OTTAWA_OWNER_PW
\getenv reader_pw OTTAWA_READER_PW

CREATE ROLE ottawa311_owner  LOGIN PASSWORD :'owner_pw';   -- builds the tables and loads data
CREATE ROLE ottawa311_reader LOGIN PASSWORD :'reader_pw';  -- can only read
CREATE DATABASE ottawa311 OWNER ottawa311_owner ENCODING 'UTF8' TEMPLATE template0;
REVOKE ALL ON DATABASE ottawa311 FROM PUBLIC;
GRANT CONNECT ON DATABASE ottawa311 TO ottawa311_reader;

\connect ottawa311
REVOKE ALL ON SCHEMA public FROM PUBLIC;
CREATE EXTENSION vector WITH SCHEMA public;                -- for search by meaning, later
GRANT USAGE ON SCHEMA public TO ottawa311_owner, ottawa311_reader;
