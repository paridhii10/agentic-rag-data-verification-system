
# 2-stage Firecrawl scrape ans bs4 scrape with caching logic.
# 1. Tries with only_main_content=True
# 2. If that fails, it retries with only_main_content=False to get all text.

# import os
# import requests
# from bs4 import BeautifulSoup
# from firecrawl import FirecrawlApp
# from dotenv import load_dotenv
# from urllib.parse import urlparse
# from sqlmodel import select
# from database import get_session
# from models import DomainCache

# # Load environment variables
# load_dotenv()
# FIRECRAWL_API_KEY = os.getenv("FIRECRAWL_API_KEY")

# # Initialize Firecrawl client
# if not FIRECRAWL_API_KEY:
#     print(
#         "WARNING: FIRECRAWL_API_KEY not found. "
#         "Firecrawl fallback will not work. "
#     )
#     firecrawl_client = None
# else:
#     firecrawl_client = FirecrawlApp(api_key=FIRECRAWL_API_KEY)

# # Standard headers
# REQUEST_HEADERS = {
#     'User-Agent': (
#         'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) '
#         'AppleWebKit/537.36 (KHTML, like Gecko) '
#         'Chrome/124.0.0.0 Safari/537.36'
#     ),
#     'Accept': (
#         'text/html,application/xhtml+xml,application/xml;q=0.9,'
#         'image/avif,image/webp,image/apng,*/*;q=0.8,'
#         'application/signed-exchange;v=b3;q=0.7'
#     ),
#     'Accept-Language': 'en-US,en;q=0.9',
#     'Referer': 'https://www.google.com/',
#     'Connection': 'keep-alive',
#     'Upgrade-Insecure-Requests': '1',
#     'DNT': '1',
# }

# def clean_html(html_content: str) -> str:
#     """
#     Strips script, style, and other non-text tags from HTML.
#     """
#     soup = BeautifulSoup(html_content, 'html.parser')
#     for tag in soup(['script', 'style', 'nav', 'footer', 'header', 'aside']):
#         tag.decompose()
#     text = soup.get_text(separator=' ', strip=True)
#     cleaned_text = ' '.join(text.split())
#     return cleaned_text

# def scrape_url_bs4(url: str) -> str | None:
#     """
#     Attempts to scrape the URL using requests and BeautifulSoup.
#     """
#     print(f"[Scraper-bs4] Trying fast scrape for: {url}")
#     try:
#         response = requests.get(
#             url, headers=REQUEST_HEADERS, timeout=10, allow_redirects=True
#         )
#         response.raise_for_status()
        
#         if not response.text or len(response.text) < 500:
#             print(f"[Scraper-bs4] Failed: Content is empty or too small.")
#             return None
            
#         if "cloudflare" in response.text.lower() or "captcha" in response.text.lower():
#             print(f"[Scraper-bs4] Failed: Cloudflare or CAPTCHA detected.")
#             return None
            
#         print("[Scraper-bs4] Success. Cleaning HTML...")
#         return clean_html(response.text)

#     except requests.exceptions.RequestException as e:
#         print(f"[Scraper-bs4] Failed: Request error: {e}")
#         return None

# def scrape_url_firecrawl(url: str) -> str | None:
#     """
#     Scrapes the URL using Firecrawl with a 2-stage fallback.
#     """
#     if not firecrawl_client:
#         print("[Scraper-FC] Failed: Firecrawl client not initialized.")
#         return None
        
#     print(f"[Scraper-FC] Trying Firecrawl (Stage 1: main_content) for: {url}")
#     try:
#         # --- STAGE 1: Try to get main content only ---
#         scraped_data = firecrawl_client.scrape(
#             url,
#             only_main_content=True
#         )
        
#         if scraped_data and hasattr(scraped_data, 'content') and scraped_data.content:
#             print(f"[Scraper-FC] Success (Stage 1). Content scraped.")
#             return scraped_data.content
            
#         # --- STAGE 2: Stage 1 failed (no content), try again with all content ---
#         print(f"[Scraper-FC] Stage 1 failed. Trying Stage 2 (all content) for: {url}")
#         scraped_data_full = firecrawl_client.scrape(
#             url,
#             only_main_content=False  # Get everything
#         )
        
