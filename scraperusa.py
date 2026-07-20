#!/usr/bin/env python3
"""USA Google Maps business scraper with a localhost web interface.

Install:
    pip install -r requirements-usa.txt
    playwright install chromium

Run:
    python3 scraperusa.py
    Open http://127.0.0.1:5000

Windows users can run run_usa_scraper_windows.bat instead.
"""

import asyncio
import csv
import io
import json
import os
import random
import re
import threading
import time
import urllib.parse
from datetime import datetime
from pathlib import Path
from typing import Dict, List

from flask import Flask, Response, jsonify, render_template_string, request
from playwright.async_api import async_playwright


APP_DIR = Path(__file__).resolve().parent
DATA_DIR = APP_DIR / "usa_scraper_data"
DATA_DIR.mkdir(exist_ok=True)
SAVE_FILE = DATA_DIR / "latest_results.json"
MAX_RESULTS = 1000
app = Flask(__name__)

USA_DATA = {
    "Alabama": ["All Alabama", "Birmingham", "Montgomery", "Mobile", "Huntsville"],
    "Alaska": ["All Alaska", "Anchorage", "Fairbanks", "Juneau"],
    "Arizona": ["All Arizona", "Phoenix", "Tucson", "Mesa", "Scottsdale", "Tempe"],
    "Arkansas": ["All Arkansas", "Little Rock", "Fayetteville", "Fort Smith"],
    "California": ["All California", "Los Angeles", "San Francisco", "San Diego", "San Jose", "Sacramento", "Fresno", "Oakland", "Irvine", "Long Beach"],
    "Colorado": ["All Colorado", "Denver", "Colorado Springs", "Aurora", "Fort Collins", "Boulder"],
    "Connecticut": ["All Connecticut", "Bridgeport", "New Haven", "Stamford", "Hartford"],
    "Delaware": ["All Delaware", "Wilmington", "Dover", "Newark"],
    "Florida": ["All Florida", "Miami", "Orlando", "Tampa", "Jacksonville", "Fort Lauderdale", "Tallahassee"],
    "Georgia": ["All Georgia", "Atlanta", "Augusta", "Savannah", "Athens", "Macon"],
    "Hawaii": ["All Hawaii", "Honolulu", "Hilo", "Kailua"],
    "Idaho": ["All Idaho", "Boise", "Meridian", "Nampa"],
    "Illinois": ["All Illinois", "Chicago", "Aurora", "Naperville", "Rockford", "Springfield"],
    "Indiana": ["All Indiana", "Indianapolis", "Fort Wayne", "Evansville", "South Bend"],
    "Iowa": ["All Iowa", "Des Moines", "Cedar Rapids", "Davenport"],
    "Kansas": ["All Kansas", "Wichita", "Overland Park", "Kansas City", "Topeka"],
    "Kentucky": ["All Kentucky", "Louisville", "Lexington", "Bowling Green"],
    "Louisiana": ["All Louisiana", "New Orleans", "Baton Rouge", "Shreveport", "Lafayette"],
    "Maine": ["All Maine", "Portland", "Lewiston", "Bangor"],
    "Maryland": ["All Maryland", "Baltimore", "Frederick", "Rockville", "Annapolis"],
    "Massachusetts": ["All Massachusetts", "Boston", "Worcester", "Springfield", "Cambridge"],
    "Michigan": ["All Michigan", "Detroit", "Grand Rapids", "Ann Arbor", "Lansing"],
    "Minnesota": ["All Minnesota", "Minneapolis", "Saint Paul", "Rochester", "Duluth"],
    "Mississippi": ["All Mississippi", "Jackson", "Gulfport", "Southaven"],
    "Missouri": ["All Missouri", "Kansas City", "St. Louis", "Springfield", "Columbia"],
    "Montana": ["All Montana", "Billings", "Missoula", "Great Falls"],
    "Nebraska": ["All Nebraska", "Omaha", "Lincoln", "Bellevue"],
    "Nevada": ["All Nevada", "Las Vegas", "Henderson", "Reno", "Carson City"],
    "New Hampshire": ["All New Hampshire", "Manchester", "Nashua", "Concord"],
    "New Jersey": ["All New Jersey", "Newark", "Jersey City", "Paterson", "Edison"],
    "New Mexico": ["All New Mexico", "Albuquerque", "Las Cruces", "Santa Fe"],
    "New York": ["All New York", "New York City", "Manhattan", "Brooklyn", "Queens", "Buffalo", "Rochester", "Albany"],
    "North Carolina": ["All North Carolina", "Charlotte", "Raleigh", "Greensboro", "Durham", "Wilmington"],
    "North Dakota": ["All North Dakota", "Fargo", "Bismarck", "Grand Forks"],
    "Ohio": ["All Ohio", "Columbus", "Cleveland", "Cincinnati", "Toledo", "Akron"],
    "Oklahoma": ["All Oklahoma", "Oklahoma City", "Tulsa", "Norman"],
    "Oregon": ["All Oregon", "Portland", "Eugene", "Salem", "Bend"],
    "Pennsylvania": ["All Pennsylvania", "Philadelphia", "Pittsburgh", "Allentown", "Erie"],
    "Rhode Island": ["All Rhode Island", "Providence", "Warwick", "Cranston"],
    "South Carolina": ["All South Carolina", "Charleston", "Columbia", "Greenville"],
    "South Dakota": ["All South Dakota", "Sioux Falls", "Rapid City", "Aberdeen"],
    "Tennessee": ["All Tennessee", "Nashville", "Memphis", "Knoxville", "Chattanooga"],
    "Texas": ["All Texas", "Houston", "Dallas", "Austin", "San Antonio", "Fort Worth", "El Paso", "Arlington"],
    "Utah": ["All Utah", "Salt Lake City", "West Valley City", "Provo"],
    "Vermont": ["All Vermont", "Burlington", "South Burlington", "Rutland"],
    "Virginia": ["All Virginia", "Virginia Beach", "Norfolk", "Richmond", "Alexandria", "Roanoke"],
    "Washington": ["All Washington", "Seattle", "Spokane", "Tacoma", "Bellevue", "Vancouver"],
    "West Virginia": ["All West Virginia", "Charleston", "Huntington", "Morgantown"],
    "Wisconsin": ["All Wisconsin", "Milwaukee", "Madison", "Green Bay", "Kenosha"],
    "Wyoming": ["All Wyoming", "Cheyenne", "Casper", "Laramie"],
}

