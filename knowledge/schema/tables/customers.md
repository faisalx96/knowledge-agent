# Table: customers

**Database**: warehouse
**Schema**: public
**Description**: Core customer master table containing all customer information

## Columns

| Column Name | Data Type | Nullable | Description |
|------------|-----------|----------|-------------|
| customer_id | BIGINT | NO | Primary key, unique customer identifier |
| first_name | VARCHAR(100) | YES | Customer's first name |
| last_name | VARCHAR(100) | YES | Customer's last name |
| email | VARCHAR(255) | NO | Customer's email address (unique) |
| phone | VARCHAR(20) | YES | Customer's phone number |
| status | VARCHAR(20) | NO | Customer status: 'active', 'churned', 'suspended' |
| created_at | TIMESTAMP | NO | Account creation timestamp |
| updated_at | TIMESTAMP | NO | Last update timestamp |
| last_purchase_date | DATE | YES | Date of most recent purchase |
| total_orders | INT | YES | Cumulative order count |
| total_spent | DECIMAL(12,2) | YES | Cumulative spending amount |
| segment | VARCHAR(50) | YES | Customer segment: 'premium', 'standard', 'basic' |
| acquisition_source | VARCHAR(100) | YES | How customer was acquired |

## Indexes

- PRIMARY KEY on `customer_id`
- UNIQUE INDEX on `email`
- INDEX on `status`
- INDEX on `segment`
- INDEX on `last_purchase_date`

## Common Joins

- `transactions` via `customer_id`
- `orders` via `customer_id`
- `customer_addresses` via `customer_id`

## Sample Queries

```sql
-- Get active customers
SELECT * FROM customers WHERE status = 'active';

-- Get premium segment customers
SELECT * FROM customers WHERE segment = 'premium';

-- Find churned customers
SELECT * FROM customers
WHERE status = 'churned'
   OR last_purchase_date < CURRENT_DATE - INTERVAL '90 days';
```
