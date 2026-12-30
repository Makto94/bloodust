CREATE TABLE seat (id int PRIMARY KEY, places int NOT NULL);
INSERT INTO seat VALUES (1, 2), (2, 2), (3, 4), (4, 4), (5, 8);
CREATE TABLE booking (
  id bigserial PRIMARY KEY,
  seat int NOT NULL REFERENCES seat,
  day date NOT NULL,
  hour time NOT NULL,
  name text NOT NULL CHECK (length(name) BETWEEN 1 AND 80),
  UNIQUE (seat, day, hour) -- this line, not the code, makes a double booking impossible
);
