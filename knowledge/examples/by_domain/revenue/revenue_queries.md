# Revenue Analysis Queries

## Total Revenue

Calculate total revenue for a period:

```sql
SELECT
    SUM(amount) as total_revenue,
    COUNT(*) as transaction_count,
    AVG(amount) as avg_transaction_value
FROM transactions
WHERE status = 'completed'
  AND transaction_type = 'purchase'
  AND completed_at >= CURRENT_DATE - INTERVAL '30 days';
```

## Revenue by Day

Daily revenue breakdown:

```sql
SELECT
    DATE(completed_at) as date,
    SUM(amount) as revenue,
    COUNT(*) as transactions,
    COUNT(DISTINCT customer_id) as unique_customers
FROM transactions
WHERE status = 'completed'
  AND transaction_type = 'purchase'
GROUP BY DATE(completed_at)
ORDER BY date DESC;
```

## Revenue by Customer Segment

Segment-level revenue analysis:

```sql
SELECT
    c.segment,
    SUM(t.amount) as total_revenue,
    COUNT(DISTINCT c.customer_id) as customer_count,
    SUM(t.amount) / COUNT(DISTINCT c.customer_id) as revenue_per_customer
FROM transactions t
JOIN customers c ON t.customer_id = c.customer_id
WHERE t.status = 'completed'
  AND t.transaction_type = 'purchase'
GROUP BY c.segment
ORDER BY total_revenue DESC;
```

## Month-over-Month Growth

Calculate revenue growth:

```sql
WITH monthly_revenue AS (
    SELECT
        DATE_TRUNC('month', completed_at) as month,
        SUM(amount) as revenue
    FROM transactions
    WHERE status = 'completed'
      AND transaction_type = 'purchase'
    GROUP BY DATE_TRUNC('month', completed_at)
)
SELECT
    month,
    revenue,
    LAG(revenue) OVER (ORDER BY month) as prev_month_revenue,
    (revenue - LAG(revenue) OVER (ORDER BY month)) / LAG(revenue) OVER (ORDER BY month) * 100 as growth_pct
FROM monthly_revenue
ORDER BY month DESC;
```

## Top Revenue Customers

Identify highest value customers:

```sql
SELECT
    c.customer_id,
    c.email,
    c.segment,
    c.total_spent,
    c.total_orders,
    c.total_spent / NULLIF(c.total_orders, 0) as avg_order_value
FROM customers c
WHERE c.status = 'active'
ORDER BY c.total_spent DESC
LIMIT 100;
```
