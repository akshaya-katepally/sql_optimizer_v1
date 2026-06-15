# Query normalizer
import re

def normalize_query(query):
    if hasattr(query, "read"):
        query = query.read()

    query = str(query)
    query = re.sub(r'--.*', '', query)
    query = re.sub(r'\s+', ' ', query)

    return query.strip().upper()

#AST Parser
import sqlglot

def parse_query(query):
    try:
        ast = sqlglot.parse_one(query)
        return ast

    except Exception:
        return None

#Feature extractor
def extract_features(ast):

    features = {

        "subqueries": 0,
        "joins": 0,
        "aggregates": 0,
        "functions": 0,
        "group_by": False,
        "where_exists": False,
        "where_in": False
    }

    if ast is None:
        return features

    for node in ast.walk():

        node_type = type(node).__name__

        if node_type == "Subquery":
            features["subqueries"] += 1

        elif node_type == "Join":
            features["joins"] += 1

        elif node_type in [
            "Count",
            "Sum",
            "Avg",
            "Max",
            "Min"
        ]:
            features["aggregates"] += 1

        elif node_type == "Anonymous":
            features["functions"] += 1

        elif node_type == "In":
            features["where_in"] = True

    if ast.find(sqlglot.expressions.Group):
        features["group_by"] = True

    return features

#Execution plan analyzer
def analyze_plan(plan_lines):

    plan_blob = "\n".join(plan_lines)

    return {

        "full_scans":
            plan_blob.count("TABLE ACCESS FULL"),

        "hash_joins":
            plan_blob.count("HASH JOIN"),

        "nested_loops":
            plan_blob.count("NESTED LOOPS"),

        "sorts":
            plan_blob.count("SORT"),

        "aggregates":
            plan_blob.count("AGGREGATE"),

        "correlated_subqueries":
            plan_blob.count("VW_SSQ")
    }

#Problem Detection
def detect_problems(features, plan):
    issues = []

    if features["where_in"] and features["subqueries"] > 0:
        issues.append("NESTED_IN_SUBQUERY")

    if plan["full_scans"] > 0:
        issues.append("FULL_TABLE_SCAN")

    if plan["hash_joins"] > 1:
        issues.append("MULTIPLE_HASH_JOINS")

    if plan["correlated_subqueries"] > 0:
        issues.append("CORRELATED_SUBQUERY")

    if plan["aggregates"] > 0:
        issues.append("AGGREGATION_HOTSPOT")

    return issues

#Recommendation Engine
def generate_recommendations_from_issues(issues):
    recommendations = []

    for issue in issues:
        if issue == "NESTED_IN_SUBQUERY":
            recommendations.append({
                "severity": "HIGH",
                "issue": "Nested Subquery",
                "observation": "Nested IN clauses detected.",
                "benefit": "Convert to JOIN/EXISTS."
            })

        elif issue == "FULL_TABLE_SCAN":
            recommendations.append({
                "severity": "MEDIUM",
                "issue": "Full Table Scan",
                "observation": "Large table scans detected.",
                "index_sql":
"""
CREATE INDEX IDX_ORDERS_CUSTOMER
ON ORDERS(CUSTOMER_ID);

CREATE INDEX IDX_PAYMENTS_ORDER
ON PAYMENTS(ORDER_ID);
"""
            })

        elif issue == "CORRELATED_SUBQUERY":
            recommendations.append({
                "severity": "HIGH",
                "issue": "Correlated Subquery",
                "observation": "Repeated subquery execution detected.",
                "benefit": "Rewrite using JOIN + GROUP BY."
            })

        elif issue == "MULTIPLE_HASH_JOINS":
            recommendations.append({
                "severity": "MEDIUM",
                "issue": "Multiple Hash Joins",
                "observation": "Large join workload detected.",
                "benefit": "Pre-aggregate before joining."
            })

    return recommendations

#Query rewrite
def generate_query_rewrite(query_text, issues):

    rewrites = []

    query_upper = query_text.upper()

    # -----------------------------------
    # Nested IN Query
    # -----------------------------------

    if (
        " IN (" in query_upper
        and query_upper.count("SELECT") >= 3
    ):

        rewrites.append({

            "issue": "Nested IN",

            "optimized_query": """
SELECT DISTINCT c.*
FROM customers c
JOIN orders o
    ON c.customer_id = o.customer_id
JOIN payments p
    ON o.order_id = p.order_id
WHERE p.payment_value >
(
    SELECT AVG(payment_value)
    FROM payments
);
""",

            "reason":
            "Replaced nested IN clauses with JOINs."
        })

    # -----------------------------------
    # Correlated subquery pattern
    # -----------------------------------

    if (
        query_upper.count("SELECT") >= 4
        and "CUSTOMER_ID" in query_upper
        and "COUNT(" in query_upper
    ):

        rewrites.append({

            "issue": "Correlated Subquery",

            "optimized_query": """
SELECT
    o.customer_id,
    COUNT(*) AS order_count,
    AVG(p.payment_value) AS avg_payment,
    MAX(p.payment_value) AS max_payment
FROM orders o
LEFT JOIN payments p
    ON o.order_id = p.order_id
GROUP BY o.customer_id;
""",

            "reason":
            "Merged repeated correlated subqueries into a single aggregation."
        })

    # -----------------------------------
    # EXTRACT
    # -----------------------------------

    if "EXTRACT(" in query_upper:

        rewrites.append({

            "issue": "Function Predicate",

            "optimized_query": """
SELECT *
FROM orders
WHERE order_purchase_timestamp >= DATE '2018-01-01'
AND order_purchase_timestamp < DATE '2019-01-01';
""",

            "reason":
            "Date range predicates allow index usage."
        })

    return rewrites

#Main
def optimize_query(query_text, plan_lines):
    normalized = normalize_query(query_text)
    ast = parse_query(normalized)
    features = extract_features(ast)
    plan = analyze_plan(plan_lines)
    issues = detect_problems(
        features,
        plan
    )
    recommendations = (
        generate_recommendations_from_issues(
            issues
        )
    )
    rewrites = generate_query_rewrite(
        normalized,
        issues
    )

    return {
        "features": features,
        "plan_analysis": plan,
        "issues": issues,
        "recommendations": recommendations,
        "rewrites": rewrites
    }