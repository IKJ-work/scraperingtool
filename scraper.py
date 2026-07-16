#!/usr/bin/env python3
"""
Pakistan Mall Scraper
Scrapes all malls across Pakistan from Google Maps
Data: Mall name, City, Location, Floors, Parking, Timings, Description

INSTALL:
    pip install flask playwright pandas openpyxl requests
    playwright install chromium

RUN:
    python3 mall_scraper_pakistan.py
    Open: http://localhost:5001
"""

import asyncio, base64, json, os, queue, random, re, socket
import threading, time, urllib.parse
from datetime import datetime
from typing import Dict, List

import pandas as pd
import requests
from flask import Flask, Response, jsonify, render_template_string, request, send_file
from playwright.async_api import async_playwright

app = Flask(__name__)

def get_lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80)); ip = s.getsockname()[0]; s.close(); return ip
    except: return "127.0.0.1"

LAN_IP = get_lan_ip()

# ── PAKISTAN CITIES ───────────────────────────────────────────────────────────
PAKISTAN_CITIES = [
    "Karachi", "Lahore", "Islamabad", "Rawalpindi", "Faisalabad",
    "Multan", "Peshawar", "Quetta", "Sialkot", "Gujranwala",
    "Hyderabad", "Abbottabad", "Bahawalpur", "Sargodha", "Sukkur",
    "Larkana", "Sheikhupura", "Rahim Yar Khan", "Jhang", "Gujrat",
    "Mardan", "Kasur", "Dera Ghazi Khan", "Nawabshah", "Mingora",
    "Sahiwal", "Mirpur", "Mirpur Khas", "Sadiqabad", "Okara",
]

# Search queries to find malls
MALL_QUERIES = [
    "shopping mall",
    "shopping plaza",
    "trade centre",
    "commercial plaza",
    "hypermarket",
    "shopping centre",
    "mall Pakistan",
]

# ── SAVE/PROGRESS ─────────────────────────────────────────────────────────────
SAVE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "mall_progress")
os.makedirs(SAVE_DIR, exist_ok=True)
SAVE_FILE = os.path.join(SAVE_DIR, "pakistan_malls.json")