#         if scraped_data_full and hasattr(scraped_data_full, 'content') and scraped_data_full.content:
#             print(f"[Scraper-FC] Success (Stage 2). Full content scraped.")
#             return scraped_data_full.content
            
#         # Both stages failed
#         print(f"[Scraper-FC] Failed: No content returned from Stage 1 or 2.")
#         return None

#     except Exception as e:
#         print(f"[Scraper-FC] Failed: Firecrawl error: {e}")
#         return None

# # --- Main Caching Logic Function (No changes below this line) ---

# def scrape_website(url: str) -> str | None:
#     """
#     Main scraping function with DATABASE-BACKED caching logic.
#     """
#     domain = get_domain_from_url(url)
#     if not domain:
#         print(f"[Scraper] Could not parse domain from URL: {url}")
#         return _scrape_without_cache(url)

#     cached_js_requirement = check_domain_cache(domain)

#     if cached_js_requirement is True:
#         print(f"[Scraper] Cache hit: '{domain}' requires JS. Skipping bs4.")
#         return scrape_url_firecrawl(url)

#     if cached_js_requirement is False:
#         print(f"[Scraper] Cache hit: '{domain}' is simple HTML. Trying bs4 only.")
#         return scrape_url_bs4(url)

#     print(f"[Scraper] No cache entry for '{domain}'. Trying bs4 first.")
#     content = scrape_url_bs4(url)
    
#     if content:
#         print(f"[Scraper] bs4 success. Caching '{domain}' as simple HTML.")
#         update_domain_cache(domain, requires_js=False)
#         return content
        
#     print(f"[Scraper] bs4 failed. Falling back to Firecrawl for {url}")
#     content = scrape_url_firecrawl(url)
    
#     if content:
#         print(f"[Scraper] Firecrawl success. Caching '{domain}' as requires_js=True.")
#         update_domain_cache(domain, requires_js=True)
#         return content
        
#     print(f"[Scraper] All scrape attempts failed for {url}.")
#     return None

# def _scrape_without_cache(url: str) -> str | None:
#     """
#     The original fallback logic, used if domain parsing fails.
#     """
#     content = scrape_url_bs4(url)
#     if content:
#         return content
#     return scrape_url_firecrawl(url)

# def get_domain_from_url(url: str) -> str | None:
#     """
#     Extracts the 'netloc' (e.g., 'www.example.com') from a URL.
#     """
#     try:
#         parsed_url = urlparse(url)
#         return parsed_url.netloc
#     except Exception as e:
#         print(f"[CacheHelper] Error parsing URL {url}: {e}")
#         return None

# def check_domain_cache(domain: str) -> bool | None:
#     """
#     Checks the database to see if this domain's JS requirement is known.
#     Returns True (requires JS), False (simple HTML), or None (unknown).
#     """
#     with get_session() as session:
#         statement = select(DomainCache).where(DomainCache.domain_name == domain)
#         domain_entry = session.exec(statement).first()
        
#         if domain_entry:
#             return domain_entry.requires_js
#         else:
#             return None

# def update_domain_cache(domain: str, requires_js: bool):
#     """
#     Adds or updates a domain's JS requirement in the cache.
#     """
#     with get_session() as session:
#         statement = select(DomainCache).where(DomainCache.domain_name == domain)
#         domain_entry = session.exec(statement).first()
        
#         if domain_entry:
#             domain_entry.requires_js = requires_js
#             session.add(domain_entry)
#         else:
#             new_entry = DomainCache(
#                 domain_name=domain,
#                 requires_js=requires_js
#             )
#             session.add(new_entry)
        
#         print(f"[CacheHelper] Domain '{domain}' cached as requires_js={requires_js}")


# if __name__ == "__main__":
#     # Test this file directly: `uv run scraper_engine.py`
#     print("Testing scraper engine with caching logic...")
    
#     test_url_simple = "http://books.toscrape.com/"
#     print(f"\n--- Testing simple site (1st run): {test_url_simple} ---")
#     scrape_website(test_url_simple)
    
