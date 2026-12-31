-- What the statements of main.blood need.
DROP TABLE IF EXISTS twin_shape, twin_written;
CREATE TABLE twin_shape (id int PRIMARY KEY, v int NOT NULL);
INSERT INTO twin_shape VALUES (1, 7);
CREATE TABLE twin_written (id bigint NOT NULL);
-- For hold.py: money that must never appear or vanish, and a rule PostgreSQL checks only at the end.
DROP TABLE IF EXISTS twin_money, twin_moves;
CREATE TABLE twin_money (id int PRIMARY KEY, amount bigint NOT NULL);
INSERT INTO twin_money SELECT i, 1000 FROM generate_series(1, 8) i;
CREATE TABLE twin_moves (id bigint NOT NULL, twin int, UNIQUE (id) DEFERRABLE INITIALLY DEFERRED);
