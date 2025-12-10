# gradio_frontend.py
# ENHANCED VERSION: Added SQL Query Tab with safety features

import gradio as gr
import pandas as pd
import json
from sqlalchemy import text
from sqlmodel import select, Session, func, col, desc
from database import engine
from models import SpecJob, Evidence, SpecStatus, Variants

# --- BACKEND LOGIC ---

def get_live_stats():
    """Fetches real-time counts for the status bar."""
    try:
        with Session(engine) as session:
            statement = select(SpecJob.spec_status, func.count(SpecJob.spec_job_id)).group_by(SpecJob.spec_status)
            results = session.exec(statement).all()
            stats = {s.value: c for s, c in results}
            
            total_vars = session.exec(select(func.count(Variants.variant_id))).one()
            
        return (
            stats.get("Verified", 0),
            stats.get("Needs_Review", 0),
            stats.get("Pending", 0),
            stats.get("Flagged_Error", 0) + stats.get("Flagged_Not_Found", 0),
            f"Total Database Rows: {total_vars}"
        )
    except Exception as e:
        return 0, 0, 0, 0, f"DB Connection Error: {e}"

def master_query(status_filter, search_text):
    """The Master Search Function - Now with Source URLs for Verified specs."""
    try:
        with Session(engine) as session:
            # Join with Evidence to get the top URL
            query = (
                select(SpecJob, Variants, Evidence.source_url)
                .join(Variants)
                .outerjoin(Evidence)  # LEFT JOIN to show jobs even without evidence
            )
            
            if status_filter and status_filter != "All":
                status_map = {s.value: s for s in SpecStatus}
                if status_filter in status_map:
                    query = query.where(SpecJob.spec_status == status_map[status_filter])
            
            if search_text and search_text.strip():
                term = search_text.strip()
                query = query.where(
                    col(Variants.model_name).contains(term) | 
                    col(Variants.variant_name).contains(term)
                )
            
            query = query.order_by(desc(SpecJob.spec_job_id)).limit(100)
            results = session.exec(query).all()
            
            # Group by job_id to get only the first URL per job
            seen_jobs = set()
            data = []
            for job, variant, source_url in results:
                if job.spec_job_id not in seen_jobs:
                    seen_jobs.add(job.spec_job_id)
                    
                    # Show URL only for Verified jobs
                    display_url = source_url if (job.spec_status == SpecStatus.VERIFIED and source_url) else "-"
                    
                    data.append([
                        job.spec_job_id,
                        f"{variant.model_name} {variant.variant_name}",
                        job.spec_name,
                        job.spec_final_value,
                        job.spec_status.value,
                        display_url
                    ])
            
        if not data:
            return pd.DataFrame(columns=["ID", "Variant", "Spec", "Value", "Status", "Source URL"])
            
        return pd.DataFrame(data, columns=["ID", "Variant", "Spec", "Value", "Status", "Source URL"])
        
    except Exception as e:
        print(f"Query Error: {e}")
        return pd.DataFrame(columns=["Error: Could not connect to DB"])

def get_job_details(job_id):
    """Fetches details for the edit panel when a row is clicked."""
    if not job_id:
        return "Select a row to edit.", "", pd.DataFrame()
    
    try:
        job_id = int(job_id)
    except:
        return "Invalid ID", "", pd.DataFrame()
    
    with Session(engine) as session:
        job = session.get(SpecJob, job_id)
        if not job:
            return "Job not found in DB.", "", pd.DataFrame()
            
        info = f"""
        ### 📝 Editing Job #{job.spec_job_id}
        **Car:** {job.variant.model_name} {job.variant.variant_name}
        **Spec:** `{job.spec_name}`  
        **Status:** `{job.spec_status.value}`
        """
        
        evidence_data = []
        for ev in job.evidence:
            try:
                val = json.loads(ev.extracted_value_json).get("value", "Error")
            except:
                val = ev.extracted_value_json
            evidence_data.append([val, ev.source_url])
            
        return info, job.spec_final_value or "", pd.DataFrame(evidence_data, columns=["Extracted Value", "Source URL"])