def save_malls(results: list, processed_urls: set, cities_done: list):
    try:
        with open(SAVE_FILE, "w", encoding="utf-8") as f:
            json.dump({
                "saved_at": datetime.now().isoformat(),
                "count": len(results),
                "cities_done": cities_done,
                "processed_urls": list(processed_urls),
                "results": results,
            }, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[SAVE ERR] {e}")

def load_malls():
    if not os.path.exists(SAVE_FILE):
        return [], set(), [], None
    try:
        with open(SAVE_FILE, "r", encoding="utf-8") as f:
            d = json.load(f)
        return (d.get("results",[]), set(d.get("processed_urls",[])),
                d.get("cities_done",[]), d.get("saved_at"))
    except: return [], set(), [], None

def clear_malls():
    if os.path.exists(SAVE_FILE):
        os.remove(SAVE_FILE)

# ── GLOBAL STATE ──────────────────────────────────────────────────────────────
state = {
    "running": False, "stopped": False,
    "results": [], "current_city": "",
    "cities_done": [], "cities_total": 0,
    "stats": {"extracted":0,"failed":0,"start_time":None},
}
log_q: queue.Queue = queue.Queue()
images_store: Dict[str, str] = {}
export_df = None

def log(msg): log_q.put(f"[{datetime.now().strftime('%H:%M:%S')}]  {msg}")

# ── SCRAPER ───────────────────────────────────────────────────────────────────
class MallScraper:
    def __init__(self):
        self.page = self.browser = self.pw = None

    async def boot(self):
        self.pw = await async_playwright().start()
        self.browser = await self.pw.chromium.launch(
            headless=True,
            args=["--no-sandbox","--disable-dev-shm-usage",
                  "--disable-blink-features=AutomationControlled"],
        )
        ctx = await self.browser.new_context(
            user_agent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                       "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            viewport={"width":1280,"height":900},
        )
        self.page = await ctx.new_page()
        await self.page.add_init_script(
            "Object.defineProperty(navigator,'webdriver',{get:()=>undefined});"
        )

    async def shutdown(self):
        try:
            if self.page:    await self.page.close()
            if self.browser: await self.browser.close()
            if self.pw:      await self.pw.stop()
        except: pass

    async def wait(self, lo=1.5, hi=3.0):
        await asyncio.sleep(random.uniform(lo, hi))

    # ── Helpers ───────────────────────────────────────────────────
    def _phone(self, t):
        for p in [r"\+92[-\s]?\d{2,3}[-\s]?\d{7}",
                  r"0[3][0-9]{2}[-\s]?\d{7}",
                  r"0[2-9][0-9][-\s]?\d{7}"]:
            m = re.findall(p, t)
            if m: return re.sub(r"[\s\-]","",m[0])
        return "N/A"

    def _website(self, html):
        for p in [r'data-item-id=["\']authority["\'][^>]*href=["\']([^"\']+?)["\']']:
            for m in re.findall(p, html, re.I|re.S):
                u = m[0] if isinstance(m,tuple) else m
                if "google" not in u.lower():
                    return u.split("?")[0].rstrip("/")
        return "N/A"

    def _extract_floors(self, text: str) -> str:
        """Extract floor/level information from text."""
        patterns = [
            r"(\d+)\s*(?:floors?|levels?|storeys?|stories)",
            r"(?:ground|lower ground|basement|upper ground)\s*(?:floor|level)",
            r"(?:floor|level)\s*(?:[-:]\s*)?([A-Z0-9]+)",
            r"([BGLUF]\d*)\s*(?:floor|level|:-)",
            r"(\d+)\s*(?:story|storey)",
        ]
        found = []
        for p in patterns:
            m = re.findall(p, text, re.I)
            if m: found.extend([str(x).strip() for x in m])
        # Also look for explicit floor listings
        floor_kw = re.findall(
            r"(?:basement|ground floor|mezzanine|lower ground|upper ground|"
            r"floor \d+|level \d+|\d+(?:st|nd|rd|th) floor)",
            text, re.I)
        found.extend(floor_kw)
        if found:
            seen, u = set(), []
            for f in found:
                fl = f.lower().strip()
                if fl not in seen: seen.add(fl); u.append(f.strip())
            return " | ".join(u[:8])
        return "N/A"

    def _extract_parking(self, text: str) -> str:
        """Extract parking information."""
        patterns = [
            r"parking[^\.\n]{0,120}",
            r"(?:\d+)\s*(?:car|vehicle|parking)\s*(?:spaces?|spots?|capacity)",
            r"(?:multi.?storey|underground|covered|open)\s*parking",
            r"valet\s*parking",
            r"parking\s*(?:available|facility|deck|garage|lot)",
        ]
        found = []
        for p in patterns:
            m = re.findall(p, text, re.I)
            found.extend([x.strip() for x in m if len(x.strip()) > 5])
        if found:
            seen, u = set(), []
            for f in found:
                k = f.lower()[:40]
                if k not in seen: seen.add(k); u.append(f[:120])
            return " | ".join(u[:3])
        return "N/A"

    def _extract_timing(self, text: str) -> str:
        """Extract opening/closing times."""
        patterns = [
            r"(?:open|opens?|opening)[^\.\n]{0,80}",
            r"(?:close|closes?|closing)[^\.\n]{0,60}",
            r"\d{1,2}(?::\d{2})?\s*(?:am|pm)\s*(?:to|[-–])\s*\d{1,2}(?::\d{2})?\s*(?:am|pm)",
            r"(?:daily|every day|all days?)[^\.\n]{0,60}",
            r"(?:monday|saturday|sunday|weekday|weekend)[^\.\n]{0,80}",
            r"\d{1,2}(?::\d{2})?\s*(?:am|pm)",
        ]
        found = []
        for p in patterns:
            m = re.findall(p, text, re.I)
            found.extend([x.strip() for x in m if len(x.strip()) > 4])
        if found:
            seen, u = set(), []
            for f in found:
                k = f.lower()[:30]
                if k not in seen: seen.add(k); u.append(f[:100])
            return " | ".join(u[:4])
        return "N/A"

    def _extract_description(self, text: str, name: str) -> str:
        """Build a short description from available text."""
        lines = [l.strip() for l in text.split("\n") if l.strip()]
        desc_parts = []
        desc_kw = ["mall","plaza","shopping","complex","centre","center",
                   "retail","brand","store","shop","food court","cinema",
                   "entertainment","anchor","tenant","facility","amenity"]
        for line in lines:
            if (any(k in line.lower() for k in desc_kw)
                    and 20 < len(line) < 200
                    and name.lower() not in line.lower()[:10]):
                desc_parts.append(line)
            if len(desc_parts) >= 3: break
        return " ".join(desc_parts)[:300] if desc_parts else "N/A"

    async def _grab_image(self) -> str:
        for sel in ['img[decoding="async"][src*="googleusercontent"]',
                    'button[aria-label*="Photo"] img',
                    'img[src*="lh5.googleusercontent"]',
                    'img[src*="lh3.googleusercontent"]']:
            try:
                el = await self.page.query_selector(sel)
                if el:
                    src = await el.get_attribute("src") or ""
                    if src and "googleusercontent" in src:
                        r = requests.get(src, timeout=6,
                            headers={"User-Agent":"Mozilla/5.0"})
                        if r.status_code == 200 and r.content:
                            ct  = r.headers.get("content-type","image/jpeg")
                            b64 = base64.b64encode(r.content).decode()
                            return f"data:{ct};base64,{b64}"
            except: pass
        return ""

    async def _get_listings(self):
        listings, seen = [], set()
        for sel in ['a[href*="maps/place"]','a[href*="/place/"]']:
            try:
                links = await self.page.query_selector_all(sel)
                for link in links:
                    href = await link.get_attribute("href") or ""
                    if "/maps/place/" not in href: continue
                    title = "Unknown"
                    for ts in ["[role='heading']","h3","div[class*='fontHeadline']"]:
                        try:
                            te = await link.query_selector(ts)
                            if te:
                                t = (await te.inner_text()).strip()
                                if t: title = t; break
                        except: pass
                    full = ("https://www.google.com"+href) if href.startswith("/") else href
                    url  = full.split("?")[0]
                    if url not in seen:
                        seen.add(url); listings.append({"url":url,"title":title})
                if listings: break
            except: pass
        return listings

    def _is_mall(self, name: str, text: str) -> bool:
        """Filter to confirm it's actually a mall/plaza."""
        mall_indicators = [
            "mall","plaza","shopping","centre","center","hypermart",
            "hypermarket","trade centre","expo","galleria","arcade",
            "complex","bazaar","market","emporium","forum","dolmen",
            "lucky one","centaurus","packages","fortress","giga","sozo",
        ]
        combined = (name + " " + text[:500]).lower()
        return any(ind in combined for ind in mall_indicators)

    async def _get_mall_details(self, url: str, city: str) -> Dict:
        data = {
            "Mall_Name":   "N/A",
            "City":        city,
            "Location":    "N/A",
            "Address":     "N/A",
            "Phone":       "N/A",
            "Website":     "N/A",
            "Rating":      "N/A",
            "Reviews":     "N/A",
            "Floors":      "N/A",
            "Parking":     "N/A",
            "Timing":      "N/A",
            "Description": "N/A",
            "Has_Image":   "No",
            "Verified":    "No",
            "Latitude":    "N/A",
            "Longitude":   "N/A",
            "Maps_URL":    url,
        }
        try:
            await self.page.goto(url, timeout=35000, wait_until="domcontentloaded")
            await self.wait(2, 3)

            # Name
            try:
                h1 = await self.page.query_selector("h1")
                if h1: data["Mall_Name"] = (await h1.inner_text()).strip() or "N/A"
            except: pass
            if data["Mall_Name"] == "N/A":
                try: data["Mall_Name"] = (await self.page.title()).replace(" - Google Maps","").strip()
                except: pass

            text  = await self.page.evaluate("()=>document.body.innerText")
            html  = await self.page.evaluate("()=>document.documentElement.outerHTML")
            lines = [l.strip() for l in text.split("\n") if l.strip()]

            # Only keep if it's actually a mall
            if not self._is_mall(data["Mall_Name"], text):
                return None

            # Website
            ws = self._website(html)
            if ws != "N/A": data["Website"] = ws

            # Phone
            for line in lines:
                ph = self._phone(line)
                if ph != "N/A": data["Phone"] = ph; break

            # Address / Location
            addr_kw = ["Road","Street","Block","Phase","Sector","Town","Colony",
                       "DHA","Bahria","Cantt","Near","Opposite","Floor","Plot",
                       "Building","Plaza","Tower","Market","Karachi","Lahore",
                       "Islamabad","Rawalpindi","Pakistan","Gulberg","Clifton",
                       "Defence","Scheme","Jinnah","Mall Road"]
            for line in lines:
                if any(k in line for k in addr_kw) and 12 < len(line) < 150:
                    if "@" not in line and "http" not in line:
                        data["Address"] = line
                        # Extract city from address if not set
                        for c in PAKISTAN_CITIES:
                            if c.lower() in line.lower():
                                data["City"] = c; break
                        break

            # Location (shorter version)
            data["Location"] = data["Address"][:80] if data["Address"] != "N/A" else "N/A"

            # Rating
            for p in [r"(\d+\.\d)\s*\(", r"(\d+\.\d)\s*stars?"]:
                m = re.findall(p, text, re.I)
                if m: data["Rating"] = m[0]; break

            # Reviews
            m = re.findall(r"([\d,]+)\s*reviews?", text, re.I)
            if m: data["Reviews"] = m[0].replace(",","")

            # Floors
            data["Floors"] = self._extract_floors(text)

            # Parking
            data["Parking"] = self._extract_parking(text)

            # Timing
            data["Timing"] = self._extract_timing(text)

            # Description
            data["Description"] = self._extract_description(text, data["Mall_Name"])

            # Verified
            if "claimed" in text.lower() or "verified" in text.lower():
                data["Verified"] = "Yes"

            # Coordinates
            try:
                if "@" in url:
                    parts = url.split("@")[1].split(",")
                    if len(parts) >= 2:
                        data["Latitude"]  = parts[0]
                        data["Longitude"] = parts[1]
            except: pass

            # Image
            img = await self._grab_image()
            if img:
                images_store[data["Mall_Name"]] = img
                data["Has_Image"] = "Yes"

        except Exception as e:
            log(f"  ERR: {str(e)[:60]}")
            state["stats"]["failed"] += 1
            return None
        return data

    # ── MAIN RUN ──────────────────────────────────────────────────
    async def run(self, cities: List[str], fresh: bool = False):
        global export_df

        # Load or clear progress
        if fresh:
            clear_malls()
            prior, processed, cities_done, saved_at = [], set(), [], None
            log("🗑️  Starting fresh — previous data cleared.")
        else:
            prior, processed, cities_done, saved_at = load_malls()
            if prior:
                log(f"▶️  RESUMING — {len(prior)} malls already found")
                log(f"   Saved: {saved_at or 'earlier'}")
                log(f"   Cities done: {', '.join(cities_done) or 'none'}")

        state["results"]      = list(prior)
        state["cities_done"]  = list(cities_done)
        state["cities_total"] = len(cities)
        state["running"]      = True
        state["stopped"]      = False
        state["stats"]        = {"extracted": len(prior), "failed": 0,
                                  "start_time": time.time()}

        try:
            log("━"*55)
            log("🏬  PAKISTAN MALL SCRAPER")
            log(f"Cities to scan : {len(cities)}")
            log(f"Queries/city   : {len(MALL_QUERIES)}")
            log("━"*55)

            await self.boot()

            for city in cities:
                if state["stopped"]: break
                if city in state["cities_done"]:
                    log(f"⏭️  Skipping {city} (already done)")
                    continue

                state["current_city"] = city
                log(f"\n🏙️  === {city.upper()} ===")

                city_count = 0
                for query_kw in MALL_QUERIES:
                    if state["stopped"]: break
                    query = f"{query_kw} in {city} Pakistan"
                    url   = f"https://www.google.com/maps/search/{urllib.parse.quote(query)}"
                    log(f"  🔍 {query}")

                    try:
                        await self.page.goto(url, timeout=45000)
                        await self.wait(4, 6)
                    except:
                        log(f"  ⚠️  Failed to load search"); continue

                    misses = 0
                    while not state["stopped"] and misses < 15:
                        try:
                            sb = await self.page.query_selector('div[role="feed"]')
                            if sb: await sb.evaluate("el=>el.scrollBy(0,1000)")
                            else:  await self.page.evaluate("window.scrollBy(0,1000)")
                        except: await self.page.evaluate("window.scrollBy(0,1000)")
                        await self.wait(2, 3)

                        listings = await self._get_listings()
                        new = [l for l in listings if l["url"] not in processed]

                        if not new:
                            misses += 1
                            try:
                                pt = await self.page.evaluate("()=>document.body.innerText")
                                if "end of results" in pt.lower(): break
                            except: pass
                            continue

                        misses = 0
                        for listing in new:
                            if state["stopped"]: break
                            processed.add(listing["url"])
                            log(f"  📌 {listing['title'][:55]}")

                            d = await self._get_mall_details(listing["url"], city)
                            if d is None:
                                log(f"     ↳ Not a mall, skipped")
                                continue

                            if d["Mall_Name"] == "N/A" and listing["title"] != "Unknown":
                                d["Mall_Name"] = listing["title"]

                            # Dedup by name
                            existing_names = [r["Mall_Name"].lower()
                                              for r in state["results"]]
                            if d["Mall_Name"].lower() in existing_names:
                                log(f"     ↳ Duplicate, skipped")
                                continue

                            state["results"].append(d)
                            state["stats"]["extracted"] += 1
                            city_count += 1

                            log(f"  ✅ {d['Mall_Name']}")
                            if d["Phone"]   != "N/A": log(f"     📞 {d['Phone']}")
                            if d["Timing"]  != "N/A": log(f"     🕐 {d['Timing'][:60]}")
                            if d["Floors"]  != "N/A": log(f"     🏢 Floors: {d['Floors'][:50]}")
                            if d["Parking"] != "N/A": log(f"     🅿️  {d['Parking'][:50]}")

                            # Save after every mall found
                            save_malls(state["results"], processed, state["cities_done"])

                        # Go back to results
                        try:
                            await self.page.go_back()
                            await self.wait(1.5, 2.5)
                        except: pass

                log(f"  ✅ {city_count} malls found in {city}")
                if city not in state["cities_done"]:
                    state["cities_done"].append(city)
                save_malls(state["results"], processed, state["cities_done"])
                await self.wait(2, 4)

            # Done
            elapsed = time.time() - state["stats"]["start_time"]
            log("\n" + "━"*55)
            log("✅  COMPLETE")
            log(f"⏱️   Time     : {elapsed:.0f}s  ({elapsed/60:.1f} min)")
            log(f"🏬  Malls     : {state['stats']['extracted']}")
            log(f"🏙️   Cities    : {len(state['cities_done'])}")
            rated = sum(1 for r in state["results"] if r.get("Rating","N/A")!="N/A")
            timed = sum(1 for r in state["results"] if r.get("Timing","N/A")!="N/A")
            parked= sum(1 for r in state["results"] if r.get("Parking","N/A")!="N/A")
            log(f"⭐  With Rating : {rated}")
            log(f"🕐  With Timing : {timed}")
            log(f"🅿️   With Parking: {parked}")
            log(f"💾  Saved to    : {SAVE_FILE}")
            log("━"*55)

            save_malls(state["results"], processed, state["cities_done"])
            export_df = pd.DataFrame(state["results"])

        except Exception as e:
            log(f"FATAL: {str(e)}")
        finally:
            await self.shutdown()
            state["running"]      = False
            state["current_city"] = ""

    def stop(self): state["stopped"] = True


def run_scraper(cities, fresh):
    asyncio.run(MallScraper().run(cities, fresh))


# ── FLASK ROUTES ──────────────────────────────────────────────────────────────
@app.route("/")
def index():
    prior, _, cities_done, saved_at = load_malls()
    return render_template_string(HTML,
        cities=PAKISTAN_CITIES,
        lan_ip=LAN_IP,
        saved_count=len(prior),
        saved_at=saved_at or "",
        cities_done=cities_done)

@app.route("/check_save")
def check_save():
    prior, _, cities_done, saved_at = load_malls()
    return jsonify({"count":len(prior),"cities_done":cities_done,"saved_at":saved_at or ""})

@app.route("/start", methods=["POST"])
def start():
    if state["running"]: return jsonify({"ok":False,"msg":"Already running"})
    d      = request.json
    cities = d.get("cities", PAKISTAN_CITIES)
    fresh  = d.get("fresh", False)
    threading.Thread(target=run_scraper, args=(cities, fresh), daemon=True).start()
    return jsonify({"ok":True})

@app.route("/stop", methods=["POST"])
def stop_route():
    state["stopped"] = True
    return jsonify({"ok":True})

@app.route("/status")
def status():
    s      = state["stats"]
    res    = state["results"]
    elapsed = int(time.time()-s["start_time"]) if s["start_time"] else 0
    return jsonify({
        "running":      state["running"],
        "current_city": state["current_city"],
        "cities_done":  len(state["cities_done"]),
        "cities_total": state["cities_total"],
        "extracted":    s["extracted"],
        "failed":       s["failed"],
        "elapsed":      elapsed,
        "with_rating":  sum(1 for r in res if r.get("Rating","N/A")!="N/A"),
        "with_timing":  sum(1 for r in res if r.get("Timing","N/A")!="N/A"),
        "with_parking": sum(1 for r in res if r.get("Parking","N/A")!="N/A"),
    })

@app.route("/logs")
def stream_logs():
    def gen():
        while True:
            try:    yield f"data: {json.dumps(log_q.get(timeout=30))}\n\n"
            except queue.Empty: yield "data: ping\n\n"
    return Response(gen(), mimetype="text/event-stream",
                    headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})