CATEGORIES = ["restaurant", "cafe", "salon", "dentist", "plumber", "electrician",
              "law firm", "real estate", "auto repair", "contractor", "cleaning service",
              "landscaping", "gym", "hotel", "pharmacy", "IT services", "web design"]

FIELDS = ["Name", "Phone", "Email", "Website", "Address", "City", "State", "Category",
          "Latitude", "Longitude", "Rating", "Reviews", "Opening_Hours", "Plus_Code",
          "Facebook", "Instagram", "Twitter", "Google_Maps_URL", "Has_Website"]

lock = threading.RLock()
job = {
    "running": False, "stop": False, "results": [], "logs": [], "seen": set(),
    "target": 0, "failed": 0, "started_at": None, "finished_at": None,
    "query": "", "status": "Ready",
}


def add_log(message: str):
    line = f"[{datetime.now().strftime('%H:%M:%S')}] {message}"
    with lock:
        job["logs"].append(line)
        job["logs"] = job["logs"][-500:]
    print(line, flush=True)


def clean_text(value, default="N/A"):
    value = re.sub(r"\s+", " ", value or "").strip()
    return value if value else default


def normalize_url(url: str) -> str:
    if not url:
        return "N/A"
    url = urllib.parse.unquote(url).strip()
    if url.startswith("//"):
        url = "https:" + url
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    return url


