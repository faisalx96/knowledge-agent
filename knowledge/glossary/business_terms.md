# Business Glossary

## Churn

**Definition**: A customer is considered "churned" if they have not made a purchase in the last 90 days from the current date.

**Calculation**:
- Count customers with `last_purchase_date < CURRENT_DATE - 90 days`
- Divide by total customer count

**Related tables**: `customers`, `transactions`, `customer_status`

**SQL Example**:
```sql
SELECT
    COUNT(CASE WHEN status = 'churned' THEN 1 END) * 100.0 / COUNT(*) as churn_rate
FROM customers
WHERE created_at < CURRENT_DATE - INTERVAL '90 days'
```

---

## Active Customer

**Definition**: A customer who has made at least one purchase in the last 30 days.

**Related tables**: `customers`, `transactions`

---

## Revenue

**Definition**: Total monetary value from completed transactions, excluding refunds and cancellations.

**Calculation**:
- Sum of `amount` from `transactions` where `status = 'completed'`

**Related tables**: `transactions`, `orders`, `payments`

---

## Average Order Value (AOV)

**Definition**: The average monetary value of orders over a specific period.

**Calculation**: `Total Revenue / Number of Orders`

**Related tables**: `orders`, `transactions`

---

## Customer Lifetime Value (CLV)

**Definition**: Predicted net profit from the entire future relationship with a customer.

**Calculation**: `Average Order Value x Purchase Frequency x Average Customer Lifespan`

**Related tables**: `customers`, `transactions`, `orders`
