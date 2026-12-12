
CREATE TABLE IF NOT EXISTS Brokers (
    brokerage_id SERIAL PRIMARY KEY,
    name VARCHAR(255) UNIQUE NOT NULL,
    user_count INT DEFAULT 0
);

CREATE TABLE IF NOT EXISTS Users (
    user_id SERIAL PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    password_hash TEXT NOT NULL,
    brokerage_id INT REFERENCES Brokers(brokerage_id),
    balance NUMERIC(15,2) DEFAULT 0
);

CREATE TABLE IF NOT EXISTS Stock (
    ticker VARCHAR(20) PRIMARY KEY,
    name VARCHAR(255) NOT NULL,
    price NUMERIC(10,2),
    high_52 NUMERIC(10,2),
    low_52 NUMERIC(10,2)
);

CREATE TABLE IF NOT EXISTS Transactions (
    transaction_id SERIAL PRIMARY KEY,
    user_id INT REFERENCES Users(user_id),
    stock_ticker VARCHAR(20) REFERENCES Stock(ticker),
    type VARCHAR(10) CHECK (type IN ('BUY', 'SELL')),
    quantity INT CHECK (quantity > 0),
    price NUMERIC(10,2),
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS Quarterly_Financials (
    stock_ticker VARCHAR(20) REFERENCES Stock(ticker),
    quarter VARCHAR(10) NOT NULL,
    eps_growth NUMERIC(5,2),
    revenue_growth NUMERIC(5,2),
    profit NUMERIC(15,2),
    earnings NUMERIC(15,2),
    PRIMARY KEY (stock_ticker, quarter)
);

CREATE TABLE IF NOT EXISTS Yearly_Financials (
    stock_ticker VARCHAR(20) REFERENCES Stock(ticker),
    year INT NOT NULL,
    eps_growth NUMERIC(5,2),
    revenue_growth NUMERIC(5,2),
    profit NUMERIC(15,2),
    earnings NUMERIC(15,2),
    PRIMARY KEY (stock_ticker, year)
);

CREATE TABLE IF NOT EXISTS Portfolio (
    user_id INT REFERENCES Users(user_id),
    stock_ticker VARCHAR(20) REFERENCES Stock(ticker),
    quantity INT CHECK (quantity >= 0),
    avg_price NUMERIC(10,2),
    PRIMARY KEY (user_id, stock_ticker)
);

CREATE TABLE IF NOT EXISTS Market_Analysis (
    stock_ticker VARCHAR(20) REFERENCES Stock(ticker) PRIMARY KEY,
    pe_ratio NUMERIC(10,2),
    dividend_yield NUMERIC(5,2),
    market_cap NUMERIC(15,2),
    volume BIGINT
);
