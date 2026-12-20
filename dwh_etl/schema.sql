-- ============================================================================
-- DATA WAREHOUSE STAR SCHEMA (PostgreSQL 15+)
-- Đồ án Cơ sở 4: Cross-Platform Chess System
-- ============================================================================

-- 1. Dimension Tables
CREATE TABLE IF NOT EXISTS dim_players (
    player_key      BIGSERIAL PRIMARY KEY,
    username        VARCHAR(120) UNIQUE NOT NULL,
    elo_bracket     VARCHAR(32)  NOT NULL,  -- '<1000', '1000-1499', '1500-1999', '2000+'
    platform        VARCHAR(20)  NOT NULL DEFAULT 'lichess'
);

CREATE TABLE IF NOT EXISTS dim_openings (
    opening_key     SERIAL PRIMARY KEY,
    eco_code        VARCHAR(10)  NOT NULL,
    opening_name    VARCHAR(200) NOT NULL,
    UNIQUE (eco_code, opening_name)
);

CREATE TABLE IF NOT EXISTS dim_time (
    time_key        INT PRIMARY KEY,        -- YYYYMMDD
    full_date       DATE NOT NULL,
    year            INT  NOT NULL,
    month           INT  NOT NULL,
    day             INT  NOT NULL,
    quarter         INT  NOT NULL
);

-- 2. Fact Tables
CREATE TABLE IF NOT EXISTS fact_games (
    game_key          BIGSERIAL PRIMARY KEY,
    white_player_key  BIGINT REFERENCES dim_players(player_key),
    black_player_key  BIGINT REFERENCES dim_players(player_key),
    opening_key       INT    REFERENCES dim_openings(opening_key),
    time_key          INT    REFERENCES dim_time(time_key),
    white_elo         INT    NOT NULL,
    black_elo         INT    NOT NULL,
    result            VARCHAR(10) NOT NULL, -- '1-0', '0-1', '1/2-1/2'
    total_plies       INT    NOT NULL,
    avg_acpl          NUMERIC(6,2) DEFAULT 0.0,
    is_cheat_flagged  BOOLEAN NOT NULL DEFAULT FALSE
);

-- 3. Range-Partitioned Fact Moves Table (theo năm)
CREATE TABLE IF NOT EXISTS fact_moves (
    move_key        BIGSERIAL,
    game_key        BIGINT NOT NULL,
    played_year     INT    NOT NULL,
    ply_number      INT    NOT NULL,
    uci             VARCHAR(10) NOT NULL,
    is_capture      BOOLEAN NOT NULL DEFAULT FALSE,
    is_check        BOOLEAN NOT NULL DEFAULT FALSE,
    centipawn_loss  INT     NOT NULL DEFAULT 0,
    move_time_sec   NUMERIC(6,2) DEFAULT 0.0,
    PRIMARY KEY (move_key, played_year)
) PARTITION BY RANGE (played_year);

CREATE TABLE IF NOT EXISTS fact_moves_2025 PARTITION OF fact_moves
    FOR VALUES FROM (2025) TO (2026);

CREATE TABLE IF NOT EXISTS fact_moves_2026 PARTITION OF fact_moves
    FOR VALUES FROM (2026) TO (2027);

-- Indexes tối ưu truy vấn OLAP
CREATE INDEX IF NOT EXISTS idx_fact_games_opening ON fact_games(opening_key);
CREATE INDEX IF NOT EXISTS idx_fact_games_time    ON fact_games(time_key);
CREATE INDEX IF NOT EXISTS idx_fact_games_flagged ON fact_games(is_cheat_flagged);
