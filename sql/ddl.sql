CREATE TABLE IF NOT EXISTS customers (
    customer_id TEXT PRIMARY KEY,
    customer_name TEXT NOT NULL,
    segment TEXT NOT NULL CHECK (segment IN ('enterprise', 'mid_market', 'smb')),
    region TEXT NOT NULL CHECK (region IN ('NA', 'EMEA', 'APAC')),
    signup_month TEXT NOT NULL,
    is_internal INTEGER NOT NULL CHECK (is_internal IN (0, 1))
);

CREATE TABLE IF NOT EXISTS monthly_subscriptions (
    month TEXT NOT NULL,
    customer_id TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('active', 'trial', 'paused', 'churned')),
    mrr_usd REAL NOT NULL CHECK (mrr_usd >= 0),
    PRIMARY KEY (month, customer_id),
    FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
);

CREATE TABLE IF NOT EXISTS monthly_financials (
    month TEXT NOT NULL,
    segment TEXT NOT NULL CHECK (segment IN ('enterprise', 'mid_market', 'smb')),
    region TEXT NOT NULL CHECK (region IN ('NA', 'EMEA', 'APAC')),
    subscription_revenue_usd REAL NOT NULL CHECK (subscription_revenue_usd >= 0),
    cogs_usd REAL NOT NULL CHECK (cogs_usd >= 0),
    PRIMARY KEY (month, segment, region)
);
