import oracledb

conn = oracledb.connect(
    user="accelerator",
    password="accelerator123",
    host="localhost",
    port=1521,
    service_name="XE"
)

cur = conn.cursor()

query_key = 3

cur.execute("""
SELECT sql_id,
       query_text
FROM query_catalog
WHERE query_key = :1
""", [query_key])

sql_id, query_text = cur.fetchone()

cur.execute(f"""
EXPLAIN PLAN FOR
{query_text}
""")

cur.execute("""
SELECT PLAN_TABLE_OUTPUT
FROM TABLE(DBMS_XPLAN.DISPLAY())
""")

plan_rows = cur.fetchall()

for row in plan_rows:
    print(row[0])

for row in plan_rows:

    cur.execute("""
    INSERT INTO QUERY_EXPLAIN_PLAN
    (
        QUERY_KEY,
        SQL_ID,
        PLAN_LINE,
        GENERATED_TIME
    )
    VALUES
    (
        :1,
        :2,
        :3,
        SYSDATE
    )
    """,
    [
        query_key,
        sql_id,
        row[0]
    ])

conn.commit()