#     print(f"\n--- Testing simple site (2nd run): {test_url_simple} ---")
#     scrape_website(test_url_simple)

#     if firecrawl_client:
#         test_url_js = "https://www.autocarindia.com/"
#         print(f"\n--- Testing JS site (1st run): {test_url_js} ---")
#         scrape_website(test_url_js)
        
#         print(f"\n--- Testing JS site (2nd run): {test_url_js} ---")
#         scrape_website(test_url_js)
#     else:
#         print("\nSkipping JS-heavy site test (no Firecrawl key).")




# scraper_engine.py
# 2-stage Scraper: BS4 (Fast) -> Playwright (Powerful/JS)
# Now fully self-hosted. No Firecrawl API key needed.

import requests
from bs4 import BeautifulSoup
from urllib.parse import urlparse
from sqlmodel import select
from database import get_session
# We import the tables to check the cache
from models import DomainCache 

# Import Playwright
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout

# Standard headers for BS4 to look like a browser
REQUEST_HEADERS = {
    'User-Agent': (
        'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) '
        'AppleWebKit/537.36 (KHTML, like Gecko) '
        'Chrome/124.0.0.0 Safari/537.36'
    ),
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    'Accept-Language': 'en-US,en;q=0.9',
}

def clean_html(html_content: str) -> str:
    """
    Strips script, style, and other non-text tags from HTML.
    """
    soup = BeautifulSoup(html_content, 'html.parser')
    for tag in soup(['script', 'style', 'nav', 'footer', 'header', 'aside']):
        tag.decompose()
    text = soup.get_text(separator=' ', strip=True)
    cleaned_text = ' '.join(text.split())
    return cleaned_text

def scrape_url_bs4(url: str) -> str | None:
    """
    Fast scrape using requests/BeautifulSoup.
    Returns text content if successful, None if blocked/empty.
    """
    print(f"[Scraper-bs4] Trying fast scrape for: {url}")
    try:
        response = requests.get(
            url, headers=REQUEST_HEADERS, timeout=10, allow_redirects=True
        )
        # We don't raise error immediately, we inspect the content
        if response.status_code in [403, 401, 503]:
            print(f"[Scraper-bs4] Blocked (Status {response.status_code}).")
            return None
            
        if not response.text or len(response.text) < 500:
            print(f"[Scraper-bs4] Failed: Content is empty or too small.")
            return None
            
        # Check for Cloudflare/Captcha keywords
        lower_text = response.text.lower()
        if "cloudflare" in lower_text and "verify" in lower_text:
            print(f"[Scraper-bs4] Failed: Cloudflare challenge detected.")
            return None
            
        print("[Scraper-bs4] Success. Cleaning HTML...")
        return clean_html(response.text)

    except requests.exceptions.RequestException as e:
        print(f"[Scraper-bs4] Failed: Request error: {e}")
        return None

def scrape_url_playwright(url: str) -> str | None:
    """
    Robust scrape using Playwright (Headless Chromium).
    Handles JavaScript rendering and simple anti-bot checks.
    """
    print(f"[Scraper-PW] Launching Headless Browser for: {url}")
    
    try:
        with sync_playwright() as p:
            # Launch browser (headless=True for production)
            browser = p.chromium.launch(headless=True)
            
            # Create context with a real User-Agent to look human
            context = browser.new_context(
                user_agent=REQUEST_HEADERS['User-Agent'],
                viewport={'width': 1920, 'height': 1080}
            )
            page = context.new_page()
            
            # Set a timeout (e.g., 30 seconds)
            page.set_default_timeout(30000)
            
            try:
                # Go to URL
                page.goto(url, wait_until="domcontentloaded")
                
                # Wait a bit for JS to hydrate the page
                # 'networkidle' is great but can hang on some sites, so we use a short sleep backup
                try:
                    page.wait_for_load_state("networkidle", timeout=5000)
                except:
                    pass # It's okay if network never idles (streaming sites)
                
                # Extract the full HTML content
                full_html = page.content()
                
                # Clean it using our standard cleaner
                cleaned_text = clean_html(full_html)
                
                print(f"[Scraper-PW] Success. Retrieved {len(cleaned_text)} chars.")
                browser.close()
                return cleaned_text

            except PlaywrightTimeout:
                print(f"[Scraper-PW] Timeout loading page: {url}")
                browser.close()
                return None
            except Exception as e:
                print(f"[Scraper-PW] Page Error: {e}")
                browser.close()
                return None

    except Exception as e:
        print(f"[Scraper-PW] System Error: {e}")
        return None

