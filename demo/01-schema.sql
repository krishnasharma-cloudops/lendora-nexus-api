CREATE TABLE IF NOT EXISTS customers (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE, city TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS loans (
 id TEXT PRIMARY KEY, customer_id TEXT NOT NULL REFERENCES customers(id), purpose TEXT NOT NULL,
 amount INTEGER NOT NULL CHECK(amount BETWEEN 10000 AND 5000000), monthly_income INTEGER NOT NULL CHECK(monthly_income BETWEEN 1000 AND 10000000),
 tenure_months INTEGER NOT NULL CHECK(tenure_months BETWEEN 3 AND 84), status TEXT NOT NULL CHECK(status IN ('Submitted','Under Review','Approved','Rejected')),
 created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS documents (
 loan_id TEXT NOT NULL REFERENCES loans(id), kind TEXT NOT NULL CHECK(kind IN ('Identity','Income','Address')),
 reference TEXT NOT NULL, verified INTEGER NOT NULL DEFAULT 0 CHECK(verified IN (0,1)), PRIMARY KEY(loan_id,kind)
);
CREATE TABLE IF NOT EXISTS audit_events (
 id TEXT PRIMARY KEY, loan_id TEXT NOT NULL REFERENCES loans(id), event TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_loans_status ON loans(status);
CREATE INDEX IF NOT EXISTS idx_loans_customer ON loans(customer_id);
CREATE INDEX IF NOT EXISTS idx_events_loan ON audit_events(loan_id,created_at);
