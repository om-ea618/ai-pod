-- morning-risk-recon schema
-- shorts are stored as negative quantity

CREATE TABLE IF NOT EXISTS teams (
    team_id             INTEGER PRIMARY KEY,
    team_name           TEXT    NOT NULL UNIQUE,
    portfolio_manager   TEXT    NOT NULL,
    max_gross_exposure  REAL    NOT NULL,
    max_net_exposure    REAL    NOT NULL,
    max_daily_loss      REAL    NOT NULL
);

CREATE TABLE IF NOT EXISTS securities (
    ticker        TEXT PRIMARY KEY,
    company_name  TEXT NOT NULL,
    sector        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS our_positions (
    position_date  TEXT    NOT NULL,
    team_id        INTEGER NOT NULL,
    ticker         TEXT    NOT NULL,
    quantity       INTEGER NOT NULL,
    PRIMARY KEY (position_date, team_id, ticker),  -- stops a team booking the same name twice in a day
    FOREIGN KEY (team_id) REFERENCES teams (team_id),
    FOREIGN KEY (ticker)  REFERENCES securities (ticker)
);

-- the PB only sees the fund total, so no team_id here
CREATE TABLE IF NOT EXISTS broker_positions (
    position_date  TEXT    NOT NULL,
    ticker         TEXT    NOT NULL,
    quantity       INTEGER NOT NULL,
    PRIMARY KEY (position_date, ticker)
);

CREATE TABLE IF NOT EXISTS prices (
    price_date   TEXT NOT NULL,
    ticker       TEXT NOT NULL,
    close_price  REAL NOT NULL,
    PRIMARY KEY (price_date, ticker),
    FOREIGN KEY (ticker) REFERENCES securities (ticker)
);

-- not filled yet, want to store each day's numbers for trend reporting later
CREATE TABLE IF NOT EXISTS daily_snapshots (
    snapshot_date   TEXT    NOT NULL,
    team_id         INTEGER NOT NULL,
    gross_exposure  REAL    NOT NULL,
    net_exposure    REAL    NOT NULL,
    daily_pnl       REAL    NOT NULL,
    PRIMARY KEY (snapshot_date, team_id),
    FOREIGN KEY (team_id) REFERENCES teams (team_id)
);
