import streamlit as st
import pandas as pd
import oracledb
from optimizer_engine import optimize_query
from st_aggrid import AgGrid
from st_aggrid import GridOptionsBuilder

# =========================
# DATABASE CONNECTION
# =========================

@st.cache_resource
def get_connection():
    return oracledb.connect(
        user="accelerator",
        password="accelerator123",
        host="localhost",
        port=1521,
        service_name="XE"
    )

conn = get_connection()

if "plan" not in st.session_state:
    st.session_state["plan"] = None

if "optimization_result" not in st.session_state:
    st.session_state["optimization_result"] = None

if "query_text" not in st.session_state:
    st.session_state["query_text"] = None

# =========================
# FETCH TOP QUERIES
# =========================

def get_top_queries(top_k):

    query = f"""
    SELECT
        QUERY_KEY,
        SQL_ID,
        EXECUTIONS,
        TOTAL_ELAPSED_TIME,
        BUFFER_GETS,
        DISK_READS,
        IMPACT_SCORE
    FROM QUERY_IMPACT_SCORE_VW
    ORDER BY IMPACT_SCORE DESC
    FETCH FIRST {top_k} ROWS ONLY
    """

    return pd.read_sql(query, conn)

# =========================
# FETCH QUERY DETAILS
# =========================

def get_query_details(query_key):

    cursor = conn.cursor()

    cursor.execute("""
        SELECT
            qc.QUERY_KEY,
            qc.SQL_ID,
            qc.QUERY_TEXT,
            v.EXECUTIONS,
            v.TOTAL_ELAPSED_TIME,
            v.BUFFER_GETS,
            v.DISK_READS,
            v.IMPACT_SCORE
        FROM QUERY_CATALOG qc
        JOIN QUERY_IMPACT_SCORE_VW v
            ON qc.QUERY_KEY = v.QUERY_KEY
        WHERE qc.QUERY_KEY = :1
    """, [int(query_key)])

    return cursor.fetchone()

# =========================
# GENERATE EXPLAIN PLAN
# =========================

def generate_explain_plan(query_key):

    cursor = conn.cursor()

    cursor.execute("""
        SELECT QUERY_TEXT
        FROM QUERY_CATALOG
        WHERE QUERY_KEY = :1
    """, [int(query_key)])

    row = cursor.fetchone()

    if not row:
        return []

    query_text = row[0]

    # Convert CLOB to string if needed
    if hasattr(query_text, "read"):
        query_text = query_text.read()

    query_text = query_text.strip().rstrip(";")

    try:

        cursor.execute(f"""
        EXPLAIN PLAN FOR
        {query_text}
        """)

        cursor.execute("""
            SELECT PLAN_TABLE_OUTPUT
            FROM TABLE(DBMS_XPLAN.DISPLAY())
        """)

        rows = cursor.fetchall()

        plan_output = [r[0] for r in rows]

        return {
            "raw": plan_output,
            "text": "\n".join(plan_output)
        }

    except Exception as e:

        return [f"ERROR: {str(e)}"]


# =========================
# PAGE CONFIG
# =========================

st.set_page_config(
    page_title="Query Optimization Accelerator",
    layout="wide", 
    initial_sidebar_state="collapsed"
)

st.markdown("""
<style>

.block-container{
    padding-top:1rem;
    padding-left:2rem;
    padding-right:2rem;
    max-width:100%;
}

[data-testid="stMetricValue"]{
    font-size:2rem;
}

div[data-testid="stDataFrame"]{
    border-radius:12px;
}

</style>
""", unsafe_allow_html=True)

st.title("Query Optimizer")

# =========================
# TOP QUERIES
# =========================

top_k = st.selectbox(
    "Top Queries",
    [10, 25, 50, 100],
    index=0
)

df = get_top_queries(top_k)

if df.empty:
    st.error("No queries found")
    st.stop()

st.subheader(
    f"Top {top_k} High Impact Queries"
)

gb = GridOptionsBuilder.from_dataframe(df)

gb.configure_selection(
    "single",
    use_checkbox=False
)

