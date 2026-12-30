-- Search by meaning. A language model turns each service name into a list of numbers (an embedding);
-- names that mean similar things get similar numbers.
CREATE TABLE city.service_embedding (
    service_id integer NOT NULL REFERENCES city.service ON DELETE CASCADE,
    model      text NOT NULL,
    content    text NOT NULL,          -- the exact text given to the model
    embedding  public.vector NOT NULL,
    PRIMARY KEY (service_id, model)
);
-- No vector index on purpose: with under 900 services, comparing them all takes about 16 ms
-- and never misses the best match. An approximate index is worth it at tens of thousands of rows.

-- Ordinary word search. 'english' treats "potholes" and "pothole" as the same word.
CREATE INDEX service_words_idx ON city.service USING gin (to_tsvector('english', name_en));

GRANT SELECT ON city.service_embedding TO ottawa311_reader;