@app.route("/results")
def results():
    city  = request.args.get("city","")
    rated = request.args.get("rated")=="1"
    timed = request.args.get("timed")=="1"
    r = state["results"]
    if city:  r = [x for x in r if x.get("City","").lower()==city.lower()]
    if rated: r = [x for x in r if x.get("Rating","N/A")!="N/A"]
    if timed: r = [x for x in r if x.get("Timing","N/A")!="N/A"]
    return jsonify(r)

@app.route("/image/<path:name>")
def get_image(name):
    return jsonify({"img": images_store.get(name,"")})

@app.route("/export")
def export():
    global export_df
    # Also load from save file if export_df is empty
    if export_df is None or export_df.empty:
        prior, _, _, _ = load_malls()
        if prior: export_df = pd.DataFrame(prior)
        else: return "No data",400

    fmt  = request.args.get("fmt","csv")
    ts   = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = f"/tmp/pk_malls_{ts}.{'xlsx' if fmt=='xlsx' else 'csv'}"

    col_order = ["Mall_Name","City","Location","Address","Phone","Website",
                 "Rating","Reviews","Floors","Parking","Timing","Description",
                 "Verified","Latitude","Longitude","Has_Image","Maps_URL"]
    existing = [c for c in col_order if c in export_df.columns]
    out_df   = export_df[existing].copy()

    if fmt != "xlsx":
        out_df.to_csv(path, index=False, encoding="utf-8-sig")
        return send_file(path, mimetype="text/csv", as_attachment=True,
                         download_name=f"pk_malls_{ts}.csv")

    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook(); ws = wb.active; ws.title = "Pakistan Malls"
    hdr_fill  = PatternFill("solid", fgColor="1B4F72")
    hdr_font  = Font(name="Calibri", bold=True, color="FFFFFF", size=11)
    hdr_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
    c_align   = Alignment(vertical="top", wrap_text=True)
    thin      = Side(border_style="thin", color="CCDDEE")
    border    = Border(left=thin, right=thin, top=thin, bottom=thin)
    alt_fill  = PatternFill("solid", fgColor="EAF4FB")

    ws.row_dimensions[1].height = 30
    for ci, h in enumerate(existing, 1):
        cell = ws.cell(row=1, column=ci, value=h)
        cell.font=hdr_font; cell.fill=hdr_fill
        cell.alignment=hdr_align; cell.border=border

    for ri, (_, row) in enumerate(out_df.iterrows(), 2):
        ws.row_dimensions[ri].height = 55
        fill = alt_fill if ri % 2 == 0 else None
        for ci, col in enumerate(existing, 1):
            val  = row.get(col,"")
            cell = ws.cell(row=ri, column=ci, value="" if val=="N/A" else str(val))
            cell.alignment = c_align; cell.border = border
            if fill: cell.fill = fill
            if col == "Mall_Name": cell.font = Font(bold=True, color="1B4F72")
            elif col == "Rating" and val and val!="N/A": cell.font = Font(color="E67E22",bold=True)
            elif col == "City": cell.font = Font(color="1A5276")

    col_widths = {"Mall_Name":28,"City":12,"Location":30,"Address":32,"Phone":16,
                  "Website":28,"Rating":8,"Reviews":10,"Floors":20,"Parking":28,
                  "Timing":30,"Description":40,"Verified":9,"Latitude":13,
                  "Longitude":13,"Has_Image":10,"Maps_URL":30}
    for ci, col in enumerate(existing, 1):
        ws.column_dimensions[get_column_letter(ci)].width = col_widths.get(col,15)
    ws.freeze_panes = "A2"

    # Summary sheet
    ws2 = wb.create_sheet("Summary")
    ws2["A1"] = "Pakistan Malls — Scrape Summary"
    ws2["A1"].font = Font(bold=True, size=14, color="1B4F72")
    for i,(k,v) in enumerate([
        ("Export Date",    datetime.now().strftime("%Y-%m-%d %H:%M")),
        ("Total Malls",    len(out_df)),
        ("Cities Covered", out_df["City"].nunique() if "City" in out_df else 0),
        ("With Rating",    int((out_df["Rating"]!="N/A").sum()) if "Rating" in out_df else 0),
        ("With Timing",    int((out_df["Timing"]!="N/A").sum()) if "Timing" in out_df else 0),
        ("With Parking",   int((out_df["Parking"]!="N/A").sum()) if "Parking" in out_df else 0),
        ("With Phone",     int((out_df["Phone"]!="N/A").sum()) if "Phone" in out_df else 0),
        ("With Website",   int((out_df["Website"]!="N/A").sum()) if "Website" in out_df else 0),
    ], 3):
        ws2[f"A{i}"]=k; ws2[f"A{i}"].font=Font(bold=True); ws2[f"B{i}"]=v
    ws2.column_dimensions["A"].width=24; ws2.column_dimensions["B"].width=20

    # City breakdown
    ws2["A12"] = "Malls by City"; ws2["A12"].font=Font(bold=True,size=12,color="1B4F72")
    if "City" in out_df:
        city_counts = out_df["City"].value_counts()
        for i,(city,cnt) in enumerate(city_counts.items(),13):
            ws2[f"A{i}"]=city; ws2[f"B{i}"]=int(cnt)

    wb.save(path)
    return send_file(path,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True, download_name=f"pk_malls_{ts}.xlsx")