def extract_emails(text: str) -> List[str]:
    matches = re.findall(r"[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}", text or "", re.I)
    blocked = ("example.com", "domain.com", "sentry.io", "wixpress.com", "google.com",
               ".png", ".jpg", ".jpeg", ".webp", ".svg")
    output = []
    for email in matches:
        email = email.lower().strip(".,;:()[]<>")
        if len(email) < 100 and not any(x in email for x in blocked) and email not in output:
            output.append(email)
    return output


def save_results():
    with lock:
        payload = {"saved_at": datetime.now().isoformat(), "query": job["query"],
                   "results": list(job["results"])}
    temp = SAVE_FILE.with_suffix(".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(SAVE_FILE)


class USAMapsScraper:
    def __init__(self, state, city, category, target, fetch_emails, headless):
        self.state, self.city, self.category = state, city, category
        self.target, self.fetch_emails, self.headless = target, fetch_emails, headless
        self.pw = self.browser = self.context = self.search_page = self.detail_page = self.web_page = None

    async def start_browser(self):
        self.pw = await async_playwright().start()
        self.browser = await self.pw.chromium.launch(
            headless=self.headless,
            args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-blink-features=AutomationControlled"],
        )
        self.context = await self.browser.new_context(
            locale="en-US", viewport={"width": 1440, "height": 900},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
        )
        await self.context.add_init_script("Object.defineProperty(navigator,'webdriver',{get:()=>undefined})")
        self.search_page = await self.context.new_page()
        self.detail_page = await self.context.new_page()
        self.web_page = await self.context.new_page()

    async def close(self):
        try:
            if self.context: await self.context.close()
            if self.browser: await self.browser.close()
            if self.pw: await self.pw.stop()
        except Exception:
            pass

    async def text(self, selector: str) -> str:
        try:
            el = self.detail_page.locator(selector).first
            if await el.count():
                return clean_text(await el.inner_text(timeout=2500))
        except Exception:
            pass
        return "N/A"

    async def attr(self, selector: str, name: str) -> str:
        try:
            el = self.detail_page.locator(selector).first
            if await el.count():
                return clean_text(await el.get_attribute(name, timeout=2500))
        except Exception:
            pass
        return "N/A"

    async def collect_urls(self) -> List[str]:
        urls, seen = [], set()
        stagnant = 0
        while len(urls) < self.target and stagnant < 25 and not job["stop"]:
            hrefs = await self.search_page.locator('a[href*="/maps/place/"]').evaluate_all(
                "els => els.map(e => e.href)"
            )
            before = len(urls)
            for href in hrefs:
                canonical = href.split("&authuser=")[0]
                if canonical not in seen:
                    seen.add(canonical)
                    urls.append(canonical)
                    if len(urls) >= self.target:
                        break
            stagnant = stagnant + 1 if len(urls) == before else 0
            with lock:
                job["status"] = f"Discovering listings: {len(urls)}/{self.target}"
            feed = self.search_page.locator('div[role="feed"]').first
            if await feed.count():
                await feed.evaluate("el => el.scrollTo(0, el.scrollHeight)")
            else:
                await self.search_page.mouse.wheel(0, 1500)
            await asyncio.sleep(random.uniform(1.1, 1.8))
        return urls

    async def website_email(self, website: str) -> str:
        if not self.fetch_emails or website == "N/A":
            return "N/A"
        parsed = urllib.parse.urlsplit(website)
        root = f"{parsed.scheme}://{parsed.netloc}" if parsed.netloc else website.rstrip("/")
        candidates = [website, root + "/contact", root + "/contact-us", root + "/about", root + "/about-us"]
        visited = set()
        for url in candidates:
            if url in visited or job["stop"]: continue
            visited.add(url)
            try:
                await self.web_page.goto(url, wait_until="domcontentloaded", timeout=12000)
                html = await self.web_page.content()
                emails = extract_emails(html)
                if emails: return emails[0]
            except Exception:
                continue
        return "N/A"

    async def details(self, url: str) -> Dict:
        data = {field: "N/A" for field in FIELDS}
        data.update({"City": self.city, "State": self.state, "Category": self.category,
                     "Google_Maps_URL": url, "Has_Website": "No"})
        await self.detail_page.goto(url, wait_until="domcontentloaded", timeout=30000)
        try:
            await self.detail_page.locator("h1").first.wait_for(timeout=10000)
        except Exception:
            pass
        await asyncio.sleep(random.uniform(.8, 1.4))

        data["Name"] = await self.text("h1")
        data["Address"] = await self.attr('[data-item-id="address"]', "aria-label")
        if data["Address"] != "N/A": data["Address"] = re.sub(r"^Address:\s*", "", data["Address"], flags=re.I)
        phone = await self.attr('[data-item-id^="phone:tel:"]', "aria-label")
        if phone == "N/A": phone = await self.text('[data-item-id^="phone:tel:"]')
        data["Phone"] = re.sub(r"^(Phone|Call):\s*", "", phone, flags=re.I) if phone != "N/A" else phone

        website = await self.attr('a[data-item-id="authority"]', "href")
        if website != "N/A":
            data["Website"], data["Has_Website"] = normalize_url(website), "Yes"
        data["Plus_Code"] = await self.text('[data-item-id="oloc"]')

        rating = await self.attr('[role="img"][aria-label*="star"]', "aria-label")
        match = re.search(r"([0-5](?:\.\d+)?)", rating)
        if match: data["Rating"] = match.group(1)
        body = await self.detail_page.locator("body").inner_text()
        review = re.search(r"([\d,]+)\s+reviews?", body, re.I)
        if review: data["Reviews"] = review.group(1).replace(",", "")
        hours = await self.attr('[data-item-id="oh"]', "aria-label")
        if hours != "N/A": data["Opening_Hours"] = hours

        current_url = self.detail_page.url
        coords = re.search(r"@(-?\d+\.\d+),(-?\d+\.\d+)", current_url)
        if not coords: coords = re.search(r"!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)", current_url)
        if coords: data["Latitude"], data["Longitude"] = coords.group(1), coords.group(2)

        html = await self.detail_page.content()
        socials = {"Facebook": r'https?://(?:www\.)?facebook\.com/[\w.\-/]+',
                   "Instagram": r'https?://(?:www\.)?instagram\.com/[\w.\-/]+',
                   "Twitter": r'https?://(?:www\.)?(?:twitter|x)\.com/[\w.\-/]+'}
        for key, pattern in socials.items():
            found = re.search(pattern, html, re.I)
            if found: data[key] = found.group(0).replace("&amp;", "&")
        direct = extract_emails(body + " " + html)
        data["Email"] = direct[0] if direct else await self.website_email(data["Website"])
        return data

    async def run(self):
        city = self.city.replace("All ", "").strip()
        location = self.state if city == self.state else f"{city}, {self.state}"
        query = f"{self.category} in {location}, USA"
        with lock: job["query"] = query
        add_log(f"Searching Google Maps: {query}")
        await self.start_browser()
        search_url = "https://www.google.com/maps/search/" + urllib.parse.quote(query)
        await self.search_page.goto(search_url, wait_until="domcontentloaded", timeout=60000)
        await asyncio.sleep(3)
        urls = await self.collect_urls()
        add_log(f"Discovered {len(urls)} unique listings. Extracting details.")
        for index, url in enumerate(urls, 1):
            if job["stop"]: break
            try:
                record = await self.details(url)
                identity = (record["Name"].lower(), record["Address"].lower())
                with lock:
                    if identity not in job["seen"]:
                        job["seen"].add(identity)
                        job["results"].append(record)
                    job["status"] = f"Extracted {len(job['results'])}/{self.target}"
                add_log(f"{index}/{len(urls)} — {record['Name']}")
                if index % 10 == 0: save_results()
            except Exception as exc:
                with lock: job["failed"] += 1
                add_log(f"Failed listing {index}: {str(exc)[:100]}")
            await asyncio.sleep(random.uniform(.5, 1.0))
        save_results()


def worker(config):
    scraper = USAMapsScraper(**config)
    try:
        asyncio.run(scraper.run())
        status = "Stopped" if job["stop"] else "Complete"
    except Exception as exc:
        add_log(f"Fatal error: {exc}")
        status = "Error"
    finally:
        try: asyncio.run(scraper.close())
        except Exception: pass
        with lock:
            job["running"] = False
            job["finished_at"] = time.time()
            job["status"] = status
        add_log(status)


@app.get("/")
def home():
    return render_template_string(HTML, states=USA_DATA, categories=CATEGORIES, max_results=MAX_RESULTS)


@app.post("/api/start")
def start_job():
    body = request.get_json(silent=True) or {}
    with lock:
        if job["running"]: return jsonify({"error": "A scrape is already running"}), 409
        state = clean_text(body.get("state"), "")
        city = clean_text(body.get("city"), "")
        category = clean_text(body.get("category"), "")
        if state not in USA_DATA or not city or not category:
            return jsonify({"error": "State, city/area, and business type are required"}), 400
        try: target = int(body.get("limit", 20))
        except (TypeError, ValueError): return jsonify({"error": "Limit must be a number"}), 400
        if not 1 <= target <= MAX_RESULTS:
            return jsonify({"error": f"Limit must be between 1 and {MAX_RESULTS}"}), 400
        job.update({"running": True, "stop": False, "results": [], "logs": [], "seen": set(),
                    "target": target, "failed": 0, "started_at": time.time(), "finished_at": None,
                    "query": "", "status": "Starting"})
    config = {"state": state, "city": city, "category": category, "target": target,
              "fetch_emails": bool(body.get("fetch_emails", True)),
              "headless": bool(body.get("headless", True))}
    threading.Thread(target=worker, args=(config,), daemon=True).start()
    return jsonify({"ok": True})


@app.post("/api/stop")
def stop_job():
    with lock: job["stop"] = True; job["status"] = "Stopping"
    return jsonify({"ok": True})


@app.get("/api/status")
def get_status():
    with lock:
        elapsed = int(time.time() - job["started_at"]) if job["started_at"] else 0
        return jsonify({"running": job["running"], "status": job["status"],
                        "count": len(job["results"]), "target": job["target"],
                        "failed": job["failed"], "elapsed": elapsed,
                        "logs": job["logs"][-100:], "results": job["results"][-200:]})


@app.get("/api/export/<fmt>")
def export(fmt):
    with lock: rows = list(job["results"])
    if not rows: return jsonify({"error": "No results to export"}), 404
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    if fmt == "json":
        return Response(json.dumps(rows, ensure_ascii=False, indent=2), mimetype="application/json",
                        headers={"Content-Disposition": f"attachment; filename=usa_leads_{stamp}.json"})
    if fmt == "csv":
        output = io.StringIO(); writer = csv.DictWriter(output, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader(); writer.writerows(rows)
        return Response("\ufeff" + output.getvalue(), mimetype="text/csv",
                        headers={"Content-Disposition": f"attachment; filename=usa_leads_{stamp}.csv"})
    return jsonify({"error": "Supported formats: csv, json"}), 400


HTML = r'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>USA Business Lead Scraper</title>
<style>
:root{--bg:#07111f;--card:#101d2f;--line:#263a52;--text:#ecf4ff;--muted:#91a4bb;--blue:#36a3ff;--green:#28d79c;--red:#ff6474}
*{box-sizing:border-box}
html,body{width:100%;min-height:100%;margin:0}
body{background:linear-gradient(135deg,#07111f,#0b1729);color:var(--text);font:14px Inter,system-ui,sans-serif;overflow-x:hidden}
.wrap{width:100%;max-width:none;min-height:100vh;margin:0;padding:clamp(10px,1.6vw,24px)}
.top{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:18px}
h1{margin:0;font-size:clamp(20px,2vw,27px)}
.badge{flex:none;background:#16304c;color:#74c3ff;padding:8px 12px;border-radius:20px}
.card{min-width:0;background:rgba(16,29,47,.96);border:1px solid var(--line);border-radius:15px;padding:clamp(11px,1.2vw,17px);box-shadow:0 14px 35px #0003}
.controls{display:grid;grid-template-columns:repeat(5,minmax(150px,1fr));gap:12px}
.field{min-width:0}.field label{display:block;color:var(--muted);margin:0 0 6px}.field input,.field select{width:100%;height:42px;border:1px solid var(--line);border-radius:9px;background:#0a1627;color:var(--text);padding:0 11px}
.options{display:flex;gap:22px;align-items:center;flex-wrap:wrap;margin-top:14px}.actions{margin-left:auto;display:flex;gap:8px;flex-wrap:wrap}
button,.button{border:0;border-radius:9px;padding:11px 17px;color:white;background:var(--blue);cursor:pointer;text-decoration:none;font-weight:700;text-align:center}button.stop{background:var(--red)}button:disabled{opacity:.45;cursor:not-allowed}
.stats{display:grid;grid-template-columns:repeat(5,minmax(120px,1fr));gap:12px;margin:14px 0}.stat strong{display:block;font-size:clamp(19px,2vw,24px);margin-top:5px;overflow:hidden;text-overflow:ellipsis}.muted{color:var(--muted)}
.progress{height:9px;background:#07111f;border-radius:10px;overflow:hidden;margin-top:11px}.progress i{display:block;height:100%;width:0;background:linear-gradient(90deg,var(--blue),var(--green));transition:.3s}
.grid{display:flex;flex-direction:column;gap:14px;width:100%}.grid>.card{width:100%}.grid>.card:last-child{order:-1}
.log{height:clamp(180px,25vh,320px);overflow:auto;background:#07111f;border-radius:10px;padding:12px;white-space:pre-wrap;color:#a9bed5}
.tablebox{width:100%;height:clamp(340px,52vh,720px);overflow:auto}table{width:100%;border-collapse:collapse;min-width:850px;table-layout:auto}th{position:sticky;top:0;z-index:1;background:#17273b;color:#9fc0de;text-align:left;padding:10px}td{border-bottom:1px solid #20334a;padding:10px;max-width:340px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}a{color:#65bdff}.error{color:#ff8d98;margin-top:8px}
@media(max-width:1100px){.controls{grid-template-columns:repeat(3,minmax(160px,1fr))}.stats{grid-template-columns:repeat(5,minmax(100px,1fr))}}
@media(max-width:720px){.wrap{padding:8px}.top{align-items:flex-start}.badge{font-size:11px}.controls{grid-template-columns:1fr 1fr}.stats{grid-template-columns:repeat(2,1fr)}.stats .card:first-child{grid-column:1/-1}.options{align-items:stretch}.actions{width:100%;margin-left:0}.actions button,.actions .button{flex:1;min-width:120px}.tablebox{height:55vh}.log{height:220px}}
@media(max-width:430px){.controls{grid-template-columns:1fr}.top .muted{font-size:12px}.badge{display:none}.stats{gap:8px}.card{border-radius:11px}.actions button,.actions .button{width:100%;flex:auto}table{min-width:760px}}
</style></head><body><div class="wrap">
<div class="top"><div><h1>🇺🇸 USA Business Lead Scraper</h1><div class="muted">Google Maps business details and website email discovery</div></div><span class="badge">Localhost • up to {{ max_results }}</span></div>
<div class="card"><div class="controls">
<div class="field"><label>State</label><select id="state"></select></div>
<div class="field"><label>City / area</label><select id="city"></select></div>
<div class="field"><label>Business type</label><input id="category" list="cats" value="restaurant"><datalist id="cats">{% for c in categories %}<option value="{{c}}">{% endfor %}</datalist></div>
<div class="field"><label>Result limit (1–1000)</label><input id="limit" type="number" min="1" max="1000" value="20"></div>
<div class="field"><label>Browser mode</label><select id="headless"><option value="true">Background</option><option value="false">Visible browser</option></select></div>
</div><div class="options"><label><input id="emails" type="checkbox" checked> Visit websites to find email</label><div class="actions"><a class="button" href="/api/export/csv">Export CSV</a><a class="button" href="/api/export/json">Export JSON</a><button class="stop" id="stop" disabled>Stop</button><button id="start">Start scraping</button></div></div><div id="error" class="error"></div></div>
<div class="stats"><div class="card stat"><span class="muted">Status</span><strong id="status">Ready</strong></div><div class="card stat"><span class="muted">Extracted</span><strong id="count">0</strong></div><div class="card stat"><span class="muted">Target</span><strong id="target">0</strong></div><div class="card stat"><span class="muted">Failed</span><strong id="failed">0</strong></div><div class="card stat"><span class="muted">Elapsed</span><strong id="elapsed">00:00</strong></div></div>
<div class="card" style="margin-bottom:14px"><div class="progress"><i id="bar"></i></div></div>
<div class="grid"><div class="card"><h3>Live log</h3><div id="log" class="log"></div></div><div class="card"><h3>Results</h3><div class="tablebox"><table><thead><tr><th>Name</th><th>Phone</th><th>Email</th><th>Website</th><th>Location</th><th>Rating</th></tr></thead><tbody id="rows"></tbody></table></div></div></div>
</div><script>
const states={{ states|tojson }}; const state=document.querySelector('#state'),city=document.querySelector('#city');
Object.keys(states).forEach(x=>state.add(new Option(x,x))); state.value='California';
function cities(){city.innerHTML='';states[state.value].forEach(x=>city.add(new Option(x,x)))} state.onchange=cities;cities();
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
document.querySelector('#start').onclick=async()=>{document.querySelector('#error').textContent='';let body={state:state.value,city:city.value,category:document.querySelector('#category').value,limit:Number(document.querySelector('#limit').value),fetch_emails:document.querySelector('#emails').checked,headless:document.querySelector('#headless').value==='true'};let r=await fetch('/api/start',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(body)}),d=await r.json();if(!r.ok)document.querySelector('#error').textContent=d.error||'Unable to start';poll()};
document.querySelector('#stop').onclick=()=>fetch('/api/stop',{method:'POST'});
async function poll(){try{let d=await(await fetch('/api/status')).json();['status','count','target','failed'].forEach(k=>document.querySelector('#'+k).textContent=d[k]);let m=Math.floor(d.elapsed/60),s=d.elapsed%60;document.querySelector('#elapsed').textContent=String(m).padStart(2,'0')+':'+String(s).padStart(2,'0');document.querySelector('#bar').style.width=(d.target?Math.min(100,d.count/d.target*100):0)+'%';document.querySelector('#start').disabled=d.running;document.querySelector('#stop').disabled=!d.running;let log=document.querySelector('#log');log.textContent=d.logs.join('\n');log.scrollTop=log.scrollHeight;document.querySelector('#rows').innerHTML=d.results.slice().reverse().map(r=>`<tr><td title="${esc(r.Name)}">${esc(r.Name)}</td><td>${esc(r.Phone)}</td><td>${esc(r.Email)}</td><td>${r.Website!=='N/A'?`<a href="${esc(r.Website)}" target="_blank">${esc(r.Website)}</a>`:'N/A'}</td><td title="${esc(r.Address)}">${esc(r.Address)}</td><td>${esc(r.Rating)}</td></tr>`).join('')}catch(e){}setTimeout(poll,1500)}poll();
</script></body></html>'''


if __name__ == "__main__":
    print("USA scraper: http://127.0.0.1:5000", flush=True)
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")), debug=False, threaded=True)
