# run_verification.py
# The "Judge" script.
# Implements the specific consensus logic requested.

import json
from collections import Counter
from sqlmodel import select
from database import get_session
from models import SpecJob, Evidence, SpecStatus

def normalize(val: str):
    """Normalizes strings: '226 mm' -> '226mm'."""
    return val.lower().replace(" ", "").strip() if val else ""

from extractor_engine import get_llm_judge_verdict

def run_verification():
    print("--- Verification Started (SEMANTIC JUDGE) ---")
    with get_session() as session:
        # Get jobs that have evidence but are still pending or flagged error (retry)
        statement = select(SpecJob).where(SpecJob.spec_status == SpecStatus.PENDING)
        jobs = session.exec(statement).all()
        
        print(f"Found {len(jobs)} pending jobs. Running Judge AI...")
        
        for job in jobs:
            if not job.evidence:
                continue
            
            # Prepare evidence list for the LLM
            evidence_data = []
            for ev in job.evidence:
                try:
                    data = json.loads(ev.extracted_value_json)
                    val = data.get("value", "Unknown")
                    evidence_data.append({
                        "value": val,
                        "context": ev.context_text,
                        "source": ev.source_url
                    })
                except:
                    continue

            if not evidence_data:
                continue

            # CALL THE JUDGE AI
            print(f"   -> Job #{job.spec_job_id}: Judging {len(evidence_data)} items...")
            new_status, final_val = get_llm_judge_verdict(
                job.variant.model_name, 
                job.spec_name, 
                evidence_data
            )
            
            print(f"      Verify Result: {new_status} | {final_val}")
            
            job.spec_status = new_status
            job.spec_final_value = final_val
            session.add(job)
            
        session.commit()
    print("--- Verification Complete ---")

if __name__ == "__main__":
    run_verification()