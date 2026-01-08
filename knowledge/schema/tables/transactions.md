# Table: transactions

**Database**: warehouse
**Schema**: public
**Description**: All financial transactions including purchases, refunds, and adjustments

## Columns

| Column Name | Data Type | Nullable | Description |
|------------|-----------|----------|-------------|
| transaction_id | BIGINT | NO | Primary key, unique transaction identifier |
| customer_id | BIGINT | NO | Foreign key to customers table |
| order_id | BIGINT | YES | Foreign key to orders table |
| transaction_type | VARCHAR(20) | NO | Type: 'purchase', 'refund', 'adjustment' |
| amount | DECIMAL(12,2) | NO | Transaction amount (positive or negative) |
| currency | VARCHAR(3) | NO | Currency code (e.g., 'USD', 'SAR') |
| status | VARCHAR(20) | NO | Status: 'pending', 'completed', 'failed', 'cancelled' |
| payment_method | VARCHAR(50) | YES | Payment method used |
| created_at | TIMESTAMP | NO | Transaction creation timestamp |
| completed_at | TIMESTAMP | YES | Transaction completion timestamp |
| metadata | JSON | YES | Additional transaction metadata |

## Indexes

- PRIMARY KEY on `transaction_id`
- INDEX on `customer_id`
- INDEX on `order_id`
- INDEX on `status`
- INDEX on `created_at`
- INDEX on `transaction_type`

## Common Joins

- `customers` via `customer_id`
- `orders` via `order_id`

## Sample Queries

```sql
-- Calculate total revenue
SELECT SUM(amount) as total_revenue
FROM transactions
WHERE status = 'completed'
  AND transaction_type = 'purchase';

-- Get customer transaction history
SELECT t.*, c.email
FROM transactions t
JOIN customers c ON t.customer_id = c.customer_id
WHERE c.customer_id = 12345
ORDER BY t.created_at DESC;

-- Daily revenue
SELECT
    DATE(completed_at) as date,
    SUM(amount) as daily_revenue
FROM transactions
WHERE status = 'completed'
  AND transaction_type = 'purchase'
GROUP BY DATE(completed_at)
ORDER BY date DESC;
```