# --- Main Logic with Caching ---

def scrape_website(url: str) -> str | None:
    """
    Main scraping function:
    1. Checks Cache.
    2. Tries BS4 (Fast).
    3. Falls back to Playwright (Slow/Robust).
    """
    domain = get_domain_from_url(url)
    if not domain:
        return _scrape_fallback(url)

    cached_js_requirement = check_domain_cache(domain)

    # 1. CACHE HIT: Known JS Site -> Go straight to Playwright
    if cached_js_requirement is True:
        print(f"[Scraper] Cache hit: '{domain}' requires JS. Skipping bs4.")
        return scrape_url_playwright(url)

    # 2. CACHE HIT: Known Simple Site -> Try BS4
    if cached_js_requirement is False:
        print(f"[Scraper] Cache hit: '{domain}' is simple HTML. Trying bs4 only.")
        content = scrape_url_bs4(url)
        if content: 
            return content
        # If bs4 failed (maybe they added protection), retry with Playwright
        print(f"[Scraper] Warning: Cache said simple, but BS4 failed. Retrying Playwright...")
        return scrape_url_playwright(url)

    # 3. NO CACHE -> Try BS4 first (Discovery Mode)
    print(f"[Scraper] No cache entry for '{domain}'. Trying bs4 first.")
    content = scrape_url_bs4(url)
    
    if content:
        print(f"[Scraper] bs4 success. Caching '{domain}' as simple HTML.")
        update_domain_cache(domain, requires_js=False)
        return content
        
    # 4. Fallback to Playwright
    print(f"[Scraper] bs4 failed. Falling back to Playwright for {url}")
    content = scrape_url_playwright(url)
    
    if content:
        print(f"[Scraper] Playwright success. Caching '{domain}' as requires_js=True.")
        update_domain_cache(domain, requires_js=True)
        return content
        
    print(f"[Scraper] All scrape attempts failed for {url}.")
    return None

def _scrape_fallback(url: str) -> str | None:
    content = scrape_url_bs4(url)
    if content:
        return content
    return scrape_url_playwright(url)

def get_domain_from_url(url: str) -> str | None:
    try:
        parsed_url = urlparse(url)
        return parsed_url.netloc
    except Exception as e:
        print(f"[CacheHelper] Error parsing URL {url}: {e}")
        return None

def check_domain_cache(domain: str) -> bool | None:
    try:
        with get_session() as session:
            statement = select(DomainCache).where(DomainCache.domain_name == domain)
            domain_entry = session.exec(statement).first()
            if domain_entry:
                return domain_entry.requires_js
            return None
    except Exception:
        return None # DB might not be ready or other error, just proceed

def update_domain_cache(domain: str, requires_js: bool):
    try:
        with get_session() as session:
            statement = select(DomainCache).where(DomainCache.domain_name == domain)
            domain_entry = session.exec(statement).first()
            
            if domain_entry:
                domain_entry.requires_js = requires_js
                session.add(domain_entry)
            else:
                new_entry = DomainCache(
                    domain_name=domain,
                    requires_js=requires_js
                )
                session.add(new_entry)
            session.commit()
            print(f"[CacheHelper] Domain '{domain}' cached as requires_js={requires_js}")
    except Exception as e:
        print(f"[CacheHelper] Failed to update cache: {e}")

if __name__ == "__main__":
    # Test
    print("Testing Playwright Scraper...")
    # Test a site known to need JS (like a SPA or strict headers)
    test_url = "https://www.carwale.com" 
    print(scrape_website(test_url))