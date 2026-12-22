-- MySQL 8+. Load the two pandas outputs once into a new schema.
CREATE DATABASE pharma_review CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;
USE pharma_review;

CREATE TABLE basket (
    product VARCHAR(90) UNIQUE NOT NULL,
    ndc CHAR(11) PRIMARY KEY,
    scripts BIGINT UNSIGNED NOT NULL,
    packages INT UNSIGNED NOT NULL,
    anchor_scripts BIGINT UNSIGNED NOT NULL,
    form VARCHAR(10) NOT NULL,
    fills DECIMAL(20,12) NOT NULL,
    CHECK (scripts >= anchor_scripts AND anchor_scripts > 0 AND fills > 0)
);
CREATE TABLE price_snapshot (
    as_of DATE NOT NULL,
    ndc CHAR(11) NOT NULL,
    ticks INT UNSIGNED NOT NULL,
    PRIMARY KEY (as_of, ndc),
    FOREIGN KEY (ndc) REFERENCES basket(ndc),
    CHECK (ticks > 0)
);
