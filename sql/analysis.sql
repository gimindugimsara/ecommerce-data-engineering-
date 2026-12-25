-- Delivered orders are treated as recognized revenue.
-- Total revenue.
SELECT ROUND(COALESCE(SUM(total_amount), 0), 2) AS total_revenue
FROM sales
WHERE order_status = 'delivered';

-- Total number of orders across all statuses.
SELECT COUNT(*) AS total_orders
FROM orders;

-- Monthly recognized revenue.
SELECT DATE_TRUNC('month', order_date)::date AS revenue_month,
       ROUND(SUM(total_amount), 2) AS revenue
FROM sales
WHERE order_status = 'delivered'
GROUP BY revenue_month
ORDER BY revenue_month;

-- Top products by units sold, with revenue as the tiebreaker.
SELECT product_id,
       product_name,
       SUM(quantity) AS units_sold,
       ROUND(SUM(total_amount), 2) AS revenue
FROM sales
WHERE order_status = 'delivered'
GROUP BY product_id, product_name
ORDER BY units_sold DESC, revenue DESC
LIMIT 10;

-- Top customers by delivered-order spend.
SELECT customer_id,
       customer_name,
       ROUND(SUM(total_amount), 2) AS total_spend
FROM sales
WHERE order_status = 'delivered'
GROUP BY customer_id, customer_name
ORDER BY total_spend DESC
LIMIT 10;

-- Recognized revenue by customer city.
SELECT city,
       ROUND(SUM(total_amount), 2) AS revenue
FROM sales
WHERE order_status = 'delivered'
GROUP BY city
ORDER BY revenue DESC;

-- Recognized revenue and units sold by product category.
SELECT category,
       SUM(quantity) AS units_sold,
       ROUND(SUM(total_amount), 2) AS revenue
FROM sales
WHERE order_status = 'delivered'
GROUP BY category
ORDER BY revenue DESC;

-- Average value of a delivered order.
SELECT ROUND(AVG(total_amount), 2) AS average_order_value
FROM sales
WHERE order_status = 'delivered';

-- Cancelled order count and value, reported separately from recognized revenue.
SELECT COUNT(*) AS cancelled_orders,
       ROUND(COALESCE(SUM(total_amount), 0), 2) AS cancelled_order_value
FROM sales
WHERE order_status = 'cancelled';

-- Daily recognized revenue and order volume.
SELECT order_date,
       COUNT(*) AS delivered_orders,
       ROUND(SUM(total_amount), 2) AS revenue
FROM sales
WHERE order_status = 'delivered'
GROUP BY order_date
ORDER BY order_date;
