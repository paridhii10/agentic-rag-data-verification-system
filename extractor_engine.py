# extractor_engine.py
# UPDATED:Added Quota Detection.

import os
import json
import google.generativeai as genai
from google.api_core.exceptions import ResourceExhausted, InternalServerError
from dotenv import load_dotenv

# Load environment variables
load_dotenv()
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")

if not GOOGLE_API_KEY:
    print("[Extractor] WARNING: GOOGLE_API_KEY not found.")
    gemini_model = None
else:
    genai.configure(api_key=GOOGLE_API_KEY)
   
    gemini_model = genai.GenerativeModel('gemini-2.5-flash')

def extract_spec_from_text(text, model_name, spec_name):
    """
    Extracts spec value. 
    Returns 'QUOTA_HIT' string if API limit is reached.
    """
    if not gemini_model: 
        return '{"error": "No LLM Configured"}'
    
    # Truncate text to save tokens (Playwright can return huge HTML)
    text = text[:20000]
    
    prompt = f"""
    You are an expert Automotive Data Analyst.
    Your goal is to extract precise technical specifications for a vehicle database.

    Target Product: "{model_name}"
    Target Specification: "{spec_name}"

    **Instructions:**
    1. Analyze the provided text segments.
    2. Extract the specific value for the Target Specification ONLY for the Target Product.
    3. Ignore values belonging to competitor models or different variants.
    4. If the value is a number, include the unit (e.g., "200mm", "150 bhp").
    5. If the information is not found, return {{"value": "Not Found"}}.
    6. **CRITICAL:** Include the exact sentence/snippet where you found the value as "context".
    7. Return ONLY a valid JSON object.

    **Output Format:**
    {{
      "value": "226mm",
      "context": "The ground clearance of the Thar ROXX is an impressive 226mm..."
    }}

    **Source Text:**
    {text}
    """
    
    try:
        resp = gemini_model.generate_content(
            prompt, 
            generation_config={"response_mime_type": "application/json"}
        )
        return resp.text

    # --- FIX 2: Catch Quota Errors and signal the Worker to STOP ---
    except ResourceExhausted:
        print("\n[Extractor] CRITICAL: GEMINI QUOTA EXCEEDED (429).")
        return "QUOTA_HIT"  # Special signal for the worker
        
    except InternalServerError:
        print("[Extractor] Gemini Internal Server Error (500). Retrying might work.")
        return '{"error": "LLM Internal Error"}'
        
    except Exception as e:
        print(f"[Extractor] Error: {e}")
        return '{"error": "LLM Failed"}'

def extract_batch_specs(texts_map, model_name, spec_name):
    """
    Extracts spec values for multiple texts in ONE API call.
    texts_map: { "url1": "text1", "url2": "text2" }
    Returns: { "url1": {...}, "url2": {...} } or "QUOTA_HIT"
    """
    if not gemini_model:
        return {url: '{"error": "No LLM Configured"}' for url in texts_map}

    # Construct a combined prompt
    combined_text = ""
    for url, text in texts_map.items():
        # Truncate each text to avoid hitting context limits too fast
        # 10k chars per URL * 5 URLs = 50k chars (well within Gemini 2.5 Flash limit)
        safe_text = text[:10000].replace("\n", " ")
        combined_text += f"\n--- START SOURCE {url} ---\n{safe_text}\n--- END SOURCE {url} ---\n"

    prompt = f"""
    You are an expert Automotive Data Analyst.
    Your goal is to extract precise technical specifications for a vehicle database.

    Target Product: "{model_name}"
    Target Specification: "{spec_name}"

    **Instructions:**
    1. Analyze the provided text segments from different sources.
    2. Extract the specific value for the Target Specification ONLY for the Target Product.
    3. Ignore values belonging to competitor models or different variants.
    4. If the value is a number, include the unit (e.g., "200mm", "150 bhp").
    5. If the information is not found in a source, return "Not Found" for that source.
    6. Return ONLY a valid JSON object mapping Source IDs to the result.

    **Output Format:**
    {{
      "SOURCE_ID_1": {{
          "value": "extracted value",
          "context": "exact text snippet found"
      }},
      "SOURCE_ID_2": {{"value": "Not Found"}}
    }}

    **Sources:**
    {combined_text}
    """

    try:
        resp = gemini_model.generate_content(
            prompt,
            generation_config={"response_mime_type": "application/json"}
        )
        return json.loads(resp.text)

    except ResourceExhausted:
        print("\n[Extractor] CRITICAL: GEMINI QUOTA EXCEEDED (429).")
        return "QUOTA_HIT"

    except InternalServerError:
        print("[Extractor] Gemini Internal Server Error (500).")
        return {url: '{"error": "LLM Internal Error"}' for url in texts_map}

    except Exception as e:
        print(f"[Extractor] Batch Error: {e}")
        # Return error for all
        return {url: '{"error": "LLM Failed"}' for url in texts_map}

def get_llm_judge_verdict(model_name, spec_name, evidence_list):
    """
    Uses Gemini to act as a Judge for multiple evidence points.
    evidence_list: List of dicts [{"value": "226mm", "context": "...", "source": "url"}]
    """
    if not gemini_model:
        return SpecStatus.FLAGGED_ERROR, "No LLM"

    evidence_text = ""
    for idx, ev in enumerate(evidence_list):
        evidence_text += f"""
        Evidence #{idx+1}:
        Source: {ev['source']}
        Claimed Value: {ev['value']}
        Context: "{ev.get('context', 'No context provided')}"
        --------------------------------
        """

    prompt = f"""
    You are the "Truth Judge" for an automotive database.
    Your job is to determine the single most accurate value for a specification.

    Target Vehicle: {model_name}
    Target Spec: {spec_name}

    **Evidence Provided:**
    {evidence_text}

    **Instructions:**
    1. Analyze the evidence. Prioritize "Official Brochures" or "Manufacturer Websites" over "Forums" or "News Articles".
    2. Look for consensus (multiple sources saying the same thing).
    3. Watch out for different units (mm vs inches) or variants.
    4. Return the FINAL CORRECT VALUE.
    5. If the evidence is conflicting or insufficient, mark as "NEEDS_REVIEW".

    **Output Format (JSON):**
    {{
      "final_value": "226mm",
      "status": "VERIFIED" (or "NEEDS_REVIEW", "FLAGGED_NOT_FOUND"),
      "reasoning": "2 sources including the official brochure confirm this value."
    }}
    """

    try:
        resp = gemini_model.generate_content(
            prompt,
            generation_config={"response_mime_type": "application/json"}
        )
        result = json.loads(resp.text)
        
        # Map string status to Enum
        status_str = result.get("status", "NEEDS_REVIEW").upper()
        final_val = result.get("final_value", "Not Found")
        
        # Simple mapping
        if "VERIFIED" in status_str:
            return SpecStatus.VERIFIED, final_val
        elif "NOT_FOUND" in status_str:
            return SpecStatus.FLAGGED_NOT_FOUND, final_val
        else:
            return SpecStatus.NEEDS_REVIEW, final_val

    except Exception as e:
        print(f"[Judge] Error: {e}")
        return SpecStatus.FLAGGED_ERROR, "Judge Failed"

if __name__ == "__main__":
    print("Testing extractor engine...")
    # Test logic (same as before)
    test_text = "The ground clearance of the Thar ROXX is 226mm."
    print(extract_spec_from_text(test_text, "Thar ROXX", "ground_clearance"))