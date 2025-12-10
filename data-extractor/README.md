# Agentic RAG Data Verification System

**Current Status:** V2.0 (GenAI Agentic Architecture)

An automated **AI Agent** that builds a "Ground Truth" database for vehicle specifications (e.g., "Ground Clearance") by autonomously searching the web, extracting context-aware evidence, and using an **LLM Judge** to resolve conflicts.

![Architecture Flow](architecture_diagram.png)
*(If diagram doesn't load, view source for Mermaid code)*

```mermaid
graph TD
    User((User/Admin)) -->|Upload CSV| DB[(SQLite Database)]
    
    subgraph "Agentic Worker Loop (AsyncIO)"
        Queue[Job Queue] -->|Poll| Orch{Orchestrator}
        Orch -->|1. Discovery| Search[Search Engine: DuckDuckGo]
        Orch -->|2. Acquisition| Scraper[Hybrid Scraper: Playwright/BS4]
        Search --> Scraper
        Scraper -->|Raw HTML| Context[Context Packing Engine]
        Context -->|Batched Prompt| LLM_Ext[Gemini Pro: Extractor Agent]
        LLM_Ext -->|JSON Evidence + Quotes| DB
    end
    
    subgraph "Verification Loop (Semantic Consensus)"
        DB -->|Fetch Conflicting Evidence| JudgeAgent[Verification Agent]
        JudgeAgent -->|Chain-of-Thought Prompt| LLM_Judge[Gemini Pro: Truth Judge]
        LLM_Judge -->|Final Decision| FinalDB[(Final Verified Spec)]
    end
    
    style LLM_Judge fill:#f96,stroke:#333,stroke-width:2px,color:black
    style LLM_Ext fill:#9cf,stroke:#333,stroke-width:2px,color:black
```

---

##  Key GenAI Implementation Details

### 1. Custom Agentic Orchestrator
Instead of using heavy frameworks (like LangChain), this project uses a custom high-performance **AsyncIO Orchestrator**. 
*   **Why?** To manually control **Context Packing**. We bundle 5-10 scraped pages into a single 20k-token LLM prompt.
*   **Impact:** Reduces API round-trips by 80% and allows the model to see cross-site context.

### 2. "LLM Judge" & Semantic Consensus
Traditional scrapers use "Majority Vote" (e.g., if 3 sites say '226mm', that's the answer).
*   **Our Approach:** We use a **Reasoning Agent (Gemini Pro)**.
*   **Logic:** The Judge reads the *context* of the claim.
    *   *Source A (Forum):* "I think clearance is 200mm."
    *   *Source B (Official Brochure):* "The Thar ROXX features an unladen ground clearance of 226mm."
    *   **Verdict:** The Judge selects **Source B** despite it being a single source, simulating human reasoning.

### 3. Hallucination Mitigation (Context Injection)
The Extractor Agent is strictly prompted to return a `context` field containing the **verbatim extracted sentence**.
*   If the model cannot cite the text, it is not allowed to generate a value.
*   This ensures **100% Data Traceability**.

---

## Tech Stack

*   **Core:** Python 3.10+ (AsyncIO)
*   **LLM Backend:** Google Gemini 2.5 Flash / Pro (via `google-generativeai`)
*   **Browser/Scraping:** Microsoft Playwright (Headless Chromium), BeautifulSoup4, DuckDuckGo Search.
*   **Database:** Structured SQLite (Relational State Management).
*   **Frontend:** Gradio (for simple visualization).

---

## Setup & Installation

### 1. Prerequisites
*   Python 3.10+ installed.
*   Google Gemini API Key.

### 2. Install Dependencies
```bash
pip install -r requirements.txt
playwright install chromium
```

### 3. Environment Config
Create a `.env` file in the root directory:
```bash
GOOGLE_API_KEY="your_api_key_here"
```

### 4. Running the Pipeline

**Step 1: The Worker (Gather Evidence)**
Runs the AsyncIO loop to search, scrape, and extract raw evidence.
```bash
python run_worker.py
```

**Step 2: The Judge (Verify Data)**
Runs the Semantic Consensus engine to verify claims.
```bash
python run_verification.py
```

---

##  Project Structure

*   `run_worker.py`: Main entry point for the Search & Acquisition Agent.
*   `run_verification.py`: Entry point for the LLM Judge Agent.
*   `extractor_engine.py`: Contains prompts and logic for Gemini interaction (Extraction & Judging).
*   `scraper_engine.py`: Hybrid scraper (BS4 + Playwright fallback).
*   `search_engine.py`: Wrapper for DuckDuckGo.
*   `database.py` & `models.py`: Database schema and session management.

---

**Author:** Paridhi Goyal
