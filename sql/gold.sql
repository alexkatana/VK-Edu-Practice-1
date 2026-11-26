SELECT brand, type, size, count(DISTINCT suppkey) AS supplier_cnt
FROM {silver}
GROUP BY brand, type, size