# ── HTML ──────────────────────────────────────────────────────────────────────
HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Pakistan Mall Scraper</title>
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;600&display=swap');
:root{
  --bg:#f0f4f8;
  --white:#ffffff;
  --p1:#f8fafc;
  --p2:#eef2f7;
  --p3:#e2eaf4;
  --bd:#cdd8e8;
  --bd2:#b8c8dc;
  --blue:#1a6fc4;
  --blue2:#1558a0;
  --blue3:#dbeafe;
  --teal:#0891b2;
  --green:#16a34a;
  --green2:#dcfce7;
  --yellow:#d97706;
  --yellow2:#fef9c3;
  --red:#dc2626;
  --red2:#fee2e2;
  --purple:#7c3aed;
  --t1:#0f172a;
  --t2:#334155;
  --t3:#64748b;
  --t4:#94a3b8;
  --f:'Inter',sans-serif;
  --m:'JetBrains Mono',monospace;
  --rad:10px;
  --shadow:0 1px 3px rgba(0,0,0,.08),0 1px 2px rgba(0,0,0,.06);
  --shadow-md:0 4px 6px -1px rgba(0,0,0,.1),0 2px 4px -1px rgba(0,0,0,.06);
}
*{box-sizing:border-box;margin:0;padding:0;}
html,body{height:100%;overflow:hidden;}
body{background:var(--bg);color:var(--t1);font-family:var(--f);
     display:flex;flex-direction:column;font-size:13px;}