def save_changes(job_id, new_val, new_status):
    """Writes changes back to the database."""
    if not job_id: return "No ID selected."
    
    try:
        with Session(engine) as session:
            job = session.get(SpecJob, int(job_id))
            if job:
                job.spec_final_value = new_val
                status_map = {s.value: s for s in SpecStatus}
                if new_status in status_map:
                    job.spec_status = status_map[new_status]
                session.add(job)
                session.commit()
                return f"✅ Saved Job #{job_id}"
        return "Error: Job not found."
    except Exception as e:
        return f"Error Saving: {e}"

# --- NEW: SQL QUERY EXECUTOR ---

def execute_custom_query(query_text):
    """
    Executes a custom SQL query with safety checks.
    Only allows SELECT queries for safety.
    """
    if not query_text or not query_text.strip():
        return pd.DataFrame(), "⚠️ Please enter a query"
    
    query_text = query_text.strip()
    
    # Safety Check: Only allow SELECT queries
    if not query_text.upper().startswith("SELECT"):
        return pd.DataFrame(), "❌ ERROR: Only SELECT queries are allowed for safety. No INSERT/UPDATE/DELETE."
    
    try:
        with Session(engine) as session:
            result = session.execute(text(query_text))
            
            # Convert to DataFrame
            rows = result.fetchall()
            if not rows:
                return pd.DataFrame(), "✅ Query executed successfully but returned 0 rows"
            
            columns = result.keys()
            df = pd.DataFrame(rows, columns=columns)
            
            return df, f"✅ Success! Returned {len(df)} rows"
            
    except Exception as e:
        return pd.DataFrame(), f"❌ Query Error: {str(e)}"

def load_template_query(template_name):
    """Loads pre-written query templates - Now with accurate column names!"""
    
    templates = {
        "Show All Variants": """SELECT variant_id, model_name, variant_name 
FROM variants 
LIMIT 100""",
        
        "Ground Clearance for All Models": """SELECT v.model_name, v.variant_name, sj.spec_final_value, sj.spec_status
FROM specjob sj
JOIN variants v ON sj.variant_id = v.variant_id
WHERE sj.spec_name = 'Ground Clearance'
ORDER BY v.model_name""",
        
        "Evidence for Specific Job": """SELECT e.evidence_id, e.extracted_value_json, e.source_url, e.cleaned_html_snapshot
FROM evidence e
WHERE e.spec_job_id = 1  -- Change this ID to your target job
ORDER BY e.evidence_id""",
        
        "All Flagged Jobs": """SELECT sj.spec_job_id, v.model_name, v.variant_name, sj.spec_name, sj.spec_status
FROM specjob sj
JOIN variants v ON sj.variant_id = v.variant_id
WHERE sj.spec_status IN ('Flagged_Error', 'Flagged_Not_Found')
LIMIT 50""",
        
        "Jobs Needing Review": """SELECT sj.spec_job_id, v.model_name, v.variant_name, sj.spec_name, sj.spec_final_value
FROM specjob sj
JOIN variants v ON sj.variant_id = v.variant_id
WHERE sj.spec_status = 'Needs_Review'
LIMIT 50""",
        
        "Count Jobs by Status": """SELECT spec_status, COUNT(*) as count
FROM specjob
GROUP BY spec_status
ORDER BY count DESC""",
        
        "Search Specific Model": """SELECT v.variant_id, v.model_name, v.variant_name, 
       COUNT(sj.spec_job_id) as total_specs,
       SUM(CASE WHEN sj.spec_status = 'Verified' THEN 1 ELSE 0 END) as verified_count
FROM variants v
LEFT JOIN specjob sj ON v.variant_id = sj.variant_id
WHERE v.model_name LIKE '%Thar%'  -- Change 'Thar' to your model
GROUP BY v.variant_id, v.model_name, v.variant_name""",

        "Check Domain Cache": """SELECT domain_id, domain_name, requires_js
FROM domaincache
ORDER BY domain_name
LIMIT 50""",

        "Specs Missing Values": """SELECT v.model_name, v.variant_name, sj.spec_name, sj.spec_status
FROM specjob sj
JOIN variants v ON sj.variant_id = v.variant_id
WHERE sj.spec_final_value IS NULL OR sj.spec_final_value = ''
LIMIT 100""",

        "Evidence Count per Job": """SELECT sj.spec_job_id, v.model_name, v.variant_name, sj.spec_name,
       COUNT(e.evidence_id) as evidence_count,
       sj.spec_status
FROM specjob sj
JOIN variants v ON sj.variant_id = v.variant_id
LEFT JOIN evidence e ON sj.spec_job_id = e.spec_job_id
GROUP BY sj.spec_job_id, v.model_name, v.variant_name, sj.spec_name, sj.spec_status
HAVING evidence_count > 0
ORDER BY evidence_count DESC
LIMIT 50""",

        "Full Job Details with Evidence": """SELECT sj.spec_job_id, v.model_name, v.variant_name, 
       sj.spec_name, sj.spec_final_value, sj.spec_status,
       e.source_url, e.extracted_value_json
FROM specjob sj
JOIN variants v ON sj.variant_id = v.variant_id
LEFT JOIN evidence e ON sj.spec_job_id = e.spec_job_id
WHERE sj.spec_job_id = 1  -- Change to your target job ID
ORDER BY e.evidence_id""",

        "All URLs for Specific Model": """SELECT v.model_name, v.variant_name, sj.spec_name, 
       e.source_url, e.extracted_value_json
FROM variants v
JOIN specjob sj ON v.variant_id = sj.variant_id
JOIN evidence e ON sj.spec_job_id = e.spec_job_id
WHERE v.model_name LIKE '%Thar%'  -- Change 'Thar' to your model name
ORDER BY v.variant_name, sj.spec_name""",

        "Verified Specs with Sources": """SELECT v.model_name, v.variant_name, sj.spec_name, 
       sj.spec_final_value, e.source_url
FROM specjob sj
JOIN variants v ON sj.variant_id = v.variant_id
LEFT JOIN evidence e ON sj.spec_job_id = e.spec_job_id
WHERE sj.spec_status = 'Verified'
ORDER BY v.model_name, v.variant_name
LIMIT 100"""
    }
    
    return templates.get(template_name, "")

