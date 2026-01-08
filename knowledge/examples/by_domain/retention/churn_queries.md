# Churn Analysis Queries

## Churn Rate Calculation

Calculate the overall churn rate for customers:

```sql
SELECT
    COUNT(CASE WHEN status = 'churned' THEN 1 END) * 100.0 / COUNT(*) as churn_rate,
    COUNT(CASE WHEN status = 'churned' THEN 1 END) as churned_customers,
    COUNT(*) as total_customers
FROM customers
WHERE created_at < CURRENT_DATE - INTERVAL '90 days';
```

## Monthly Churn Trend

Track churn rate over time:

```sql
SELECT
    DATE_TRUNC('month', updated_at) as month,
    COUNT(CASE WHEN status = 'churned' THEN 1 END) as newly_churned,
    COUNT(*) as total_customers,
    COUNT(CASE WHEN status = 'churned' THEN 1 END) * 100.0 / COUNT(*) as churn_rate
FROM customers
GROUP BY DATE_TRUNC('month', updated_at)
ORDER BY month DESC;
```

## Identify At-Risk Customers

Find customers who haven't purchased recently:

```sql
SELECT
    customer_id,
    email,
    last_purchase_date,
    CURRENT_DATE - last_purchase_date as days_since_purchase,
    total_spent,
    segment
FROM customers
WHERE status = 'active'
  AND last_purchase_date < CURRENT_DATE - INTERVAL '60 days'
  AND last_purchase_date >= CURRENT_DATE - INTERVAL '90 days'
ORDER BY total_spent DESC;
```

## Churn by Segment

Analyze churn rates across customer segments:

```sql
SELECT
    segment,
    COUNT(*) as total_customers,
    COUNT(CASE WHEN status = 'churned' THEN 1 END) as churned,
    COUNT(CASE WHEN status = 'churned' THEN 1 END) * 100.0 / COUNT(*) as churn_rate
FROM customers
WHERE created_at < CURRENT_DATE - INTERVAL '90 days'
GROUP BY segment
ORDER BY churn_rate DESC;
```

## Revenue Lost to Churn

Calculate revenue impact of churned customers:

```sql
SELECT
    c.segment,
    COUNT(DISTINCT c.customer_id) as churned_customers,
    SUM(c.total_spent) as historical_revenue,
    AVG(c.total_spent) as avg_customer_value
FROM customers c
WHERE c.status = 'churned'
GROUP BY c.segment
ORDER BY historical_revenue DESC;
```