gb.configure_grid_options(
    rowSelection="single"
)

grid_response = AgGrid(
    df,
    gridOptions=gb.build(),
    height=325,
    fit_columns_on_grid_load=True,
    theme="streamlit"
)

selected_rows = grid_response["selected_rows"]

# Default selection = highest impact query

if (
    selected_rows is None
    or (
        isinstance(
            selected_rows,
            pd.DataFrame
        )
        and selected_rows.empty
    )
):

    selected_query = int(
        df.iloc[0]["QUERY_KEY"]
    )

else:

    if isinstance(
        selected_rows,
        pd.DataFrame
    ):

        selected_query = int(
            selected_rows.iloc[0]["QUERY_KEY"]
        )

    else:

        selected_query = int(
            selected_rows[0]["QUERY_KEY"]
        )

# =========================
# QUERY DETAILS
# =========================

details = get_query_details(selected_query)

if details:

    (
        query_key,
        sql_id,
        query_text,
        executions,
        elapsed,
        buffer_gets,
        disk_reads,
        impact_score
    ) = details

    st.markdown("---")

    m1,m2,m3,m4 = st.columns(4)

    m1.metric(
        "Executions",
        f"{executions:,}"
    )

    m2.metric(
        "Elapsed Time",
        f"{elapsed:,}"
    )

    m3.metric(
        "Buffer Gets",
        f"{buffer_gets:,}"
    )

    m4.metric(
        "Impact Score",
        impact_score
    )

    st.subheader("Original Query")

    st.code(
        query_text,
        language="sql"
    )

    c1,c2 = st.columns([1,1])

with c1:

    if st.button(
        "Generate Explain Plan",
        use_container_width=True
    ):

        plan_result = generate_explain_plan(
            selected_query
        )

        st.session_state[
            "plan"
        ] = plan_result

        st.session_state[
            "query_text"
        ] = query_text

with c2:

    if st.button(
        "Generate Optimizations",
        use_container_width=True
    ):

        plan_result = st.session_state.get(
            "plan"
        )

        if not plan_result:

            st.warning(
                "Generate Explain Plan first"
            )

        else:

            result = optimize_query(
                st.session_state[
                    "query_text"
                ],
                plan_result["raw"]
            )

            st.session_state[
                "optimization_result"
            ] = result

st.markdown("<div style='height:50px'></div>", unsafe_allow_html=True)

# =========================
# TABS
# =========================

main_tab1, main_tab2, main_tab3 = st.tabs(
    [
        "Execution Plan",
        "Analysis",
        "Optimization"
    ]
)

# =========================
# EXECUTION PLAN TAB
# =========================

with main_tab1:

    if st.session_state["plan"]:

        plan_text = st.session_state[
            "plan"
        ]["text"]

        c1,c2,c3,c4 = st.columns(4)

        c1.metric(
            "Full Scans",
            plan_text.count(
                "TABLE ACCESS FULL"
            )
        )

        c2.metric(
            "Hash Joins",
            plan_text.count(
                "HASH JOIN"
            )
        )

        c3.metric(
            "Sorts",
            plan_text.count(
                "SORT"
            )
        )

        c4.metric(
            "Views",
            plan_text.count(
                "VIEW"
            )
        )

        st.subheader(
            "Execution Plan"
        )

        st.code(
            plan_text,
            language="text"
        )

# =========================
# ANALYSIS
# =========================

