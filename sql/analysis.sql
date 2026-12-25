-- 1. Total recognized revenue: count completed orders only.
SELECT ROUND(COALESCE(SUM(total_amount), 0), 2) AS total_revenue
FROM sales
WHERE order_status = 'delivered';

-- 2. Number of orders by lifecycle status, with a total row count.
SELECT COUNT(*) AS total_orders
FROM orders;

-- 3. Monthly recognized revenue from delivered orders.
SELECT DATE_TRUNC('month', order_date)::date AS revenue_month,
       ROUND(SUM(total_amount), 2) AS revenue
FROM sales
WHERE order_status = 'delivered'
GROUP BY revenue_month
ORDER BY revenue_month;

-- 4. Best-selling products by units sold and recognized revenue.
SELECT product_id,
       product_name,
       SUM(quantity) AS units_sold,
       ROUND(SUM(total_amount), 2) AS revenue
FROM sales
WHERE order_status = 'delivered'
GROUP BY product_id, product_name
ORDER BY units_sold DESC, revenue DESC
LIMIT 10;

-- 5. Top ten customers ranked by delivered-order spend.
SELECT customer_id,
       customer_name,
       ROUND(SUM(total_amount), 2) AS total_spend
FROM sales
WHERE order_status = 'delivered'
GROUP BY customer_id, customer_name
ORDER BY total_spend DESC
LIMIT 10;

-- 6. Recognized sales by customer city.
SELECT city,
       ROUND(SUM(total_amount), 2) AS revenue
FROM sales
WHERE order_status = 'delivered'
GROUP BY city
ORDER BY revenue DESC;

-- 7. Recognized revenue and units by product category.
SELECT category,
       SUM(quantity) AS units_sold,
       ROUND(SUM(total_amount), 2) AS revenue
FROM sales
WHERE order_status = 'delivered'
GROUP BY category
ORDER BY revenue DESC;

-- 8. Average value of a delivered order.
SELECT ROUND(AVG(total_amount), 2) AS average_order_value
FROM sales
WHERE order_status = 'delivered';

-- 9. Cancelled order count and value (shown separately, not recognized revenue).
SELECT COUNT(*) AS cancelled_orders,
       ROUND(COALESCE(SUM(total_amount), 0), 2) AS cancelled_order_value
FROM sales
WHERE order_status = 'cancelled';

-- 10. Daily recognized revenue and order volume.
SELECT order_date,
       COUNT(*) AS delivered_orders,
       ROUND(SUM(total_amount), 2) AS revenue
FROM sales
WHERE order_status = 'delivered'
GROUP BY order_date
ORDER BY order_date;
