-- The demo orders in the optional test database (docker compose --profile pg up -d postgres).
CREATE TABLE orders (
    order_date date,
    product_category text,
    product_name text,
    region text,
    sales_rep text,
    units_sold integer,
    unit_price numeric,
    revenue numeric,
    discount_pct numeric,
    customer_segment text,
    returned boolean
);
COPY orders FROM '/seed/demo_orders.csv' WITH (FORMAT csv, HEADER true);
ANALYZE orders;