::-webkit-scrollbar{width:5px;height:5px;}
::-webkit-scrollbar-track{background:var(--p2);}
::-webkit-scrollbar-thumb{background:var(--bd2);border-radius:3px;}
::-webkit-scrollbar-thumb:hover{background:#93a8c0;}

/* TOPBAR */
.topbar{
  display:flex;align-items:center;gap:14px;
  padding:11px 22px;
  background:var(--white);
  border-bottom:1px solid var(--bd);
  box-shadow:var(--shadow);
  flex-shrink:0;
  z-index:10;
}
.brand{display:flex;align-items:center;gap:10px;}
.brand-icon{
  width:36px;height:36px;
  background:linear-gradient(135deg,var(--blue),var(--teal));
  border-radius:8px;
  display:flex;align-items:center;justify-content:center;
  font-size:1.1rem;box-shadow:var(--shadow);
}
.brand-text h1{font-size:1.05rem;font-weight:700;color:var(--blue2);letter-spacing:.3px;}
.brand-text p{font-size:.66rem;color:var(--t3);margin-top:1px;}
.topbar-kpis{margin-left:auto;display:flex;gap:8px;flex-wrap:wrap;}
.kpi{
  display:flex;align-items:center;gap:6px;
  background:var(--p1);border:1px solid var(--bd);
  border-radius:20px;padding:4px 13px;
  font-family:var(--m);font-size:.7rem;
}
.kpi-v{font-weight:700;color:var(--blue);}
.kpi-l{color:var(--t3);}
.lan-pill{
  background:var(--blue3);border:1px solid #bfdbfe;
  border-radius:20px;padding:4px 13px;
  font-family:var(--m);font-size:.7rem;color:var(--blue2);
}

/* LAYOUT */
.body{display:flex;flex:1;overflow:hidden;}

/* SIDEBAR */
.sidebar{
  width:300px;flex-shrink:0;
  background:var(--white);border-right:1px solid var(--bd);
  overflow-y:auto;padding:16px 14px;
  display:flex;flex-direction:column;gap:12px;
  box-shadow:2px 0 4px rgba(0,0,0,.04);
}

.section{display:flex;flex-direction:column;gap:5px;}
.sec-lbl{
  font-size:.62rem;font-weight:700;color:var(--t3);
  letter-spacing:1.2px;text-transform:uppercase;
}
.sec-card{
  background:var(--p1);border:1px solid var(--bd);
  border-radius:var(--rad);padding:10px 12px;
  display:flex;flex-direction:column;gap:6px;
}

/* city checkboxes */
.city-grid{
  display:grid;grid-template-columns:1fr 1fr;gap:3px;
  max-height:190px;overflow-y:auto;padding-right:2px;
}
.city-cb{
  display:flex;align-items:center;gap:5px;
  padding:3px 5px;border-radius:4px;cursor:pointer;
  font-size:.73rem;color:var(--t2);transition:background .12s;
}
.city-cb:hover{background:var(--p2);}
.city-cb input{accent-color:var(--blue);width:12px;height:12px;}
.city-cb label{cursor:pointer;}
.sel-row{display:flex;gap:5px;margin-bottom:3px;}
.sel-btn{
  font-size:.68rem;padding:3px 9px;
  background:var(--p2);border:1px solid var(--bd);
  border-radius:4px;cursor:pointer;color:var(--t2);
  transition:all .12s;
}
.sel-btn:hover{background:var(--blue3);border-color:#bfdbfe;color:var(--blue);}

/* resume banner */
.resume-card{
  background:#fffbeb;border:1px solid #fcd34d;
  border-radius:var(--rad);padding:10px 12px;
  font-size:.76rem;color:#92400e;display:none;
}
.resume-card strong{display:block;margin-bottom:4px;color:#78350f;}
.resume-btns{display:flex;gap:5px;margin-top:7px;}
.resume-btns button{
  flex:1;padding:6px;border-radius:6px;font-size:.73rem;
  font-weight:700;cursor:pointer;transition:all .15s;
  font-family:var(--f);
}
.btn-resume{background:#fef3c7;border:1px solid #fbbf24;color:#92400e;}
.btn-resume:hover{background:#fbbf24;color:#fff;}
.btn-fresh{background:var(--p1);border:1px solid var(--bd);color:var(--t3);}
.btn-fresh:hover{background:var(--red2);border-color:var(--red);color:var(--red);}

/* toggles */
.tog{
  display:flex;align-items:center;justify-content:space-between;
  padding:7px 9px;background:var(--p1);border:1px solid var(--bd);
  border-radius:7px;cursor:pointer;transition:border-color .12s;
}
.tog:hover{border-color:var(--bd2);}
.tog-lbl{font-size:.77rem;color:var(--t2);}
.sw{position:relative;width:34px;height:18px;flex-shrink:0;}
.sw input{opacity:0;width:0;height:0;}
.sw-t{position:absolute;inset:0;background:var(--bd);border-radius:9px;transition:.18s;}
.sw-t:before{content:"";position:absolute;width:12px;height:12px;
             left:3px;top:3px;background:white;border-radius:50%;transition:.18s;
             box-shadow:0 1px 3px rgba(0,0,0,.2);}
input:checked+.sw-t{background:var(--blue);}
input:checked+.sw-t:before{transform:translateX(16px);}

/* filter row */
.f-row{
  display:flex;align-items:center;gap:7px;padding:5px 9px;
  background:var(--p1);border:1px solid var(--bd);border-radius:6px;
  cursor:pointer;font-size:.76rem;transition:border-color .12s;
}
.f-row:hover{border-color:var(--bd2);}
.f-row input{accent-color:var(--blue);width:13px;height:13px;}
.f-row label{cursor:pointer;color:var(--t2);}

/* action buttons */
.btn-start{
  width:100%;padding:11px;
  background:linear-gradient(135deg,var(--blue),var(--teal));
  color:white;border:none;border-radius:8px;
  font-family:var(--f);font-size:.88rem;font-weight:700;
  letter-spacing:.8px;cursor:pointer;transition:all .18s;
  box-shadow:0 2px 8px rgba(26,111,196,.3);
}
.btn-start:hover{box-shadow:0 4px 14px rgba(26,111,196,.4);transform:translateY(-1px);}
.btn-start:disabled{opacity:.4;cursor:not-allowed;transform:none;box-shadow:none;}
.btn-stop{
  width:100%;padding:8px;background:var(--white);
  border:1px solid var(--red);color:var(--red);border-radius:7px;
  font-family:var(--f);font-size:.8rem;font-weight:700;
  cursor:pointer;transition:all .15s;
}
.btn-stop:hover{background:var(--red);color:white;}
.btn-stop:disabled{opacity:.3;cursor:not-allowed;}

/* export */
.exp-row{display:flex;gap:5px;}
.exp-sel{
  flex-shrink:0;background:var(--p1);border:1px solid var(--bd);
  border-radius:6px;color:var(--t1);font-family:var(--f);
  font-size:.78rem;padding:7px 10px;outline:none;width:80px;
}
.btn-exp{
  flex:1;padding:8px;
  background:linear-gradient(135deg,#0891b2,#0e7490);
  color:white;border:none;border-radius:6px;
  font-family:var(--f);font-size:.78rem;font-weight:700;
  cursor:pointer;transition:all .15s;
}
.btn-exp:hover{opacity:.9;}
.btn-exp:disabled{opacity:.3;cursor:not-allowed;}

/* CONTENT */
.content{flex:1;display:flex;flex-direction:column;overflow:hidden;}

/* progress bar */
.prog-wrap{
  flex-shrink:0;padding:10px 18px;
  background:var(--white);border-bottom:1px solid var(--bd);
  box-shadow:var(--shadow);
}
.prog-track{
  height:6px;background:var(--p2);border-radius:3px;
  overflow:hidden;margin-bottom:9px;
}
.prog-fill{
  height:100%;
  background:linear-gradient(90deg,var(--blue),var(--teal));
  border-radius:3px;width:0%;transition:width .5s;
}
.stat-strip{display:flex;gap:12px;align-items:center;flex-wrap:wrap;}
.st{
  display:flex;align-items:center;gap:4px;
  font-family:var(--m);font-size:.68rem;color:var(--t3);
}
.st .v{font-weight:700;}
.city-progress{
  margin-left:auto;font-size:.68rem;font-family:var(--m);
  color:var(--t3);display:flex;align-items:center;gap:6px;
}
.running-pill{
  display:none;align-items:center;gap:5px;
  background:var(--blue3);border:1px solid #bfdbfe;
  color:var(--blue2);border-radius:14px;padding:2px 10px;
  font-size:.66rem;font-weight:700;
  animation:pulse 1.4s ease-in-out infinite;
}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.5}}
.rdot{width:5px;height:5px;background:var(--blue);border-radius:50%;}

/* tabs */
.tab-bar{
  display:flex;background:var(--white);
  border-bottom:1px solid var(--bd);flex-shrink:0;
}
.tab{
  padding:9px 18px;font-size:.74rem;font-weight:600;
  color:var(--t3);cursor:pointer;letter-spacing:.5px;
  border-bottom:2px solid transparent;transition:all .15s;
}
.tab.on{color:var(--blue);border-bottom-color:var(--blue);}
.tab:hover:not(.on){color:var(--t2);}

/* panes */
.pane{display:none;flex-direction:column;overflow:hidden;flex:1;}
.pane.on{display:flex;}

/* log */
#log-wrap{flex:1;position:relative;overflow:hidden;}
#log{
  position:absolute;inset:0;
  font-family:var(--m);font-size:.71rem;line-height:1.85;
  padding:12px 16px;overflow-y:auto;
  color:var(--t3);white-space:pre-wrap;word-break:break-all;
  background:var(--p1);
}
.l-ok{color:#16a34a;} .l-err{color:#dc2626;}
.l-info{color:#0891b2;} .l-warn{color:#d97706;}
.l-head{color:#1a6fc4;font-weight:600;} .l-save{color:#7c3aed;}

/* cards */
#cards-ctrl{
  flex-shrink:0;padding:8px 14px;
  background:var(--white);border-bottom:1px solid var(--bd);
  display:flex;align-items:center;gap:10px;flex-wrap:wrap;
}
#cards-ctrl span{font-size:.72rem;color:var(--t3);font-family:var(--m);}
#cards-wrap{
  flex:1;overflow-y:auto;padding:12px;
  display:grid;
  grid-template-columns:repeat(auto-fill,minmax(300px,1fr));
  gap:10px;align-content:start;
  background:var(--bg);
}

/* card */
.card{
  background:var(--white);border:1px solid var(--bd);
  border-radius:var(--rad);overflow:hidden;
  display:flex;flex-direction:column;
  box-shadow:var(--shadow);transition:box-shadow .15s,transform .15s;
}
.card:hover{box-shadow:var(--shadow-md);transform:translateY(-2px);}
.card-img{
  height:130px;background:linear-gradient(135deg,var(--p2),var(--p3));
  position:relative;overflow:hidden;
  display:flex;align-items:center;justify-content:center;
}
.card-img img{width:100%;height:100%;object-fit:cover;}
.card-img .no-img{font-size:.75rem;color:var(--t4);font-family:var(--m);}
.card-city{
  position:absolute;top:8px;left:8px;
  background:rgba(26,111,196,.9);color:white;
  border-radius:5px;padding:2px 8px;
  font-size:.65rem;font-weight:700;letter-spacing:.5px;
}
.card-rating{
  position:absolute;top:8px;right:8px;
  background:rgba(255,255,255,.95);
  border-radius:5px;padding:2px 8px;
  font-size:.7rem;font-weight:700;color:var(--yellow);
  box-shadow:var(--shadow);
}
.card-body{padding:12px 14px;flex:1;display:flex;flex-direction:column;gap:6px;}
.card-name{
  font-weight:700;font-size:.92rem;color:var(--blue2);
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis;
}
.card-row{display:flex;align-items:flex-start;gap:6px;font-size:.72rem;color:var(--t2);}
.c-ico{font-size:.8rem;flex-shrink:0;width:16px;text-align:center;}
.card-row a{color:var(--blue);text-decoration:none;overflow:hidden;
            text-overflow:ellipsis;white-space:nowrap;flex:1;}
.card-row a:hover{text-decoration:underline;}
.card-row .val{flex:1;overflow:hidden;text-overflow:ellipsis;
               display:-webkit-box;-webkit-line-clamp:2;
               -webkit-box-orient:vertical;}
/* info tags */
.info-tags{display:flex;gap:4px;flex-wrap:wrap;margin-top:2px;}
.tag{
  font-size:.62rem;padding:2px 8px;border-radius:4px;
  font-weight:600;border:1px solid;
}
.tag-blue{color:var(--blue);border-color:#bfdbfe;background:var(--blue3);}
.tag-green{color:var(--green);border-color:#bbf7d0;background:var(--green2);}
.tag-yellow{color:var(--yellow);border-color:#fde68a;background:var(--yellow2);}
.tag-purple{color:var(--purple);border-color:#ddd6fe;background:#f5f3ff;}
.card-foot{
  padding:8px 14px;border-top:1px solid var(--bd);
  background:var(--p1);
  display:flex;justify-content:space-between;align-items:center;
}
.card-maps{font-size:.67rem;color:var(--blue);text-decoration:none;font-weight:600;}
.card-maps:hover{text-decoration:underline;}
.card-verified{font-size:.62rem;color:var(--green);font-weight:700;}
.card-reviews{font-size:.65rem;color:var(--t4);}

/* desc box */
.card-desc{
  font-size:.69rem;color:var(--t3);
  background:var(--p1);border-radius:5px;padding:5px 7px;
  border-left:2px solid var(--bd2);
  display:-webkit-box;-webkit-line-clamp:2;
  -webkit-box-orient:vertical;overflow:hidden;
  line-height:1.5;
}

.empty-state{
  display:flex;flex-direction:column;align-items:center;
  justify-content:center;flex:1;gap:10px;
  color:var(--t3);font-family:var(--m);font-size:.82rem;
}
.empty-state .ei{font-size:2.5rem;}

/* filter chip */
.fchip{
  background:var(--p1);border:1px solid var(--bd);color:var(--t3);
  border-radius:5px;padding:3px 9px;font-size:.68rem;font-family:var(--m);
  cursor:pointer;transition:all .12s;
}
.fchip:hover{border-color:var(--blue);color:var(--blue);}

/* city filter dropdown */
.city-filter-sel{
  background:var(--p1);border:1px solid var(--bd);
  border-radius:6px;color:var(--t1);font-family:var(--f);
  font-size:.76rem;padding:5px 9px;outline:none;
}
.city-filter-sel:focus{border-color:var(--blue);}

/* statusbar */
.sbar{
  flex-shrink:0;padding:4px 16px;
  background:var(--white);border-top:1px solid var(--bd);
  display:flex;justify-content:space-between;
  font-family:var(--m);font-size:.64rem;color:var(--t4);
}
</style>
</head>
<body>

<!-- TOP BAR -->
<div class="topbar">
  <div class="brand">
    <div class="brand-icon">🏬</div>
    <div class="brand-text">
      <h1>PAKISTAN MALL SCRAPER</h1>
      <p>Scrapes malls &amp; plazas across all major cities · Google Maps</p>
    </div>
  </div>
  <div class="topbar-kpis">
    <div class="kpi"><span class="kpi-v" id="k-ext">0</span><span class="kpi-l">malls found</span></div>
    <div class="kpi"><span class="kpi-v" id="k-city">0</span><span class="kpi-l">cities done</span></div>
    <div class="kpi"><span class="kpi-v" id="k-rated">0</span><span class="kpi-l">rated</span></div>
    <div class="kpi"><span class="kpi-v" id="k-timed">0</span><span class="kpi-l">with timing</span></div>
    <div class="kpi"><span class="kpi-v" id="k-parked">0</span><span class="kpi-l">with parking</span></div>
    <div class="lan-pill">📡 Team: http://{{ lan_ip }}:5001</div>
  </div>
</div>

<div class="body">

<!-- SIDEBAR -->
<div class="sidebar">

  <div class="section">
    <div class="sec-lbl">Cities to Scrape</div>
    <div class="sec-card">
      <div class="sel-row">
        <button class="sel-btn" onclick="selAll()">✓ All</button>
        <button class="sel-btn" onclick="selNone()">✗ None</button>
        <button class="sel-btn" onclick="selMajor()">★ Major 5</button>
      </div>
      <div class="city-grid" id="city-grid">
        {% for c in cities %}
        <div class="city-cb">
          <input type="checkbox" id="c-{{loop.index}}" value="{{c}}" checked>
          <label for="c-{{loop.index}}">{{c}}</label>
        </div>
        {% endfor %}
      </div>
    </div>
  </div>

  <!-- Resume banner -->
  <div class="resume-card" id="resume-card">
    <strong>💾 Saved data found!</strong>
    <span id="resume-info"></span>
    <div class="resume-btns">
      <button class="btn-resume" onclick="doStart(false)">▶ Resume scraping</button>
      <button class="btn-fresh"  onclick="doStart(true)">🗑 Start fresh</button>
    </div>
  </div>

  <div class="section">
    <div class="sec-lbl">Filters (result view)</div>
    <div class="f-row" onclick="tog('f-rated')">
      <input type="checkbox" id="f-rated" onchange="reloadCards()">
      <label for="f-rated">⭐ Has rating</label>
    </div>
    <div class="f-row" onclick="tog('f-timed')">
      <input type="checkbox" id="f-timed" onchange="reloadCards()">
      <label for="f-timed">🕐 Has timing info</label>
    </div>
  </div>

  <button class="btn-start" id="btn-start" onclick="checkAndStart()">
    🏬 START MALL SCAN
  </button>
  <button class="btn-stop" id="btn-stop" onclick="stopScrape()" disabled>
    ■ STOP
  </button>

  <div class="section">
    <div class="sec-lbl">Export Data</div>
    <div class="exp-row">
      <select class="exp-sel" id="exp-fmt">
        <option value="csv">CSV</option>
        <option value="xlsx">Excel</option>
      </select>
      <button class="btn-exp" id="btn-exp" onclick="doExport()" disabled>
        ⬇ Export
      </button>
    </div>
  </div>

  <!-- Saved info -->
  <div class="sec-card" id="save-info" style="display:none">
    <div style="font-size:.72rem;color:var(--t2);font-weight:600">💾 Saved Progress</div>
    <div id="save-detail" style="font-size:.68rem;color:var(--t3);margin-top:3px;font-family:var(--m)"></div>
  </div>

</div><!-- /sidebar -->

<!-- CONTENT -->
<div class="content">

  <!-- Progress -->
  <div class="prog-wrap">
    <div class="prog-track"><div class="prog-fill" id="prog"></div></div>
    <div class="stat-strip">
      <div class="st">🏬 <span class="v" id="s-ext" style="color:var(--blue)">0</span> malls</div>
      <div class="st">❌ <span class="v" id="s-fail" style="color:var(--red)">0</span> failed</div>
      <div class="st">⭐ <span class="v" id="s-rated" style="color:var(--yellow)">0</span> rated</div>
      <div class="st">🕐 <span class="v" id="s-timed" style="color:var(--teal)">0</span> timed</div>
      <div class="st">🅿️ <span class="v" id="s-parked" style="color:var(--green)">0</span> parking</div>
      <div class="st">⏱ <span class="v" id="s-time"  style="color:var(--t3)">00:00</span></div>
      <div class="running-pill" id="rbadge"><div class="rdot"></div>SCANNING</div>
      <div class="city-progress" id="city-progress"></div>
    </div>
  </div>

  <!-- Tabs -->
  <div class="tab-bar">
    <div class="tab on"  onclick="swTab('log')">📋 LIVE LOG</div>
    <div class="tab"     onclick="swTab('cards')">🏬 MALL CARDS</div>
  </div>

  <!-- Log pane -->
  <div class="pane on" id="pane-log">
    <div id="log-wrap"><div id="log"></div></div>
  </div>

  <!-- Cards pane -->
  <div class="pane" id="pane-cards">
    <div id="cards-ctrl">
      <span id="c-cnt">0 malls</span>
      <select class="city-filter-sel" id="city-filter" onchange="reloadCards()">
        <option value="">All Cities</option>
        {% for c in cities %}
        <option value="{{c}}">{{c}}</option>
        {% endfor %}
      </select>
      <button class="fchip" onclick="reloadCards()">↻ Refresh</button>
    </div>
    <div id="cards-wrap">
      <div class="empty-state">
        <span class="ei">🏬</span>
        <div>Press START to scan malls across Pakistan</div>
        <div style="font-size:.72rem;color:var(--t4)">Data: Name · City · Location · Floors · Parking · Timing · Description</div>
      </div>
    </div>
  </div>

</div><!-- /content -->
</div><!-- /body -->

<div class="sbar">
  <span id="sb">Ready — select cities and press START MALL SCAN</span>
  <span>Pakistan Mall Scraper &bull; {{ lan_ip }}:5001</span>
</div>

<script>
// ── City selection ─────────────────────────────────────────────
const ALL_CITIES = {{ cities | tojson }};
const MAJOR = ["Karachi","Lahore","Islamabad","Rawalpindi","Faisalabad"];

function selAll(){ ALL_CITIES.forEach((_,i)=>cb(i+1,true)); }
function selNone(){ ALL_CITIES.forEach((_,i)=>cb(i+1,false)); }
function selMajor(){
  selNone();
  ALL_CITIES.forEach((c,i)=>{ if(MAJOR.includes(c)) cb(i+1,true); });
}
function cb(i,v){ const el=document.getElementById(`c-${i}`); if(el) el.checked=v; }
function getSelectedCities(){
  return ALL_CITIES.filter((_,i)=>document.getElementById(`c-${i+1}`)?.checked);
}

// ── Filters ────────────────────────────────────────────────────
function tog(id){ const c=document.getElementById(id); c.checked=!c.checked; reloadCards(); }

// ── Tabs ───────────────────────────────────────────────────────
function swTab(t){
  ['log','cards'].forEach(n=>document.getElementById(`pane-${n}`).classList.toggle('on',n===t));
  document.querySelectorAll('.tab').forEach((el,i)=>
    el.classList.toggle('on',(i===0&&t==='log')||(i===1&&t==='cards')));
  if(t==='cards') reloadCards();
}

// ── Resume check ───────────────────────────────────────────────
function checkSave(){
  fetch('/check_save').then(r=>r.json()).then(d=>{
    const card   = document.getElementById('resume-card');
    const info   = document.getElementById('resume-info');
    const si     = document.getElementById('save-info');
    const sd     = document.getElementById('save-detail');
    if(d.count > 0){
      info.textContent = `${d.count} malls saved · ${d.cities_done.length} cities done · ${d.saved_at.slice(0,16)}`;
      card.style.display = 'block';
      si.style.display   = 'block';
      sd.textContent = `${d.count} malls from ${d.cities_done.join(', ').slice(0,60)}`;
      document.getElementById('btn-exp').disabled = false;
    } else {
      card.style.display = 'none';
      si.style.display   = 'none';
    }
  });
}

// ── Log ────────────────────────────────────────────────────────
const logEl = document.getElementById('log');
function addLog(msg){
  if(msg==='ping') return;
  const d = document.createElement('div');
  if(/✅|COMPLETE|found in/.test(msg))          d.className='l-ok';
  else if(/ERR|FATAL|Failed/.test(msg))          d.className='l-err';
  else if(/📞|🕐|🏢|🅿|Website/.test(msg))     d.className='l-info';
  else if(/━|MALL SCRAPER|RESUMING/.test(msg))   d.className='l-head';
  else if(/Scrolling|Skip/.test(msg))            d.className='l-warn';
  else if(/💾|saved|Saved/.test(msg))            d.className='l-save';
  d.textContent=msg; logEl.appendChild(d); logEl.scrollTop=logEl.scrollHeight;
}
let sse=null;
function startSSE(){
  if(sse) sse.close();
  sse=new EventSource('/logs');
  sse.onmessage=e=>addLog(e.data);
}

// ── Status ─────────────────────────────────────────────────────
const fmt=s=>String(Math.floor(s/60)).padStart(2,'0')+':'+String(s%60).padStart(2,'0');
let maxCities=30, pollT=null;

function pollStatus(){
  fetch('/status').then(r=>r.json()).then(d=>{
    const m={
      's-ext':d.extracted,'s-fail':d.failed,'s-rated':d.with_rating,
      's-timed':d.with_timing,'s-parked':d.with_parking,
      's-time':fmt(d.elapsed),
      'k-ext':d.extracted,'k-city':d.cities_done,
      'k-rated':d.with_rating,'k-timed':d.with_timing,'k-parked':d.with_parking,
    };
    for(const [id,v] of Object.entries(m)){
      const el=document.getElementById(id); if(el) el.textContent=v;
    }
    document.getElementById('prog').style.width =
      Math.min(maxCities>0?d.cities_done/maxCities:0,1)*100+'%';
    document.getElementById('rbadge').style.display = d.running?'flex':'none';
    document.getElementById('btn-start').disabled = d.running;
    document.getElementById('btn-stop').disabled  = !d.running;
    const cp = document.getElementById('city-progress');
    if(d.running && d.current_city)
      cp.textContent = `📍 Scanning: ${d.current_city}`;
    else cp.textContent = '';
    if(!d.running && d.extracted>0) document.getElementById('btn-exp').disabled=false;
    if(!d.running && pollT){
      clearInterval(pollT); pollT=null;
      document.getElementById('sb').textContent =
        `Done — ${d.extracted} malls found in ${d.cities_done} cities`;
      document.getElementById('prog').style.width='100%';
      checkSave();
    }
  }).catch(()=>{});
}

// ── Cards ──────────────────────────────────────────────────────
function makeCard(r){
  const hasImg = r.Has_Image==='Yes';
  const tags = [];
  if(r.Rating!='N/A')  tags.push(`<span class="tag tag-yellow">⭐ ${r.Rating}</span>`);
  if(r.Floors!='N/A')  tags.push(`<span class="tag tag-blue">🏢 ${r.Floors.slice(0,30)}</span>`);
  if(r.Parking!='N/A') tags.push(`<span class="tag tag-green">🅿️ Parking</span>`);
  if(r.Verified==='Yes') tags.push(`<span class="tag tag-purple">✓ Verified</span>`);

  const imgHtml = hasImg
    ? `<img src="data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7"
            class="lazy" data-name="${r.Mall_Name.replace(/"/g,'&quot;')}">`
    : `<div class="no-img">🏬 No image</div>`;

  return `<div class="card">
  <div class="card-img">
    ${imgHtml}
    <div class="card-city">${r.City||''}</div>
    ${r.Rating!='N/A'?`<div class="card-rating">⭐ ${r.Rating}</div>`:''}
  </div>
  <div class="card-body">
    <div class="card-name" title="${r.Mall_Name}">${r.Mall_Name}</div>
    ${r.Address!='N/A'?`
    <div class="card-row">
      <span class="c-ico">📍</span>
      <span class="val">${r.Address.slice(0,80)}</span>
    </div>`:''}
    ${r.Timing!='N/A'?`
    <div class="card-row">
      <span class="c-ico">🕐</span>
      <span class="val">${r.Timing.slice(0,80)}</span>
    </div>`:''}
    ${r.Floors!='N/A'?`
    <div class="card-row">
      <span class="c-ico">🏢</span>
      <span class="val">${r.Floors.slice(0,70)}</span>
    </div>`:''}
    ${r.Parking!='N/A'?`
    <div class="card-row">
      <span class="c-ico">🅿️</span>
      <span class="val">${r.Parking.slice(0,80)}</span>
    </div>`:''}
    ${r.Phone!='N/A'?`
    <div class="card-row">
      <span class="c-ico">📞</span>
      <span class="val">${r.Phone}</span>
    </div>`:''}
    ${r.Website!='N/A'?`
    <div class="card-row">
      <span class="c-ico">🌐</span>
      <a href="${r.Website}" target="_blank">${r.Website.replace(/https?:\/\//,'').slice(0,36)}</a>
    </div>`:''}
    ${r.Description!='N/A'?`<div class="card-desc">${r.Description.slice(0,180)}</div>`:''}
    ${tags.length?`<div class="info-tags">${tags.join('')}</div>`:''}
  </div>
  <div class="card-foot">
    <span class="card-reviews">${r.Reviews!='N/A'?r.Reviews+' reviews':''}</span>
    ${r.Verified==='Yes'?'<span class="card-verified">✓ Verified</span>':''}
    <a class="card-maps" href="${r.Maps_URL}" target="_blank">View on Maps ↗</a>
  </div>
</div>`;
}

function reloadCards(){
  const city  = document.getElementById('city-filter').value;
  const rated = document.getElementById('f-rated').checked?'1':'0';
  const timed = document.getElementById('f-timed').checked?'1':'0';
  fetch(`/results?city=${encodeURIComponent(city)}&rated=${rated}&timed=${timed}`)
    .then(r=>r.json()).then(rows=>{
      document.getElementById('c-cnt').textContent = rows.length+' malls';
      const wrap=document.getElementById('cards-wrap');
      if(!rows.length){
        wrap.innerHTML='<div class="empty-state"><span class="ei">🔍</span><div>No malls match current filters</div></div>';
        return;
      }
      wrap.innerHTML = rows.map(makeCard).join('');
      wrap.querySelectorAll('.lazy').forEach(img=>{
        const name=img.dataset.name;
        fetch(`/image/${encodeURIComponent(name)}`)
          .then(r=>r.json()).then(d=>{ if(d.img) img.src=d.img; }).catch(()=>{});
      });
    });
}

// ── Start / Stop ───────────────────────────────────────────────
function checkAndStart(){
  fetch('/check_save').then(r=>r.json()).then(d=>{
    if(d.count>0){
      const info=document.getElementById('resume-info');
      info.textContent=`${d.count} malls saved · ${d.saved_at.slice(0,16)}`;
      document.getElementById('resume-card').style.display='block';
    } else { doStart(false); }
  });
}

function doStart(fresh){
  document.getElementById('resume-card').style.display='none';
  const cities=getSelectedCities();
  if(!cities.length){ alert('Please select at least one city'); return; }
  maxCities=cities.length;
  logEl.innerHTML='';
  document.getElementById('cards-wrap').innerHTML=
    '<div class="empty-state"><span class="ei">⏳</span><div>Scanning malls…</div></div>';
  document.getElementById('prog').style.width='0%';
  document.getElementById('btn-exp').disabled=true;
  document.getElementById('sb').textContent=`Scanning ${cities.length} cities for malls…`;
  startSSE();
  fetch('/start',{
    method:'POST', headers:{'Content-Type':'application/json'},
    body:JSON.stringify({cities, fresh})
  }).then(r=>r.json()).then(d=>{
    if(!d.ok){ alert(d.msg); return; }
    pollT=setInterval(pollStatus,1500);
  });
}

function stopScrape(){
  fetch('/stop',{method:'POST'});
  document.getElementById('sb').textContent='Stopping…';
}

function doExport(){
  window.location.href=`/export?fmt=${document.getElementById('exp-fmt').value}`;
}

// ── Init ───────────────────────────────────────────────────────
checkSave();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    print("="*60)
    print("  Pakistan Mall Scraper")
    print(f"  Your URL  :  http://localhost:5001")
    print(f"  Team URL  :  http://{LAN_IP}:5001")
    print(f"  Progress  :  ./mall_progress/pakistan_malls.json")
    print("="*60)
    app.run(debug=False, host="0.0.0.0", port=5001, threaded=True)