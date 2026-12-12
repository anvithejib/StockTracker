
CREATE OR REPLACE FUNCTION buy_stock(
    p_user_id INT,
    p_ticker VARCHAR,
    p_quantity INT,
    p_price NUMERIC
) RETURNS VOID AS $$
BEGIN
    INSERT INTO Transactions (user_id, stock_ticker, type, quantity, price, timestamp)
    VALUES (p_user_id, p_ticker, 'BUY', p_quantity, p_price, CURRENT_TIMESTAMP);
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION sell_stock(
    p_user_id INT,
    p_ticker VARCHAR,
    p_quantity INT,
    p_price NUMERIC
) RETURNS VOID AS $$
DECLARE
    existing_shares INT;
    total_earnings NUMERIC;
BEGIN
    SELECT quantity INTO existing_shares FROM Portfolio WHERE user_id = p_user_id AND stock_ticker = p_ticker;
    IF existing_shares IS NULL OR existing_shares < p_quantity THEN
        RAISE EXCEPTION 'Not enough shares to sell';
    END IF;
    total_earnings := p_quantity * p_price;
    IF existing_shares = p_quantity THEN
        DELETE FROM Portfolio WHERE user_id = p_user_id AND stock_ticker = p_ticker;
    ELSE
        UPDATE Portfolio SET quantity = quantity - p_quantity WHERE user_id = p_user_id AND stock_ticker = p_ticker;
    END IF;
    UPDATE Users SET balance = balance + total_earnings WHERE user_id = p_user_id;
    INSERT INTO Transactions (user_id, stock_ticker, type, quantity, price, timestamp)
    VALUES (p_user_id, p_ticker, 'SELL', p_quantity, p_price, CURRENT_TIMESTAMP);
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION get_high_stocks()
RETURNS TABLE (ticker VARCHAR, name VARCHAR, high_52 NUMERIC, low_52 NUMERIC) AS $$
BEGIN
    RETURN QUERY
    SELECT ticker, name, high_52, low_52
    FROM Stock
    WHERE high_52 >= 2.1 * low_52  -- ✅ 52W High is at least 2.1x the Low
    ORDER BY high_52 DESC;         -- ✅ Sort by highest high_52 first
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION get_low_stocks()
RETURNS TABLE (ticker VARCHAR, name VARCHAR, high_52 NUMERIC, low_52 NUMERIC) AS $$
BEGIN
    RETURN QUERY
    SELECT ticker, name, high_52, low_52
    FROM Stock
    WHERE low_52 = low_52  -- ✅ Ensures low_52 is unchanged (1x itself)
    ORDER BY low_52 ASC;   -- ✅ Sort by lowest low_52 first
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION filter_stocks(
    min_eps NUMERIC,
    max_pe NUMERIC
) RETURNS TABLE (ticker VARCHAR, name VARCHAR, eps NUMERIC, pe NUMERIC) AS $$
BEGIN
    RETURN QUERY
    SELECT s.ticker, s.name, yf.eps_growth, ma.pe_ratio
    FROM Stock s
    JOIN Yearly_Financials yf ON s.ticker = yf.stock_ticker
    JOIN Market_Analysis ma ON s.ticker = ma.stock_ticker
    WHERE yf.eps_growth >= min_eps AND ma.pe_ratio <= max_pe;
END;
$$ LANGUAGE plpgsql;


CREATE OR REPLACE FUNCTION get_user_portfolio(user_id_param INT)
RETURNS TABLE (
    stock_ticker VARCHAR(10),
    stock_name VARCHAR(255),
    quantity INT,
    avg_price NUMERIC(10,2),
    current_price NUMERIC(10,2),
    total_investment NUMERIC(15,2),
    current_value NUMERIC(15,2),
    profit_loss NUMERIC(15,2),
    profit_loss_pct NUMERIC(6,2),
    total_portfolio_investment NUMERIC(15,2),
    total_portfolio_value NUMERIC(15,2),
    total_portfolio_pnl NUMERIC(15,2)
) AS $$
BEGIN
    RETURN QUERY
    SELECT
        s.ticker AS stock_ticker,
        s.name AS stock_name,
        p.quantity,
        p.avg_price,
        s.price AS current_price,
        (p.quantity * p.avg_price) AS total_investment,
        (p.quantity * s.price) AS current_value,
        (p.quantity * s.price) - (p.quantity * p.avg_price) AS profit_loss,
        ROUND(
            ((p.quantity * s.price) - (p.quantity * p.avg_price)) / NULLIF((p.quantity * p.avg_price), 0) * 100,
            2
        ) AS profit_loss_pct,
        (SELECT SUM(p2.quantity * p2.avg_price)
         FROM Portfolio p2 WHERE p2.user_id = user_id_param) AS total_portfolio_investment,
        (SELECT SUM(p2.quantity * s2.price)
         FROM Portfolio p2
         JOIN Stock s2 ON p2.stock_ticker = s2.ticker
         WHERE p2.user_id = user_id_param) AS total_portfolio_value,
        (SELECT SUM((p2.quantity * s2.price) - (p2.quantity * p2.avg_price))
         FROM Portfolio p2
         JOIN Stock s2 ON p2.stock_ticker = s2.ticker
         WHERE p2.user_id = user_id_param) AS total_portfolio_pnl
    FROM Portfolio p
    JOIN Stock s ON p.stock_ticker = s.ticker
    WHERE p.user_id = user_id_param;
END;
$$ LANGUAGE plpgsql;



CREATE OR REPLACE FUNCTION get_portfolio_summary(user_id_param INT)
RETURNS TABLE(stock_name TEXT, total_shares INT, total_value NUMERIC) AS $$
BEGIN
    RETURN QUERY
    SELECT s.name, SUM(t.quantity) AS total_shares,
           SUM(t.quantity * sp.price) AS total_value
    FROM Transactions t
    JOIN Stock s ON t.stock_id = s.stock_id
    JOIN Stock_Prices sp ON s.stock_id = sp.stock_id
    WHERE t.user_id = user_id_param AND sp.date = CURRENT_DATE
    GROUP BY s.name;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION get_moving_averages(stock_ticker TEXT)
RETURNS TABLE (
    stock_id INT,
    ticker TEXT,
    moving_avg_50 DECIMAL(10,2),
    moving_avg_200 DECIMAL(10,2)
) AS $$
BEGIN
    RETURN QUERY
    SELECT
        s.stock_id, s.ticker,
        (SELECT AVG(price) FROM Stock_Prices WHERE stock_id = s.stock_id AND date >= CURRENT_DATE - INTERVAL '50 days') AS moving_avg_50,
        (SELECT AVG(price) FROM Stock_Prices WHERE stock_id = s.stock_id AND date >= CURRENT_DATE - INTERVAL '200 days') AS moving_avg_200
    FROM Stock s
    WHERE s.ticker = stock_ticker;
END;
$$ LANGUAGE plpgsql;
