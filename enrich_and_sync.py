import os
import json
import time
import logging
import requests
import pandas as pd
from urllib.parse import urlparse
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from anthropic import Anthropic

# 1. Setup Logging & Environment Variables
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
load_dotenv()

anthropic_client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
HUBSPOT_TOKEN = os.getenv("HUBSPOT_ACCESS_TOKEN")
HUBSPOT_HEADERS = {
    "Authorization": f"Bearer {HUBSPOT_TOKEN}",
    "Content-Type": "application/json"
}

# 2. Data Cleaning & Normalization
def normalize_domain(url: str) -> str:
    """Strips http/https and www. to create a clean domain key for deduplication."""
    if not isinstance(url, str) or not url.strip():
        return ""
    url = url.strip().lower()
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    domain = urlparse(url).netloc
    return domain.replace("www.", "")

# 3. Live Website Text Scraping (NEW UPGRADE)
def fetch_website_text(domain: str, max_chars: int = 2500) -> str:
    """Fetches the live homepage and extracts clean text for Claude to analyze."""
    url = f"https://{domain}"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }
    try:
        res = requests.get(url, headers=headers, timeout=10)
        res.raise_for_status()
        soup = BeautifulSoup(res.text, "html.parser")
        
        # Remove non-visible code blocks like scripts and stylesheets
        for tag in soup(["script", "style", "noscript", "svg"]):
            tag.decompose()
            
        clean_text = " ".join(soup.get_text(separator=" ").split())
        logging.info(f"Scraped {len(clean_text[:max_chars])} chars from {url}")
        return clean_text[:max_chars]
    except Exception as e:
        logging.warning(f"Could not scrape {url} ({e}). Falling back to CSV notes.")
        return ""

# 4. Claude AI Enrichment & ICP Scoring (Structured JSON Output)
def score_account_with_claude(company_name: str, domain: str, notes: str, web_text: str) -> dict:
    """Uses Claude to evaluate ICP fit using live website copy and CSV context."""
    prompt = f"""
    You are a GTM Engineer scoring accounts for a B2B SaaS Revenue Intelligence tool.
    Target ICP: B2B software, cloud, cybersecurity, or enterprise tech companies with complex sales teams.
    
    Analyze this company:
    - Name: {company_name}
    - Domain: {domain}
    - Internal CRM Notes: {notes}
    - Live Homepage Copy: {web_text if web_text else "Unavailable"}
    
    Return ONLY a valid JSON object with these exact keys:
    {{
        "icp_score": <integer from 1 to 100>,
        "tier": "<Tier 1, Tier 2, or Tier 3>",
        "summary": "<1-sentence summary of what they do based on their live site>",
        "outbound_hook": "<1-sentence personalized angle for a sales rep>"
    }}
    """
    try:
        response = anthropic_client.messages.create(
            model="claude-haiku-5-5",
            max_tokens=1000,
            messages=[{"role": "user", "content": prompt}]
        )
        raw_text = next(block.text for block in response.content if block.type == "text").strip()
        if raw_text.startswith("```"):
            raw_text = raw_text.strip("`").replace("json\n", "", 1).strip()
        return json.loads(raw_text)
    except Exception as e:
        logging.error(f"Claude enrichment failed for {domain}: {e}")
        return None

# 5. HubSpot CRM Upsert (Search by Domain -> Update or Create)
def upsert_hubspot_company(company_name: str, domain: str, enrichment: dict):
    """Checks if domain exists in HubSpot to prevent duplicates, then updates or creates."""
    search_url = "https://api.hubapi.com/crm/v3/objects/companies/search"
    search_payload = {
        "filterGroups": [{
            "filters": [{"propertyName": "domain", "operator": "EQ", "value": domain}]
        }]
    }
    
    properties = {
        "name": company_name,
        "domain": domain,
        "description": f"[ICP Score: {enrichment['icp_score']}/100 | {enrichment['tier']}] {enrichment['summary']} | Hook: {enrichment['outbound_hook']}"
    }

    try:
        search_res = requests.post(search_url, headers=HUBSPOT_HEADERS, json=search_payload, timeout=10)
        search_res.raise_for_status()
        results = search_res.json().get("results", [])

        if results:
            company_id = results[0]["id"]
            update_url = f"https://api.hubapi.com/crm/v3/objects/companies/{company_id}"
            res = requests.patch(update_url, headers=HUBSPOT_HEADERS, json={"properties": properties}, timeout=10)
            res.raise_for_status()
            logging.info(f"UPDATED existing HubSpot record: {domain} (ID: {company_id})")
        else:
            create_url = "https://api.hubapi.com/crm/v3/objects/companies"
            res = requests.post(create_url, headers=HUBSPOT_HEADERS, json={"properties": properties}, timeout=10)
            res.raise_for_status()
            logging.info(f"CREATED new HubSpot record: {domain}")
            
    except requests.exceptions.RequestException as e:
        logging.error(f"HubSpot API error for {domain}: {e}")

# 6. Main Pipeline Orchestration
def run_pipeline(csv_path: str):
    logging.info("Starting GTM Account Enrichment Pipeline...")
    df = pd.read_csv(csv_path)
    
    df["clean_domain"] = df["website"].apply(normalize_domain)
    initial_count = len(df)
    df = df[df["clean_domain"] != ""].drop_duplicates(subset=["clean_domain"])
    logging.info(f"Deduplicated leads: {initial_count} raw rows -> {len(df)} unique accounts.")

    for _, row in df.iterrows():
        domain = row["clean_domain"]
        name = row["company_name"]
        notes = row.get("notes", "") if pd.notna(row.get("notes")) else ""

        logging.info(f"Processing {name} ({domain})...")
        live_web_text = fetch_website_text(domain)
        enrichment = score_account_with_claude(name, domain, notes, live_web_text)
        
        if enrichment:
            upsert_hubspot_company(name, domain, enrichment)
        
        time.sleep(0.5)

    logging.info("Pipeline execution complete.")

if __name__ == "__main__":
    run_pipeline("leads.csv")
