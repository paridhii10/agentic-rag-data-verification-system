from duckduckgo_search import DDGS
import time
import random
import warnings

# Suppress the annoying rename warning
warnings.filterwarnings("ignore", category=RuntimeWarning)

def get_search_results(query: str, num_results: int = 10):
    print(f"[Search] Searching DDG for: '{query}'")
    results = []
    
    try:
        # Add a small delay to be polite
        time.sleep(random.uniform(1, 2)) 
        
        # Add a timeout (20 seconds) to prevent infinite hanging
        with DDGS(timeout=20) as ddgs:
            ddg_gen = ddgs.text(query, max_results=num_results + 5)
            
            for r in ddg_gen:
                url = r.get('href')
                title = r.get('title')
                
                if not url:
                    continue
                    
                if "youtube.com" in url or ".pdf" in url:
                    continue
                    
                results.append({"url": url, "title": title})
                
                if len(results) >= num_results:
                    break
                    
    except Exception as e:
        # If it times out, we just return what we have or empty list
        print(f"[Search] Warning: Search failed or timed out. Error: {e}")
        return []

    print(f"[Search] Found {len(results)} URLs.")
    return results

if __name__ == "__main__":
    # Test it
    res = get_search_results("Mahindra Thar ROXX ground clearance")
    for item in res:
        print(item['url'])