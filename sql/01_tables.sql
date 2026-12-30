-- One wide city file becomes six linked tables.
CREATE SCHEMA IF NOT EXISTS city;

CREATE TABLE city.department (
    id   smallint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL UNIQUE
);

-- What was asked for. The city writes "English | French" in one column; here each has its own.
CREATE TABLE city.service (
    id            integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    department_id smallint NOT NULL REFERENCES city.department,
    name_en       text NOT NULL,
    name_fr       text NOT NULL,
    UNIQUE (department_id, name_en)
);

CREATE TABLE city.ward (
    id      smallint PRIMARY KEY CHECK (id BETWEEN 1 AND 24),
    name_en text NOT NULL,
    name_fr text NOT NULL,
    area    text NOT NULL
);

CREATE TABLE city.channel (
    id   smallint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL UNIQUE
);

-- Every run of the loader, and what it did.
CREATE TABLE city.load_run (
    id          integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    file_name   text NOT NULL,
    file_sha256 text NOT NULL,
    loaded_at   timestamptz NOT NULL DEFAULT now(),
    rows_read   integer NOT NULL,
    inserted    integer NOT NULL,
    updated     integer NOT NULL,
    unchanged   integer NOT NULL,
    rejected    integer NOT NULL,
    CHECK (rows_read = inserted + updated + unchanged + rejected)  -- no row may go missing
);

-- Rows the loader could not use, kept with the reason.
CREATE TABLE city.rejected_row (
    load_run_id integer NOT NULL REFERENCES city.load_run ON DELETE CASCADE,
    line_number integer NOT NULL,
    reason      text NOT NULL,
    raw         text NOT NULL,
    PRIMARY KEY (load_run_id, line_number)
);

CREATE TABLE city.request (
    id         bigint PRIMARY KEY,                       -- the city's own number
    service_id integer  NOT NULL REFERENCES city.service,
    channel_id smallint NOT NULL REFERENCES city.channel,
    ward_id    smallint REFERENCES city.ward,            -- the city leaves about 1 in 10 blank
    status     text NOT NULL CHECK (status IN ('Active', 'Resolved', 'Cancelled')),
    opened_on  date NOT NULL,
    closed_on  date,
    -- Rounded to about 100 m. Street addresses are not stored: no question here needs them.
    latitude   numeric(5,3),
    longitude  numeric(6,3),
    CHECK (closed_on >= opened_on),
    CHECK ((status = 'Active') = (closed_on IS NULL)),
    CHECK ((latitude IS NULL) = (longitude IS NULL)),
    CHECK (latitude BETWEEN 44.9 AND 45.6 AND longitude BETWEEN -76.4 AND -75.2)
);

-- PostgreSQL does not index foreign keys by itself.
CREATE INDEX request_service_idx ON city.request (service_id);
CREATE INDEX request_ward_idx    ON city.request (ward_id);
CREATE INDEX request_closed_idx  ON city.request (closed_on);
