-- What the statements of main.blood need.
DROP TABLE IF EXISTS twin_shape, twin_written;
CREATE TABLE twin_shape (id int PRIMARY KEY, v int NOT NULL);
INSERT INTO twin_shape VALUES (1, 7);
CREATE TABLE twin_written (id bigint NOT NULL);
