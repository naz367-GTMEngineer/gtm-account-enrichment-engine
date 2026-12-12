# GTM Account Enrichment & ICP Scoring Engine

An automated Go-to-Market (GTM) data pipeline that ingests raw target account lists, normalizes and deduplicates domains, scrapes live website positioning, scores Ideal Customer Profile (ICP) fit using **Claude API** (structured JSON outputs), and performs idempotent upserts into **HubSpot CRM**.

## Business Problem Solved
Revenue teams waste hours manually researching accounts and frequently create duplicate CRM records from inconsistent URLs (`https://company.com` vs. `company.com`). This pipeline automates account qualification and CRM hygiene on a daily schedule so reps always have clean, scored accounts with tailored outreach hooks ready to call.

## Architecture & Workflow
1. **Domain Normalization & Deduplication (`pandas` + `urllib`):** Strips protocols (`http/https`) and `www.` prefixes to deduplicate raw CSV inputs *before* making paid LLM or CRM API calls.
2. **Live Web Enrichment (`requests` + `BeautifulSoup`):** Fetches live homepage copy and strips HTML boilerplate to capture up-to-date product positioning.
3. **AI Qualification & Structured Scoring (`Anthropic Claude API`):** Evaluates each account against a B2B SaaS ICP and enforces strict JSON output containing:
   - `icp_score` (1–100)
   - `tier` (Tier 1, Tier 2, or Tier 3)
   - `summary` (1-sentence value proposition)
   - `outbound_hook` (1-sentence personalized sales angle)
4. **Idempotent CRM Sync (`HubSpot REST API`):** Searches HubSpot by normalized domain before writing—updating (`PATCH`) existing company records or creating (`POST`) net-new records to maintain a single source of truth.
5. **Automated Cloud Execution (`GitHub Actions`):** Scheduled via cron (`daily_enrich.yml`) to run automatically every morning at 9:00 AM IST with encrypted repository secrets.

## Tech Stack
- **Language & Libraries:** Python 3.12, `anthropic`, `requests`, `pandas`, `beautifulsoup4`, `python-dotenv`
- **AI & CRM:** Anthropic Claude API, HubSpot CRM REST API v3
- **DevOps & Automation:** Git, GitHub Actions (Cron + Manual Dispatch)

## Local Setup & Usage
1. Clone the repository:
   ```bash
   git clone https://github.com
   cd gtm-account-enrichment-engine
   ```
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Create a `.env` file in the root directory:
   ```env
   ANTHROPIC_API_KEY=your_anthropic_api_key
   HUBSPOT_ACCESS_TOKEN=your_hubspot_service_key
   ```
4. Run the pipeline:
   ```bash
   python enrich_and_sync.py
   ```
