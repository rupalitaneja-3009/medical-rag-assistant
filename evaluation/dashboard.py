import os
import json
import pandas as pd
import streamlit as st

# Configure page metadata
st.set_page_config(
    page_title="Medical RAG Evaluation Dashboard",
    page_icon="🏥",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom premium styling
st.markdown("""
<style>
    .reportview-container {
        background: #0f1116;
    }
    .metric-card {
        background-color: #1e222b;
        border-radius: 8px;
        padding: 20px;
        border: 1px solid #2e3440;
        box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
        text-align: center;
    }
    .metric-value {
        font-size: 2.2rem;
        font-weight: 700;
        color: #4c566a;
        margin: 0;
    }
    .metric-title {
        font-size: 0.9rem;
        color: #d8dee9;
        text-transform: uppercase;
        letter-spacing: 0.1em;
        margin-bottom: 5px;
    }
</style>
""", unsafe_allow_html=True)

SUMMARY_PATH = "evaluation/results/evaluation_summary.json"
RESULTS_PATH = "evaluation/results/evaluation_results.json"

@st.cache_data
def load_eval_data():
    if not os.path.exists(SUMMARY_PATH) or not os.path.exists(RESULTS_PATH):
        return None, None
        
    with open(SUMMARY_PATH, 'r') as f:
        summary = json.load(f)
    with open(RESULTS_PATH, 'r') as f:
        results = json.load(f)
        
    return summary, results

summary, results = load_eval_data()

st.title("🏥 Medical RAG Assistant - Evaluation Dashboard")
st.markdown("Monitor and measure retrieval-augmented generation accuracy, patient-level isolation, and LLM groundedness.")

if not summary or not results:
    st.warning("⚠️ No evaluation results found. Please run the evaluation script first to generate metrics:")
    st.code("python evaluation/run_evaluation.py", language="bash")
    st.stop()

# Layout: Metric Cards Row 1
col1, col2, col3, col4, col5 = st.columns(5)

with col1:
    st.metric(label="Total Questions", value=summary["totalQuestions"])
with col2:
    st.metric(label="Hit Rate @ 5", value=f"{summary['hitRateAt5'] * 100:.1f}%")
with col3:
    st.metric(label="Recall @ 5", value=f"{summary['recallAt5'] * 100:.1f}%")
with col4:
    st.metric(label="MRR", value=f"{summary['mrr']:.3f}")
with col5:
    st.metric(label="Groundedness", value=f"{summary['groundedness'] * 100:.1f}%")

# Layout: Metric Cards Row 2
col6, col7, col8, col9, col10 = st.columns(5)

with col6:
    st.metric(label="Citation Accuracy", value=f"{summary['citationAccuracy'] * 100:.1f}%")
with col7:
    st.metric(label="No-Answer Accuracy", value=f"{summary['noAnswerAccuracy'] * 100:.1f}%")
with col8:
    st.metric(label="P95 Latency", value=f"{summary['p95LatencyMs']:.0f} ms")
with col9:
    st.metric(label="Avg Tokens", value=f"{summary['avgInputTokens'] + summary['avgOutputTokens']:.0f}")
with col10:
    st.metric(label="Total Cost (USD)", value=f"${summary['totalCostUSD']:.4f}")

st.markdown("---")

# Filter Sidebar
st.sidebar.header("🔍 Filters")
status_filter = st.sidebar.multiselect(
    "Query Status",
    options=["PASSED", "FAILED_METRICS"],
    default=["PASSED", "FAILED_METRICS"]
)

patient_filter = st.sidebar.selectbox(
    "Patient ID",
    options=["All"] + list(set(r["patientId"] for r in results))
)

should_answer_filter = st.sidebar.selectbox(
    "Expect Answer?",
    options=["All", "Yes (shouldAnswer=True)", "No (shouldAnswer=False)"]
)

# Apply filters
filtered_results = results
if status_filter:
    filtered_results = [r for r in filtered_results if r["status"] in status_filter]
if patient_filter != "All":
    filtered_results = [r for r in filtered_results if r["patientId"] == patient_filter]
if should_answer_filter != "All":
    expected_bool = should_answer_filter.startswith("Yes")
    filtered_results = [r for r in filtered_results if r["shouldAnswer"] == expected_bool]

st.subheader(f"Detailed Results ({len(filtered_results)} matching queries)")

df = pd.DataFrame(filtered_results)
if not df.empty:
    # Display simplified table
    display_df = df[[
        "id", "patientId", "question", "status", "latencyMs", "cost", 
        "hitRate", "semanticSimilarity", "citationCorrectness", "groundedness", "noAnswerAccuracy"
    ]].copy()
    
    # Rename columns for clarity
    display_df.columns = [
        "ID", "Patient ID", "Question", "Status", "Latency (ms)", "Cost ($)", 
        "Hit Rate", "Semantic Sim", "Citation Acc", "Groundedness", "No-Answer Acc"
    ]
    
    st.dataframe(display_df, use_container_width=True)
    
    st.markdown("---")
    st.subheader("🔬 Failed-Case and Citation Analysis")
    
    # Select question to inspect details
    selected_id = st.selectbox("Select Question ID to Inspect", options=df["id"].tolist())
    
    selected_record = next(r for r in results if r["id"] == selected_id)
    
    det_col1, det_col2 = st.columns(2)
    
    with det_col1:
        st.markdown(f"**Question:** {selected_record['question']}")
        st.markdown(f"**Patient ID:** `{selected_record['patientId']}`")
        st.markdown(f"**Expected Chunk IDs:** `{selected_record['expectedChunkIds']}`")
        st.markdown(f"**Returned Chunk IDs:** `{selected_record['returnedChunkIds']}`")
        
        st.info(f"**Expected Answer:**\n{selected_record['expectedAnswer']}")
        
    with det_col2:
        status_color = "🟢" if selected_record["status"] == "PASSED" else "🔴"
        st.markdown(f"**Status:** {status_color} {selected_record['status']}")
        st.markdown(f"**Latency:** {selected_record['latencyMs']:.0f} ms")
        st.markdown(f"**Cost:** ${selected_record['cost']:.5f}")
        
        st.success(f"**Generated Answer:**\n{selected_record['generatedAnswer']}")
        
    st.markdown("#### Citations and Groundedness")
    if selected_record["citations"]:
        cit_df = pd.DataFrame(selected_record["citations"])
        st.table(cit_df)
    else:
        st.write("No citations returned.")
        
else:
    st.write("No queries matching active filters.")
