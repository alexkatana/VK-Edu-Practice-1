SELECT
    ps.partkey,
    ps.suppkey,
    trim(p.brand) AS brand,
    trim(p.type) AS type,
    p.size,
    trim(s.name) AS supplier_name,
    ps.availqty,
    CAST(ps.supplycost AS decimal(15, 2)) AS supply_cost
FROM {partsupp} AS ps
JOIN {part} AS p ON p.partkey = ps.partkey
JOIN {supplier} AS s ON s.suppkey = ps.suppkey
WHERE p.partkey > 0
  AND ps.suppkey > 0
  AND p.brand <> 'Brand#45'
  AND p.type NOT LIKE 'MEDIUM POLISHED%'
  AND p.size IN (49, 14, 23, 45, 19, 3, 36, 9)
  AND s.comment NOT LIKE '%Customer%Complaints%'
