# SMART ASYNC VERSION
# 1. Picks top 4 URLs -> Runs them in parallel.
# 2. Checks if we have enough evidence.
# 3. Only runs the next batch if necessary.


import time
import sys
import asyncio
import random
from sqlmodel import select
from sqlalchemy.orm import joinedload
from database import get_session
from models import SpecJob, Evidence, SpecStatus

from search_engine import get_search_results 
from scraper_engine import scrape_website
from extractor_engine import extract_spec_from_text, extract_batch_specs

# --- CONFIGURATION ---
MAX_EVIDENCE_PER_JOB = 3
MAX_URLS_TO_CHECK = 10
BATCH_SIZE = 5            
EXCLUDED_DOMAINS = ["cardekho.com"]
CONCURRENT_LLM_LIMIT = 1 

# GEMINI LIMITS (Free Tier: 15 RPM, 1500 RPD)
GEMINI_RPM_LIMIT = 10       # Safe buffer below 15
GEMINI_RPD_LIMIT = 1400     # Safe buffer below 1500
REQUEST_INTERVAL = 60.0 / GEMINI_RPM_LIMIT  # Seconds between requests

# Global Counter
TOTAL_REQUESTS_MADE = 0

def get_next_job_data():
    with get_session() as session:
        statement = (
            select(SpecJob)
            .where(SpecJob.spec_status == SpecStatus.PENDING)
            .where(~SpecJob.evidence.any()) 
            .options(joinedload(SpecJob.variant)) 
            .limit(1)
        )
        job = session.exec(statement).first()
        if job:
            return {
                "id": job.spec_job_id,
                "spec_name": job.spec_name,
                "model_name": job.variant.model_name,
                "variant_name": job.variant.variant_name
            }
    return None

def save_evidence(job_id, url, json_val):
    with get_session() as session:
        # Ensure json_val is a string
        context = None
        if isinstance(json_val, dict):
            context = json_val.get("context")
            json_val = json.dumps(json_val) # Convert back to string for storage

        session.add(Evidence(spec_job_id=job_id, source_url=url, extracted_value_json=json_val, context_text=context))
        session.commit()

def update_job_status(job_id, new_status):
    with get_session() as session:
        job = session.get(SpecJob, job_id)
        if job:
            job.spec_status = new_status
            session.add(job)
            session.commit()

# --- ASYNC WORKER ---

async def scrape_single_url(url):
    """Only scrapes the website, does NOT call LLM."""
    print(f"   -> [Scrape Start] {url}")
    try:
        # 1. SCRAPE (Playwright/BS4) - Runs in thread
        scraped_text = await asyncio.to_thread(scrape_website, url)
        
        if not scraped_text:
            print(f"   -> [Scrape Fail] Empty/Blocked: {url}")
            return url, None

        print(f"   -> [Scrape Done] {url}")
        return url, scraped_text

    except Exception as e:
        print(f"   -> [Scrape Error] {url}: {e}")
        return url, None

async def process_job_async(job_data, semaphore):
    job_id = job_data["id"]
    variant = job_data["variant_name"]
    spec = job_data["spec_name"]
    model_name = job_data["model_name"] # Needed for prompt
    
    query = f"{variant} {spec}"
    print(f"\n[Worker] Job #{job_id}: Searching '{query}'...")
    
    results = await asyncio.to_thread(get_search_results, query, MAX_URLS_TO_CHECK)
    
    if not results:
        print("[Worker] No search results.")
        update_job_status(job_id, SpecStatus.FLAGGED_ERROR)
        return

    valid_urls = [r['url'] for r in results if not any(d in r['url'].lower() for d in EXCLUDED_DOMAINS)]
    
    print(f"[Worker] Processing {len(valid_urls)} URLs in batches of {BATCH_SIZE}...")
    total_evidence = 0

    for i in range(0, len(valid_urls), BATCH_SIZE):
        if total_evidence >= MAX_EVIDENCE_PER_JOB: break

        batch_urls = valid_urls[i : i + BATCH_SIZE]
        print(f"\n--- Processing Batch {i//BATCH_SIZE + 1} ({len(batch_urls)} URLs) ---")
        
        # 1. PARALLEL SCRAPING
        scrape_tasks = [scrape_single_url(u) for u in batch_urls]
        scrape_results = await asyncio.gather(*scrape_tasks)
        
        # Filter successful scrapes
        scraped_data = {url: text for url, text in scrape_results if text}
        
        if not scraped_data:
            print("   -> [Batch Skip] No valid text scraped in this batch.")
            continue

        # 2. BATCH EXTRACTION (Gemini) - Rate Limited
        async with semaphore:
            global TOTAL_REQUESTS_MADE
            if TOTAL_REQUESTS_MADE >= GEMINI_RPD_LIMIT:
                print(f"\n[Worker] 🛑 DAILY QUOTA REACHED ({TOTAL_REQUESTS_MADE} requests). Stopping.")
                sys.exit(0)

            print(f"   -> [LLM] Sending batch of {len(scraped_data)} pages to Gemini...")
            
            # Enforce RPM Limit
            start_time = time.time()
            
            # Call the NEW batch function
            batch_response = await asyncio.to_thread(
                extract_batch_specs, 
                scraped_data, 
                model_name, 
                spec
            )
            
            TOTAL_REQUESTS_MADE += 1
            
            # Calculate remaining sleep time to satisfy RPM
            elapsed = time.time() - start_time
            sleep_needed = max(0, REQUEST_INTERVAL - elapsed)
            if sleep_needed > 0:
                print(f"   -> [Rate Limit] Sleeping {sleep_needed:.2f}s...")
                await asyncio.sleep(sleep_needed)
        
        # CRITICAL: Check for Quota Hit
        if batch_response == "QUOTA_HIT":
            print("\n🔴 QUOTA EXCEEDED! STOPPING WORKER 🔴")
            sys.exit(0) 

        # 3. SAVE RESULTS
        for url, result in batch_response.items():
            # Result is a dict or error string
            json_str = json.dumps(result)
            print(f"   -> [Result] {url}: {json_str[:50]}...")
            
            save_evidence(job_id, url, json_str)
            
            # Check if valid value found
            if isinstance(result, dict) and "value" in result and "Not Found" not in result["value"]:
                 total_evidence += 1

    print(f"[Worker] Job #{job_id} Finished. Evidence: {total_evidence}")

async def main():
    print("--- Playwright Async Worker (BATCHED) Started ---")
    api_semaphore = asyncio.Semaphore(CONCURRENT_LLM_LIMIT)
    while True:
        job_data = get_next_job_data()
        if job_data:
            await process_job_async(job_data, api_semaphore)
            await asyncio.sleep(2)
        else:
            print("[Worker] No pending jobs. Sleeping 10s...")
            await asyncio.sleep(10)

if __name__ == "__main__":
    asyncio.run(main())