# --- UI LAYOUT ---

with gr.Blocks(title="SpecOps Pro", theme=gr.themes.Soft()) as demo:
    gr.Markdown("## 🏎️ SpecOps Pro: Verification Dashboard")
    
    # Use Tabs for Organization
    with gr.Tabs():
        
        # ========== TAB 1: MAIN DASHBOARD ==========
        with gr.Tab("📊 Main Dashboard"):
            
            # LIVE STATS ROW
            with gr.Row(variant="panel"):
                s_ver = gr.Number(label="✅ Verified", value=0)
                s_rev = gr.Number(label="⚠️ Needs Review", value=0)
                s_pen = gr.Number(label="⏳ Pending", value=0)
                s_err = gr.Number(label="❌ Issues", value=0)
                s_msg = gr.Label(label="System Status", value="Ready")
                btn_refresh = gr.Button("🔄 Refresh All Data", scale=0, variant="primary")

            # MASTER EXPLORER
            with gr.Row():
                with gr.Column(scale=2):
                    gr.Markdown("### 📂 Database Explorer")
                    with gr.Row():
                        filter_status = gr.Dropdown(
                            choices=["All", "Verified", "Needs_Review", "Pending", "Flagged_Error", "Flagged_Not_Found"],
                            value="All",
                            label="Filter by Status"
                        )
                        search_box = gr.Textbox(label="Search Variant Name", placeholder="e.g. Thar")
                        btn_search = gr.Button("🔍 Search", variant="secondary")
                    
                    data_table = gr.Dataframe(
                        headers=["ID", "Variant", "Spec", "Value", "Status", "Source URL"],
                        label="Results (Top 100)",
                        interactive=False
                    )
                
                # EDIT PANEL
                with gr.Column(scale=1):
                    gr.Markdown("### ✏️ Editor Panel")
                    edit_info = gr.Markdown("Click on any row in the table to view evidence and edit.")
                    edit_evidence = gr.Dataframe(headers=["Value", "URL"], wrap=True, label="Evidence Sources")
                    
                    edit_id = gr.Textbox(label="Job ID", visible=False)
                    edit_val = gr.Textbox(label="Final Value", interactive=True)
                    edit_stat = gr.Dropdown(
                        choices=["Verified", "Needs_Review", "Pending", "Flagged_Error", "Flagged_Not_Found"],
                        label="Set Status",
                        value="Verified"
                    )
                    btn_save = gr.Button("💾 Save Changes", variant="primary")
                    save_msg = gr.Label(show_label=False)
        
        # ========== TAB 2: SQL QUERY EXPLORER ==========
        with gr.Tab("🔍 SQL Query Explorer"):
            gr.Markdown("""
            ### 🛠️ Custom SQL Query Interface
            Run any SELECT query to explore your database. Perfect for debugging and ad-hoc analysis!
            
            **Safety Note:** Only `SELECT` queries are allowed. No data modifications permitted.
            """)
            
            with gr.Row():
                with gr.Column(scale=1):
                    gr.Markdown("#### 📋 Quick Templates")
                    template_dropdown = gr.Dropdown(
                        choices=[
                            "Show All Variants",
                            "Ground Clearance for All Models",
                            "Evidence for Specific Job",
                            "All Flagged Jobs",
                            "Jobs Needing Review",
                            "Count Jobs by Status",
                            "Search Specific Model",
                            "Check Domain Cache",
                            "Specs Missing Values",
                            "Evidence Count per Job",
                            "Full Job Details with Evidence",
                            "All URLs for Specific Model",
                            "Verified Specs with Sources"
                        ],
                        label="Load Template Query",
                        value=None
                    )
                    btn_load_template = gr.Button("📥 Load Template", variant="secondary")
                
                with gr.Column(scale=2):
                    query_input = gr.Code(
                        label="SQL Query",
                        language="sql",
                        value="SELECT * FROM variants LIMIT 10",
                        lines=10
                    )
                    
                    with gr.Row():
                        btn_execute = gr.Button("▶️ Execute Query", variant="primary", scale=2)
                        btn_clear = gr.Button("🗑️ Clear", scale=1)
            
            query_status = gr.Markdown("Enter a query and click Execute")
            query_results = gr.Dataframe(
                label="Query Results",
                wrap=True,
                interactive=False
            )

    # --- WIRING EVENTS ---

    # TAB 1: Main Dashboard Events
    btn_refresh.click(
        get_live_stats, 
        outputs=[s_ver, s_rev, s_pen, s_err, s_msg]
    ).then(
        master_query, 
        inputs=[filter_status, search_box], 
        outputs=data_table
    )

    btn_search.click(master_query, inputs=[filter_status, search_box], outputs=data_table)
    filter_status.change(master_query, inputs=[filter_status, search_box], outputs=data_table)
    
    demo.load(get_live_stats, outputs=[s_ver, s_rev, s_pen, s_err, s_msg])
    demo.load(master_query, inputs=[filter_status, search_box], outputs=data_table)

    def on_select(evt: gr.SelectData, df):
        if df.empty: return
        row_index = evt.index[0]
        job_id = df.iloc[row_index][0]
        return str(job_id), *get_job_details(job_id)

    data_table.select(on_select, inputs=[data_table], outputs=[edit_id, edit_info, edit_val, edit_evidence])
    
    btn_save.click(
        save_changes, 
        inputs=[edit_id, edit_val, edit_stat], 
        outputs=[save_msg]
    ).then(
        get_live_stats, outputs=[s_ver, s_rev, s_pen, s_err, s_msg]
    ).then(
        master_query, inputs=[filter_status, search_box], outputs=data_table
    )

    # TAB 2: SQL Query Events
    btn_execute.click(
        execute_custom_query,
        inputs=[query_input],
        outputs=[query_results, query_status]
    )
    
    btn_load_template.click(
        load_template_query,
        inputs=[template_dropdown],
        outputs=[query_input]
    )
    
    btn_clear.click(
        lambda: "",
        outputs=[query_input]
    )

if __name__ == "__main__":
    demo.launch(server_name="0.0.0.0", server_port=7860)