with main_tab2:

    if st.session_state["optimization_result"]:

        result = st.session_state[
            "optimization_result"
        ]

        features = result["features"]
        plan = result["plan_analysis"]

        # =====================
        # TOP SECTION
        # =====================

        left, divider, right = st.columns(
            [1, 0.03, 1]
        )

        with left:

            st.subheader(
                "SQL Complexity"
            )

            r1c1, r1c2 = st.columns(2)

            r1c1.metric(
                "Subqueries",
                features["subqueries"]
            )

            r1c2.metric(
                "Joins",
                features["joins"]
            )

            r2c1, r2c2 = st.columns(2)

            r2c1.metric(
                "Aggregates",
                features["aggregates"]
            )

            r2c2.metric(
                "Functions",
                features["functions"]
            )

        with divider:

            st.markdown(
                """
                <div style="
                    border-left:1px solid #374151;
                    height:220px;
                    margin:auto;
                ">
                </div>
                """,
                unsafe_allow_html=True
            )

        with right:

            st.subheader(
                "Plan Analysis"
            )

            r1c1, r1c2 = st.columns(2)

            r1c1.metric(
                "Full Scans",
                plan["full_scans"]
            )

            r1c2.metric(
                "Hash Joins",
                plan["hash_joins"]
            )

            r2c1, r2c2 = st.columns(2)

            r2c1.metric(
                "Nested Loops",
                plan["nested_loops"]
            )

            r2c2.metric(
                "Sorts",
                plan["sorts"]
            )

        st.markdown("---")

        # =====================
        # ISSUES
        # =====================

        st.subheader(
            "Detected Issues"
        )

        if result["issues"]:

            for issue in result["issues"]:

                issue = (
                    issue
                    .replace("_", " ")
                    .title()
                )

                st.markdown(
                    f"🔸 {issue}"
                )

        else:

            st.success(
                "No issues detected"
            )

# =========================
# OPTIMIZATION
# =========================

with main_tab3:

    if st.session_state["optimization_result"]:

        result = st.session_state[
            "optimization_result"
        ]

        rewrites = result["rewrites"]

        if rewrites:

            rewrite = rewrites[0]

        else:

            rewrite = {
                "optimized_query":
                "No rewrite generated.",

                "reason":
                "No rewrite pattern matched."
            }

        # ==================================
        # QUERY COMPARISON
        # ==================================

        st.subheader("Query Comparison")

        q1, q2 = st.columns(2)

        with q1:

            st.markdown(
                "##### Original Query"
            )

            st.code(
                st.session_state[
                    "query_text"
                ],
                language="sql"
            )

        with q2:

            st.markdown(
                "##### Optimized Query"
            )

            st.code(
                rewrite[
                    "optimized_query"
                ],
                language="sql"
            )

        st.markdown("---")

        # ==================================
        # IMPACT SUMMARY + INDEXES
        # ==================================

        c1, c2 = st.columns(2)

        with c1:

            st.subheader(
                "Optimization Rules Applied"
            )

            if result["issues"]:

                for issue in result[
                    "issues"
                ]:

                    st.markdown(
                        f"🔹 {issue.replace('_',' ').title()}"
                    )

            else:

                st.success(
                    "No optimization opportunities detected."
                )

        with c2:

            st.subheader(
                "Index Suggestions"
            )

            found_index = False

            for rec in result[
                "recommendations"
            ]:

                if "index_sql" in rec:

                    found_index = True

                    st.code(
                        rec[
                            "index_sql"
                        ],
                        language="sql"
                    )

            if not found_index:

                st.success(
                    "No additional indexes required."
                )

        st.markdown("---")

        # ==================================
        # PERFORMANCE IMPACT
        # ==================================

        st.subheader(
            "Performance Impact"
        )

        p1, p2, p3, p4 = st.columns(4)

        p1.metric(
            "Expected Gain",
            "20-60%"
        )

        p2.metric(
            "Full Scans",
            result[
                "plan_analysis"
            ]["full_scans"]
        )

        p3.metric(
            "Hash Joins",
            result[
                "plan_analysis"
            ]["hash_joins"]
        )

        p4.metric(
            "Sort Operations",
            result[
                "plan_analysis"
            ]["sorts"]
        )

        st.markdown("---")

#         # ==================================
#         # RULES APPLIED
#         # ==================================

# st.subheader(
#     "Optimization Rules Applied"
# )

# if result["issues"]:

#     for issue in result[
#         "issues"
#     ]:

#         st.markdown(
#             f"🔹 {issue.replace('_',' ').title()}"
#         )

# else:

#     st.success(
#         "No optimization opportunities detected."
#     )