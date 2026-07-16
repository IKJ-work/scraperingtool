#!/usr/bin/env python3
"""
PK LEADS v4.1 — Pakistan Google Maps Business Scraper
- Mall category in category list
- Auto-saves progress after every result
- Resumes from where it stopped — no re-scraping
- LAN sharing for team
- Images in Excel export

INSTALL:
    pip install flask playwright pandas openpyxl requests pillow
    playwright install chromium

RUN:
    python3 scraper_pakistan.py
    Open: http://localhost:5000
"""

import asyncio, base64, io, json, os, queue, random, re, socket
import threading, time, urllib.parse
from datetime import datetime
from typing import Dict, List, Tuple

import pandas as pd
import requests
from flask import Flask, Response, jsonify, render_template_string, request, send_file
from playwright.async_api import async_playwright

try:
    from PIL import Image as PILImage
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

app = Flask(__name__)

# ── LAN IP ────────────────────────────────────────────────────────────────────
def get_lan_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]; s.close(); return ip
    except: return "127.0.0.1"

LAN_IP = get_lan_ip()

# ── PAKISTAN DATA ─────────────────────────────────────────────────────────────
PAKISTAN_DATA = {
    "Karachi": [
        "All Karachi","Saddar","Clifton","Defence (DHA)","Gulshan-e-Iqbal",
        "North Nazimabad","Federal B Area","Nazimabad","Orangi Town","Korangi",
        "Landhi","Malir","PECHS","Bahadurabad","Gulistan-e-Johar",
        "Shah Faisal Colony","Liaquatabad","Kemari","Lyari","North Karachi",
        "New Karachi","Scheme 33","Surjani Town","Model Colony","Bin Qasim",
    ],
    "Lahore": [
        "All Lahore","Gulberg","Defence (DHA)","Model Town","Johar Town",
        "Bahria Town","Cantt","Garden Town","Iqbal Town","Faisal Town",
        "Township","Wapda Town","Allama Iqbal Town","Raiwind Road","Valencia",
        "Askari","Muslim Town","Samanabad","Shahdara","Anarkali","Mall Road",
        "Walton","Kot Lakhpat","Sundar","Thokar Niaz Baig",
    ],
    "Islamabad": [
        "All Islamabad","F-6","F-7","F-8","F-10","F-11",
        "G-6","G-7","G-8","G-9","G-10","G-11",
        "Blue Area","Jinnah Super","E-7","E-11","I-8","I-9","I-10",
        "Bahria Town","DHA Islamabad","PWD","Soan Garden","Rawat",
    ],
    "Rawalpindi": [
        "All Rawalpindi","Saddar","Raja Bazaar","Cantt","Bahria Town",
        "DHA","Chaklala","Murree Road","Airport Road","Westridge",
        "Satellite Town","Gulzar-e-Quaid","Shamsabad","Taxila","Wah Cantt",
    ],
    "Faisalabad": [
        "All Faisalabad","D-Ground","Susan Road","Peoples Colony","Madina Town",
        "Ghulam Muhammad Abad","Batala Colony","Jinnah Colony","Gulberg",
        "Civil Lines","Millat Road","Sargodha Road","Jaranwala Road",
    ],
    "Multan": [
        "All Multan","Cantt","New Multan","Gulgasht Colony","Shah Rukn-e-Alam",
        "Bosan Road","Vehari Road","Qasim Bela","Hussain Agahi","Chungi No. 9",
    ],
    "Peshawar": [
        "All Peshawar","Hayatabad","University Road","Cantt","Saddar",
        "Gulbahar","Dalazak Road","Chamkani","Ring Road","Regi Lalma",
    ],
    "Quetta": [
        "All Quetta","Cantt","Satellite Town","Jinnah Town",
        "Brewery Road","Airport Road","Sariab Road","Kirani Road",
    ],
    "Sialkot":    ["All Sialkot","Cantt","Iqbal Road","Paris Road","Shahab Gate","Circular Road"],
    "Gujranwala": ["All Gujranwala","Trust Colony","Satellite Town","G.T. Road","Peoples Colony"],
    "Hyderabad":  ["All Hyderabad","Latifabad","Qasimabad","Hussainabad","Cantt","Hirabad"],
    "Abbottabad": ["All Abbottabad","Cantt","Jinnahabad","Mandian","Nawan Sheher"],
    "Bahawalpur": ["All Bahawalpur","Cantt","Model Town","Civil Lines","Satellite Town"],
    "Sargodha":   ["All Sargodha","Cantt","Satellite Town","University Road"],
    "Sukkur":     ["All Sukkur","Cantt","Rohri","New Sukkur","Military Road"],
}

CATEGORY_GROUPS = {
    "🏬 Malls & Markets":  [
        "shopping mall","mall","plaza","shopping centre","trade centre",
        "commercial plaza","hypermarket","wholesale market","shopping arcade",
        "business centre","expo centre",
    ],
    "🍽️ Food & Drink": [
        "restaurant","cafe","dhaba","bakery","sweet shop","ice cream",
        "fast food","biryani","bbq","pizza","juice corner","chai hotel",
    ],
    "💇 Beauty":        ["salon","beauty parlour","barber shop","spa","nail salon"],
    "🛒 Retail":        [
        "grocery store","general store","supermarket","mobile shop",
        "electronics","clothing store","boutique","shoe shop","jewellery",
        "watch shop","gift shop","toy shop",
    ],
    "🏥 Health":        ["pharmacy","clinic","hospital","dentist","laboratory","optician"],
    "🏋️ Fitness & Edu": ["gym","fitness center","school","academy","coaching center","college"],
    "🏨 Hospitality":   ["hotel","guest house","hostel","wedding hall","banquet hall"],
    "🏠 Property":      ["real estate","property dealer","hardware store","paint shop","plumber","electrician"],
    "🚗 Automotive":    ["auto workshop","car dealer","tyre shop","petrol pump","car wash"],
    "💼 Professional":  ["lawyer","accountant","travel agency","bank","insurance","courier"],
    "💻 Tech":          ["it services","computer repair","web design","software house","cctv"],
    "🎉 Events & Home": ["furniture shop","interior design","event planner","photography","printing"],
    "🥦 Fresh Food":    ["dairy","chicken shop","fish shop","vegetable shop","fruit shop"],
}

# ── PROGRESS SAVE / RESUME ────────────────────────────────────────────────────
SAVE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pk_progress")
os.makedirs(SAVE_DIR, exist_ok=True)

def _job_key(city: str, location: str, category: str) -> str:
    raw = f"{city}__{location}__{category}"
    return re.sub(r"[^\w]", "_", raw).lower()

def save_progress(city: str, location: str, category: str,
                  results: list, processed_urls: set) -> None:
    key  = _job_key(city, location, category)
    path = os.path.join(SAVE_DIR, f"{key}.json")
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump({
                "city": city, "location": location, "category": category,
                "saved_at": datetime.now().isoformat(),
                "count": len(results),
                "results": results,
                "processed_urls": list(processed_urls),
            }, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[SAVE ERR] {e}")

def load_progress(city: str, location: str, category: str):
    key  = _job_key(city, location, category)
    path = os.path.join(SAVE_DIR, f"{key}.json")
    if not os.path.exists(path):
        return [], set(), None
    try:
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
        return d.get("results", []), set(d.get("processed_urls", [])), d.get("saved_at")
    except Exception as e:
        print(f"[LOAD ERR] {e}")
        return [], set(), None

def clear_progress(city: str, location: str, category: str) -> bool:
    key  = _job_key(city, location, category)
    path = os.path.join(SAVE_DIR, f"{key}.json")
    if os.path.exists(path):
        os.remove(path); return True
    return False

def list_saved_jobs() -> list:
    jobs = []
    for fname in sorted(os.listdir(SAVE_DIR)):
        if not fname.endswith(".json"): continue
        try:
            with open(os.path.join(SAVE_DIR, fname), "r", encoding="utf-8") as f:
                d = json.load(f)
            jobs.append({
                "key":      fname[:-5],
                "city":     d.get("city",""),
                "location": d.get("location",""),
                "category": d.get("category",""),
                "count":    d.get("count", len(d.get("results",[]))),
                "saved_at": d.get("saved_at",""),
            })
        except: pass
    return jobs

# ── GLOBAL STATE ──────────────────────────────────────────────────────────────
sessions:     Dict[str, dict]         = {}
images_store: Dict[str, Dict[str,str]] = {}
log_queues:   Dict[str, queue.Queue]  = {}
export_dfs:   Dict[str, pd.DataFrame] = {}
mall_cache:   Dict[str, List[str]]    = {}

def make_session(sid: str):
    sessions[sid]     = {
        "running": False, "stopped": False, "results": [],
        "stats": {"extracted":0,"failed":0,"has_phone":0,"has_website":0,
                  "has_email":0,"has_image":0,"has_social":0,"start_time":None},
    }
    images_store[sid] = {}
    log_queues[sid]   = queue.Queue()

def slog(sid: str, msg: str):
    q = log_queues.get(sid)
    if q: q.put(f"[{datetime.now().strftime('%H:%M:%S')}]  {msg}")

# ── SCRAPER ───────────────────────────────────────────────────────────────────
class Scraper:
    def __init__(self, sid: str):
        self.sid  = sid
        self.page = self.browser = self.pw = None

    def log(self, m): slog(self.sid, m)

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

    # helpers
    def _phone(self, t):
        for p in [r"\+92[-\s]?\d{2,3}[-\s]?\d{7}",
                  r"0[3][0-9]{2}[-\s]?\d{7}",
                  r"0[2-9][0-9][-\s]?\d{7}",r"92\d{10}"]:
            m = re.findall(p, t)
            if m: return re.sub(r"[\s\-]","",m[0])
        return "N/A"

    def _email(self, t):
        bad = ["example.com","domain.com","sentry.io","wixpress","squarespace",
               "noreply","no-reply","@2x",".png",".jpg",".svg","support@w3"]
        found = [e.lower() for e in re.findall(
            r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}", t)
            if not any(b in e.lower() for b in bad) and len(e) < 80]
        seen, u = set(), []
        for e in found:
            if e not in seen: seen.add(e); u.append(e)
        return u[0] if u else "N/A"

    def _website(self, html):
        for p in [r'data-item-id=["\']authority["\'][^>]*href=["\']([^"\']+?)["\']',
                  r'href=["\'](?!https?://(?:www\.)?google)(https?://[^"\']{6,})["\'][^>]*>\s*[Ww]ebsite']:
            for m in re.findall(p, html, re.I|re.S):
                u = m[0] if isinstance(m,tuple) else m
                if "google" not in u.lower() and "gstatic" not in u.lower():
                    return u.split("?")[0].rstrip("/")
        return "N/A"

    def _socials(self, html, text):
        combined = html + "\n" + text
        patterns = {
            "Facebook":  r'(?:https?://)?(?:www\.)?facebook\.com/(?!sharer|share|dialog|tr\b|plugins)[a-zA-Z0-9._\-/]+',
            "Instagram": r'(?:https?://)?(?:www\.)?instagram\.com/[a-zA-Z0-9._]{2,}',
            "Twitter":   r'(?:https?://)?(?:www\.)?(?:twitter|x)\.com/[a-zA-Z0-9_]{2,}',
            "YouTube":   r'(?:https?://)?(?:www\.)?youtube\.com/(?:channel|c|user|@)[a-zA-Z0-9._\-]+',
            "TikTok":    r'(?:https?://)?(?:www\.)?tiktok\.com/@[a-zA-Z0-9._]+',
            "LinkedIn":  r'(?:https?://)?(?:www\.)?linkedin\.com/(?:company|in)/[a-zA-Z0-9._\-]+',
            "WhatsApp":  r'(?:https?://)?(?:wa\.me|api\.whatsapp\.com/send\?phone=)[\d]+',
        }
        result = {}
        for name, pat in patterns.items():
            m = re.findall(pat, combined, re.I)
            if m:
                u = m[0]
                if name == "WhatsApp":
                    nums = re.findall(r'\d+', u)
                    if nums: result[name] = "+" + nums[-1]
                else:
                    result[name] = u if u.startswith("http") else "https://"+u
        return result

    async def _grab_image(self) -> str:
        for sel in ['img[decoding="async"][src*="googleusercontent"]',
                    'button[aria-label*="Photo"] img',
                    'img[src*="lh5.googleusercontent"]',
                    'img[src*="lh3.googleusercontent"]']:
            try:
                el = await self.page.query_selector(sel)
                if el:
                    src = await el.get_attribute("src") or ""
                    if src and "googleusercontent" in src and len(src) > 20:
                        r = requests.get(src, timeout=6, headers={"User-Agent":"Mozilla/5.0"})
                        if r.status_code == 200 and r.content:
                            ct  = r.headers.get("content-type","image/jpeg")
                            b64 = base64.b64encode(r.content).decode()
                            return f"data:{ct};base64,{b64}"
            except: pass
        return ""

    async def _email_from_website(self, website: str) -> str:
        bad = ["example.com","domain.com","noreply","@2x",".png",".jpg"]
        try:
            ctx = await self.browser.new_context()
            pg  = await ctx.new_page()
            for path in ["","/contact","/contact-us","/about","/about-us"]:
                try:
                    await pg.goto(website.rstrip("/")+path, timeout=10000,
                                  wait_until="domcontentloaded")
                    txt   = await pg.evaluate("()=>document.body.innerText")
                    found = [e.lower() for e in re.findall(
                        r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}", txt)
                        if not any(b in e.lower() for b in bad) and len(e) < 80]
                    if found:
                        await pg.close(); await ctx.close(); return found[0]
                except: continue
            await pg.close(); await ctx.close()
        except: pass
        return "N/A"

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

    async def _scrape_malls(self, city: str) -> List[str]:
        self.log(f"🏬 Searching for malls in {city} on Google Maps...")
        malls, seen_names = [], set()
        for query in [f"shopping mall in {city} Pakistan",
                      f"mall plaza in {city} Pakistan"]:
            if sessions[self.sid]["stopped"]: break
            try:
                url = f"https://www.google.com/maps/search/{urllib.parse.quote(query)}"
                await self.page.goto(url, timeout=30000)
                await self.wait(3, 5)
                for _ in range(4):
                    try:
                        sb = await self.page.query_selector('div[role="feed"]')
                        if sb: await sb.evaluate("el=>el.scrollBy(0,800)")
                        else:  await self.page.evaluate("window.scrollBy(0,800)")
                    except: pass
                    await self.wait(1.5, 2.5)
                for l in await self._get_listings():
                    name = l["title"].strip()
                    if name and name != "Unknown" and name.lower() not in seen_names:
                        seen_names.add(name.lower()); malls.append(name)
            except Exception as e:
                self.log(f"  Mall search error: {str(e)[:50]}")
        mall_cache[city] = malls
        self.log(f"🏬 Found {len(malls)} malls/plazas in {city}")
        return malls

    async def _get_details(self, url: str) -> Dict:
        data = {k: "N/A" for k in [
            "Name","City","Area","Category","Phone","Email","Website","Has_Website",
            "Facebook","Instagram","Twitter","YouTube","TikTok","LinkedIn","WhatsApp",
            "Has_Social","Rating","Reviews","Address","Opening_Hours","Price_Level",
            "Verified","Plus_Code","Latitude","Longitude","Has_Image","Maps_URL",
        ]}
        data["Has_Website"] = "No"
        data["Has_Social"]  = "No"
        data["Verified"]    = "No"
        data["Has_Image"]   = "No"
        data["Maps_URL"]    = url
        try:
            await self.page.goto(url, timeout=35000, wait_until="domcontentloaded")
            await self.wait(2, 3)
            try:
                h1 = await self.page.query_selector("h1")
                if h1: data["Name"] = (await h1.inner_text()).strip() or "N/A"
            except: pass
            if data["Name"] == "N/A":
                try: data["Name"] = (await self.page.title()).replace(" - Google Maps","").strip()
                except: pass

            text  = await self.page.evaluate("()=>document.body.innerText")
            html  = await self.page.evaluate("()=>document.documentElement.outerHTML")
            lines = [l.strip() for l in text.split("\n") if l.strip()]

            ws = self._website(html)
            if ws != "N/A": data["Website"] = ws; data["Has_Website"] = "Yes"

            for line in lines:
                ph = self._phone(line)
                if ph != "N/A": data["Phone"] = ph; break

            data["Email"] = self._email(text)

            soc = self._socials(html, text)
            has_any = False
            for k in ["Facebook","Instagram","Twitter","YouTube","TikTok","LinkedIn","WhatsApp"]:
                if k in soc: data[k] = soc[k]; has_any = True
            data["Has_Social"] = "Yes" if has_any else "No"

            addr_kw = ["Road","Street","Block","Phase","Sector","Town","Colony","Scheme",
                       "DHA","Bahria","Cantt","Near","Opposite","Floor","Plot","Shop",
                       "Building","Plaza","Tower","Market","Bazar","Karachi","Lahore",
                       "Islamabad","Rawalpindi","Faisalabad","Multan","Peshawar","Pakistan"]
            for line in lines:
                if any(k in line for k in addr_kw) and 12 < len(line) < 140:
                    if "@" not in line and "http" not in line:
                        data["Address"] = line; break

            for p in [r"(\d+\.\d)\s*\(", r"(\d+\.\d)\s*stars?"]:
                m = re.findall(p, text, re.I)
                if m: data["Rating"] = m[0]; break

            m = re.findall(r"([\d,]+)\s*reviews?", text, re.I)
            if m: data["Reviews"] = m[0].replace(",","")

            m = re.findall(r"(?:Open|Closes|Opens)[^\n]{0,60}", text)
            if m: data["Opening_Hours"] = m[0].strip()

            if "claimed" in text.lower() or "verified" in text.lower():
                data["Verified"] = "Yes"

            m = re.findall(r"([A-Z0-9]{4,8}\+[A-Z0-9]{2,})", text)
            if m: data["Plus_Code"] = m[0]

            try:
                if "@" in url:
                    parts = url.split("@")[1].split(",")
                    if len(parts) >= 2:
                        data["Latitude"] = parts[0]; data["Longitude"] = parts[1]
            except: pass

            img = await self._grab_image()
            if img:
                images_store[self.sid][data["Name"]] = img
                data["Has_Image"] = "Yes"

        except Exception as e:
            self.log(f"  ERR: {str(e)[:60]}")
            sessions[self.sid]["stats"]["failed"] += 1
        return data

    # ── MAIN RUN ──────────────────────────────────────────────────
    async def run(self, city, location, location_type, category,
                  max_results, fetch_emails, fresh=False):
        global export_dfs
        sess = sessions[self.sid]

        # ── Load or clear saved progress ──────────────────────────
        if fresh:
            clear_progress(city, location, category)
            prior_results, processed, saved_at = [], set(), None
            self.log("🗑️  Starting fresh — previous save cleared.")
        else:
            prior_results, processed, saved_at = load_progress(city, location, category)

        # Restore prior results into session
        sess.update({
            "results":  list(prior_results),
            "running":  True,
            "stopped":  False,
            "stats": {
                "extracted":  len(prior_results),
                "failed":     0,
                "has_phone":  sum(1 for r in prior_results if r.get("Phone","N/A")!="N/A"),
                "has_website":sum(1 for r in prior_results if r.get("Has_Website")=="Yes"),
                "has_email":  sum(1 for r in prior_results if r.get("Email","N/A")!="N/A"),
                "has_image":  sum(1 for r in prior_results if r.get("Has_Image")=="Yes"),
                "has_social": sum(1 for r in prior_results if r.get("Has_Social")=="Yes"),
                "start_time": time.time(),
            },
        })

        try:
            self.log("━"*52)
            self.log(f"PK LEADS v4.1  |  {city} › {location}")
            self.log(f"Category : {category}  |  Target: {max_results}")
            if prior_results and not fresh:
                self.log(f"▶️  RESUMING — {len(prior_results)} already done (saved {saved_at or 'earlier'})")
                self.log(f"   Skipping {len(processed)} already-visited URLs")
                self.log(f"   Continuing from #{len(prior_results)+1} of {max_results}")
            elif not prior_results:
                self.log("🆕  No previous save — starting from scratch.")
            self.log("━"*52)

            if len(sess["results"]) >= max_results:
                self.log("✅  Already reached target from saved data! Export now or increase max.")
                export_dfs[self.sid] = pd.DataFrame(sess["results"])
                return

            await self.boot()

            # Build search query
            if location_type == "mall":
                query = f"{category} in {location}, {city}, Pakistan"
            else:
                loc = location.replace("All ","").strip() if location.startswith("All ") else location
                query = (f"{category} in {loc}, {city}, Pakistan"
                         if loc and loc != city else f"{category} in {city}, Pakistan")

            url = f"https://www.google.com/maps/search/{urllib.parse.quote(query)}"
            self.log(f"🔍 {query}")
            await self.page.goto(url, timeout=60000)
            await self.wait(4, 6)

            misses = 0
            while (len(sess["results"]) < max_results
                   and not sess["stopped"] and misses < 30):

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
                        pg_txt = await self.page.evaluate("()=>document.body.innerText")
                        if "end of results" in pg_txt.lower():
                            self.log("📭 End of results."); break
                    except: pass
                    self.log(f"Scrolling... ({misses}/30)")
                    continue

                misses = 0
                self.log(f"📋 {len(listings)} listings visible")

                for listing in new:
                    if len(sess["results"]) >= max_results or sess["stopped"]: break
                    processed.add(listing["url"])
                    n = len(sess["results"]) + 1
                    self.log(f"\n[{n}/{max_results}] {listing['title'][:55]}")

                    d = await self._get_details(listing["url"])
                    if d["Name"] == "N/A" and listing["title"] != "Unknown":
                        d["Name"] = listing["title"]
                    d["City"] = city; d["Area"] = location; d["Category"] = category

                    if fetch_emails and d["Email"] == "N/A" and d["Website"] != "N/A":
                        self.log("  📧 Deep email scan...")
                        d["Email"] = await self._email_from_website(d["Website"])

                    sess["results"].append(d)
                    s = sess["stats"]
                    s["extracted"] += 1
                    if d["Phone"]      != "N/A": s["has_phone"]   += 1
                    if d["Website"]    != "N/A": s["has_website"] += 1
                    if d["Email"]      != "N/A": s["has_email"]   += 1
                    if d["Has_Image"]  == "Yes": s["has_image"]   += 1
                    if d["Has_Social"] == "Yes": s["has_social"]  += 1

                    self.log(f"  ✅ {d['Name'][:48]}")
                    if d["Phone"]   != "N/A": self.log(f"  📞 {d['Phone']}")
                    if d["Email"]   != "N/A": self.log(f"  📧 {d['Email']}")
                    if d["Website"] != "N/A": self.log(f"  🌐 {d['Website'][:48]}")
                    socs = [k for k in ["Facebook","Instagram","TikTok","Twitter","YouTube","WhatsApp"]
                            if d.get(k,"N/A")!="N/A"]
                    if socs: self.log(f"  📱 {' | '.join(socs)}")
                    if d["Has_Image"] == "Yes": self.log("  🖼️  Image captured")

                    # ── Save after every single result ──────────────
                    save_progress(city, location, category, sess["results"], processed)
                    self.log(f"  💾 Progress saved ({len(sess['results'])} total)")

                    if len(sess["results"]) < max_results and not sess["stopped"]:
                        await self.page.go_back(); await self.wait(2, 3)

            s = sess["stats"]
            elapsed = time.time() - s["start_time"]
            no_web  = sum(1 for r in sess["results"] if r.get("Has_Website")=="No")
            save_progress(city, location, category, sess["results"], processed)

            self.log("\n"+"━"*52)
            self.log("✅  COMPLETE")
            self.log(f"⏱️   {elapsed:.0f}s  |  {s['extracted']} extracted")
            self.log(f"📞  Phone: {s['has_phone']}  📧 Email: {s['has_email']}")
            self.log(f"🌐  Website: {s['has_website']}  📱 Social: {s['has_social']}")
            self.log(f"🖼️   Images: {s['has_image']}  🎯 No-Web Leads: {no_web}")
            self.log(f"💾  Progress auto-saved — next run will RESUME from #{len(sess['results'])+1}")
            self.log("━"*52)
            export_dfs[self.sid] = pd.DataFrame(sess["results"])

        except Exception as e:
            self.log(f"FATAL: {str(e)}")
        finally:
            await self.shutdown()
            sess["running"] = False

    def stop(self): sessions[self.sid]["stopped"] = True


def run_scraper(sid, city, location, location_type, category,
                max_results, fetch_emails, fresh=False):
    asyncio.run(Scraper(sid).run(
        city, location, location_type, category, max_results, fetch_emails, fresh))

def run_mall_finder(sid, city):
    async def _do():
        s = Scraper(sid)
        await s.boot()
        await s._scrape_malls(city)
        await s.shutdown()
    asyncio.run(_do())


# ── FLASK ROUTES ──────────────────────────────────────────────────────────────
@app.route("/")
def index():
    return render_template_string(HTML,
        cities=list(PAKISTAN_DATA.keys()),
        areas=PAKISTAN_DATA,
        cat_groups=CATEGORY_GROUPS,
        lan_ip=LAN_IP)

@app.route("/malls/<city>")
def get_malls(city):
    if city in mall_cache:
        return jsonify({"status":"ready","malls":mall_cache[city]})
    return jsonify({"status":"not_cached","malls":[]})

@app.route("/scrape_malls", methods=["POST"])
def scrape_malls():
    city = request.json.get("city","")
    if not city: return jsonify({"ok":False})
    sid = f"mall_{city}_{int(time.time())}"
    make_session(sid)
    threading.Thread(target=run_mall_finder, args=(sid, city), daemon=True).start()
    return jsonify({"ok":True})

@app.route("/check_progress", methods=["POST"])
def check_progress():
    d = request.json
    results, _, saved_at = load_progress(
        d.get("city",""), d.get("location",""), d.get("category",""))
    if results:
        return jsonify({"has_save":True,"count":len(results),"saved_at":saved_at or ""})
    return jsonify({"has_save":False,"count":0,"saved_at":""})

@app.route("/saved_jobs")
def saved_jobs():
    return jsonify(list_saved_jobs())

@app.route("/clear_job", methods=["POST"])
def clear_job():
    d = request.json
    ok = clear_progress(d.get("city",""), d.get("location",""), d.get("category",""))
    return jsonify({"ok":ok})

@app.route("/start", methods=["POST"])
def start():
    d   = request.json
    sid = d.get("sid") or f"s_{int(time.time()*1000)}"
    if sid not in sessions: make_session(sid)
    if sessions[sid]["running"]: return jsonify({"ok":False,"msg":"Already running"})
    city          = d.get("city","").strip()
    location      = d.get("location","").strip()
    location_type = d.get("location_type","area")
    category      = d.get("category","").strip()
    fetch_emails  = d.get("fetch_emails", False)
    fresh         = d.get("fresh", False)
    try: max_r = min(int(d.get("max_results",20)), 200)
    except: max_r = 20
    if not city or not category:
        return jsonify({"ok":False,"msg":"City and category required"})
    threading.Thread(
        target=run_scraper,
        args=(sid, city, location, location_type, category, max_r, fetch_emails, fresh),
        daemon=True
    ).start()
    return jsonify({"ok":True,"sid":sid})

@app.route("/stop", methods=["POST"])
def stop():
    sid = request.json.get("sid","")
    if sid in sessions: sessions[sid]["stopped"] = True
    return jsonify({"ok":True})

@app.route("/status/<sid>")
def status(sid):
    if sid not in sessions: return jsonify({"error":"no session"})
    sess = sessions[sid]; s = sess["stats"]; res = sess["results"]
    no_web = sum(1 for r in res if r.get("Has_Website")=="No")
    return jsonify({
        "running":    sess["running"], "total": len(res),
        "extracted":  s["extracted"],  "failed": s["failed"],
        "has_phone":  s["has_phone"],  "has_website": s["has_website"],
        "has_email":  s["has_email"],  "has_image": s["has_image"],
        "has_social": s["has_social"], "no_website": no_web,
        "elapsed":    int(time.time()-s["start_time"]) if s["start_time"] else 0,
    })

@app.route("/logs/<sid>")
def stream_logs(sid):
    if sid not in log_queues: make_session(sid)
    def gen():
        q = log_queues[sid]
        while True:
            try:    yield f"data: {json.dumps(q.get(timeout=30))}\n\n"
            except queue.Empty: yield "data: ping\n\n"
    return Response(gen(), mimetype="text/event-stream",
                    headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})

@app.route("/results/<sid>")
def results(sid):
    if sid not in sessions: return jsonify([])
    nw = request.args.get("no_web")=="1"; em = request.args.get("email")=="1"
    ph = request.args.get("phone")=="1";  so = request.args.get("social")=="1"
    im = request.args.get("image")=="1"
    r  = sessions[sid]["results"]
    if nw: r=[x for x in r if x.get("Has_Website")=="No"]
    if em: r=[x for x in r if x.get("Email","N/A")!="N/A"]
    if ph: r=[x for x in r if x.get("Phone","N/A")!="N/A"]
    if so: r=[x for x in r if x.get("Has_Social")=="Yes"]
    if im: r=[x for x in r if x.get("Has_Image")=="Yes"]
    return jsonify(r)

@app.route("/image/<sid>/<path:name>")
def get_image(sid, name):
    return jsonify({"img": images_store.get(sid,{}).get(name,"")})

@app.route("/export/<sid>")
def export(sid):
    df = export_dfs.get(sid)
    if df is None or df.empty: return "No data",400
    fmt      = request.args.get("fmt","csv")
    incl_img = request.args.get("images","0")=="1"
    ts       = datetime.now().strftime("%Y%m%d_%H%M%S")
    path     = f"/tmp/pk_{sid[:6]}_{ts}.{'xlsx' if fmt=='xlsx' else 'csv'}"

    col_order = ["Name","City","Area","Category","Phone","Email","Website","Has_Website",
                 "Facebook","Instagram","Twitter","YouTube","TikTok","LinkedIn","WhatsApp",
                 "Has_Social","Rating","Reviews","Address","Opening_Hours",
                 "Verified","Plus_Code","Latitude","Longitude","Has_Image","Maps_URL"]
    existing = [c for c in col_order if c in df.columns]
    out_df   = df[existing].copy()

    if fmt != "xlsx":
        out_df.to_csv(path, index=False, encoding="utf-8-sig")
        return send_file(path, mimetype="text/csv", as_attachment=True,
                         download_name=f"pk_leads_{ts}.csv")

    # ── Excel with optional images ────────────────────────────────
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook(); ws = wb.active; ws.title = "PK Leads"
    hdr_fill  = PatternFill("solid", fgColor="0A3D0A")
    hdr_font  = Font(name="Calibri", bold=True, color="00FF88", size=11)
    hdr_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
    c_align   = Alignment(vertical="center", wrap_text=True)
    thin      = Side(border_style="thin", color="1A2428")
    border    = Border(left=thin, right=thin, top=thin, bottom=thin)
    alt_fill  = PatternFill("solid", fgColor="0A1A0A")

    headers     = (["Image"] if incl_img else []) + existing
    col_offset  = 1 if incl_img else 0
    imgs_dict   = images_store.get(sid, {})

    ws.row_dimensions[1].height = 32
    for ci, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=ci, value=h)
        cell.font = hdr_font; cell.fill = hdr_fill
        cell.alignment = hdr_align; cell.border = border

    for ri, (_, row) in enumerate(out_df.iterrows(), 2):
        ws.row_dimensions[ri].height = 68 if incl_img else 22
        fill = alt_fill if ri % 2 == 0 else None

        if incl_img:
            name_key = str(row.get("Name",""))
            b64      = imgs_dict.get(name_key,"")
            if b64 and "base64," in b64:
                try:
                    from openpyxl.drawing.image import Image as XLImage
                    img_data = base64.b64decode(b64.split("base64,")[1])
                    img_buf  = io.BytesIO(img_data)
                    if HAS_PIL:
                        pil = PILImage.open(img_buf); pil.thumbnail((78, 63))
                        ob  = io.BytesIO(); pil.save(ob, format="JPEG", quality=75); ob.seek(0)
                        xl  = XLImage(ob)
                    else:
                        img_buf.seek(0); xl = XLImage(img_buf)
                    xl.width = 78; xl.height = 63
                    ws.add_image(xl, f"A{ri}")
                    ws.column_dimensions["A"].width = 12
                except: pass

        for ci, col in enumerate(existing, 1+col_offset):
            val  = row.get(col,"")
            cell = ws.cell(row=ri, column=ci, value="" if val=="N/A" else str(val))
            cell.alignment = cell_align = c_align; cell.border = border
            if fill: cell.fill = fill
            if col == "Has_Website":
                cell.font = Font(color="00FF88" if val=="Yes" else "EF4444", bold=True)
            elif col in ["Phone","Email"] and val and val!="N/A":
                cell.font = Font(color="38BDF8")
            elif col == "Rating" and val and val!="N/A":
                cell.font = Font(color="F59E0B", bold=True)

    col_widths = {"Name":22,"City":10,"Area":14,"Category":14,"Phone":14,"Email":26,
                  "Website":28,"Has_Website":10,"Facebook":22,"Instagram":22,"Twitter":18,
                  "YouTube":22,"TikTok":16,"LinkedIn":22,"WhatsApp":14,"Has_Social":10,
                  "Rating":8,"Reviews":10,"Address":32,"Opening_Hours":20,
                  "Verified":9,"Plus_Code":14,"Latitude":12,"Longitude":12,
                  "Has_Image":10,"Maps_URL":30}
    for ci, col in enumerate(existing, 1+col_offset):
        ws.column_dimensions[get_column_letter(ci)].width = col_widths.get(col,14)
    ws.freeze_panes = "A2"

    # Summary sheet
    ws2 = wb.create_sheet("Summary"); ws2["A1"] = "PK LEADS Export"
    ws2["A1"].font = Font(bold=True, size=14, color="00FF88")
    for i,(k,v) in enumerate([
        ("Export Date", datetime.now().strftime("%Y-%m-%d %H:%M")),
        ("Total Records", len(out_df)),
        ("With Phone",    int((out_df["Phone"]!="N/A").sum()) if "Phone" in out_df else 0),
        ("With Email",    int((out_df["Email"]!="N/A").sum()) if "Email" in out_df else 0),
        ("With Website",  int((out_df["Has_Website"]=="Yes").sum()) if "Has_Website" in out_df else 0),
        ("No Website (Leads)", int((out_df["Has_Website"]=="No").sum()) if "Has_Website" in out_df else 0),
        ("With Social Media",  int((out_df["Has_Social"]=="Yes").sum()) if "Has_Social" in out_df else 0),
        ("With Image",    int((out_df["Has_Image"]=="Yes").sum()) if "Has_Image" in out_df else 0),
    ], 3):
        ws2[f"A{i}"] = k; ws2[f"A{i}"].font = Font(bold=True); ws2[f"B{i}"] = v
    ws2.column_dimensions["A"].width = 24; ws2.column_dimensions["B"].width = 20

    wb.save(path)
    return send_file(path,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        as_attachment=True, download_name=f"pk_leads_{ts}.xlsx")


# ── HTML ──────────────────────────────────────────────────────────────────────
HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>PK LEADS v4.1</title>
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;600&display=swap');
:root{
  --bg:#060b0d;--p1:#0a1114;--p2:#0d1619;--p3:#121e22;
  --bd:#182228;--bd2:#1f2e34;
  --g:#00ff88;--g2:#00cc6a;--g3:rgba(0,255,136,.07);
  --b:#0ea5e9;--b2:rgba(14,165,233,.1);
  --y:#f59e0b;--r:#ef4444;--pu:#a855f7;
  --t1:#eef7f2;--t2:#8fa8a0;--t3:#3d5a52;
  --f:'Inter',sans-serif;--m:'JetBrains Mono',monospace;--rad:8px;
}
*{box-sizing:border-box;margin:0;padding:0;}
html,body{height:100%;overflow:hidden;}
body{background:var(--bg);color:var(--t1);font-family:var(--f);
     display:flex;flex-direction:column;font-size:13px;line-height:1.5;}
::-webkit-scrollbar{width:4px;height:4px;}
::-webkit-scrollbar-track{background:transparent;}
::-webkit-scrollbar-thumb{background:var(--bd2);border-radius:2px;}

.hdr{display:flex;align-items:center;gap:12px;padding:10px 18px;
     background:var(--p1);border-bottom:1px solid var(--bd);flex-shrink:0;}
.logo{display:flex;align-items:center;gap:9px;}
.logo-pip{width:4px;height:34px;background:var(--g);border-radius:2px;
          box-shadow:0 0 12px var(--g),0 0 22px rgba(0,255,136,.25);}
.logo h1{font-size:1.2rem;font-weight:700;color:var(--g);letter-spacing:4px;}
.logo p{color:var(--t3);font-size:.65rem;margin-top:1px;}
.hdr-kpis{margin-left:auto;display:flex;gap:7px;flex-wrap:wrap;align-items:center;}
.kpi{display:flex;align-items:center;gap:5px;background:var(--p2);
     border:1px solid var(--bd);border-radius:16px;padding:3px 10px;
     font-family:var(--m);font-size:.68rem;}
.kv{font-weight:700;color:var(--g);}
.kl{color:var(--t3);}
.lan-pill{background:var(--g3);border:1px solid rgba(0,255,136,.2);
          border-radius:16px;padding:3px 10px;font-family:var(--m);
          font-size:.68rem;color:var(--g2);}

.body{display:flex;flex:1;overflow:hidden;}

/* sidebar */
.sb{width:292px;flex-shrink:0;background:var(--p1);border-right:1px solid var(--bd);
    overflow-y:auto;padding:12px 10px;display:flex;flex-direction:column;gap:10px;}
.lbl{font-size:.6rem;font-weight:700;color:var(--t3);letter-spacing:1.5px;
     text-transform:uppercase;margin-bottom:3px;}
select,.inp{width:100%;background:var(--p2);border:1px solid var(--bd);border-radius:6px;
            color:var(--t1);font-family:var(--f);font-size:.82rem;padding:7px 10px;
            outline:none;transition:border-color .15s,box-shadow .15s;}
select:focus,.inp:focus{border-color:var(--g);box-shadow:0 0 0 2px var(--g3);}
select option{background:var(--p2);}

.mode-tabs{display:flex;gap:3px;margin-bottom:4px;}
.mtab{flex:1;padding:5px;background:var(--p2);border:1px solid var(--bd);
      border-radius:5px;font-size:.7rem;font-weight:600;color:var(--t3);
      cursor:pointer;text-align:center;transition:all .15s;}
.mtab.on{background:var(--g3);border-color:var(--g);color:var(--g);}
.mall-info{font-size:.65rem;color:var(--t3);min-height:18px;padding:2px 0;
           font-family:var(--m);}
.mall-link{color:var(--b);cursor:pointer;margin-left:5px;}
.mall-link:hover{text-decoration:underline;}

.chips{display:flex;flex-wrap:wrap;gap:3px;margin-top:4px;}
.chip{background:var(--p2);border:1px solid var(--bd);color:var(--t3);
      border-radius:4px;padding:2px 8px;font-size:.66rem;font-family:var(--m);
      cursor:pointer;transition:all .13s;}
.chip:hover{border-color:var(--g);color:var(--g);}

.cat-scroll{max-height:185px;overflow-y:auto;padding-right:2px;}
.cgrp-lbl{font-size:.58rem;font-weight:700;color:var(--t3);letter-spacing:1px;
          text-transform:uppercase;margin:6px 0 2px 2px;}
.cat-grid{display:grid;grid-template-columns:1fr 1fr;gap:2px;}
.cb{background:var(--p2);border:1px solid var(--bd);color:var(--t3);
    border-radius:4px;padding:4px 6px;font-size:.68rem;cursor:pointer;
    text-align:left;transition:all .13s;
    white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
.cb:hover{border-color:var(--b);color:var(--b);}
.cb.on{background:var(--b2);border-color:var(--b);color:#7dd3fc;}

.tog-row{display:flex;align-items:center;justify-content:space-between;
         padding:6px 8px;background:var(--p2);border:1px solid var(--bd);
         border-radius:6px;cursor:pointer;transition:border-color .13s;}
.tog-row:hover{border-color:var(--g);}
.tog-lbl{font-size:.76rem;color:var(--t2);}
.sw{position:relative;width:32px;height:17px;flex-shrink:0;}
.sw input{opacity:0;width:0;height:0;}
.sw-t{position:absolute;inset:0;background:var(--p3);border-radius:9px;
      transition:.18s;border:1px solid var(--bd);}
.sw-t:before{content:"";position:absolute;width:11px;height:11px;
             left:2px;top:2px;background:var(--t3);border-radius:50%;transition:.18s;}
input:checked+.sw-t{background:var(--g3);border-color:var(--g);}
input:checked+.sw-t:before{transform:translateX(15px);background:var(--g);}

.filters{display:flex;flex-direction:column;gap:2px;}
.frow{display:flex;align-items:center;gap:6px;padding:5px 8px;
      background:var(--p2);border:1px solid var(--bd);border-radius:5px;
      cursor:pointer;transition:border-color .13s;font-size:.75rem;}
.frow:hover{border-color:var(--bd2);}
.frow input{accent-color:var(--g);width:13px;height:13px;}
.frow label{cursor:pointer;color:var(--t2);}

/* resume banner */
.resume-banner{display:none;padding:8px 10px;background:rgba(245,158,11,.08);
               border:1px solid rgba(245,158,11,.3);border-radius:6px;
               font-size:.75rem;color:var(--y);line-height:1.5;}
.resume-banner strong{display:block;margin-bottom:4px;}
.rbtn{margin-top:6px;display:flex;gap:5px;}
.rbtn button{flex:1;padding:5px;border:1px solid;border-radius:5px;
             font-size:.72rem;font-weight:700;cursor:pointer;transition:all .15s;}
.btn-resume{background:rgba(245,158,11,.1);border-color:var(--y);color:var(--y);}
.btn-resume:hover{background:var(--y);color:#000;}
.btn-fresh{background:transparent;border-color:var(--r);color:var(--r);}
.btn-fresh:hover{background:var(--r);color:#fff;}

.btn-go{width:100%;padding:10px;background:var(--g);color:#000;border:none;
        border-radius:7px;font-family:var(--f);font-size:.85rem;font-weight:700;
        letter-spacing:1.5px;cursor:pointer;transition:all .18s;
        box-shadow:0 0 14px rgba(0,255,136,.2);}
.btn-go:hover{box-shadow:0 0 22px rgba(0,255,136,.4);}
.btn-go:disabled{opacity:.3;cursor:not-allowed;box-shadow:none;}
.btn-stop{width:100%;padding:8px;background:transparent;border:1px solid var(--r);
          color:var(--r);border-radius:6px;font-family:var(--f);font-size:.8rem;
          font-weight:700;cursor:pointer;transition:all .15s;}
.btn-stop:hover{background:var(--r);color:#fff;}
.btn-stop:disabled{opacity:.22;cursor:not-allowed;}

.exp-row{display:flex;gap:4px;}
.exp-sel{width:68px!important;font-size:.76rem;}
.exp-img-row{display:flex;align-items:center;gap:6px;padding:5px 8px;
             background:var(--p2);border:1px solid var(--bd);border-radius:5px;
             font-size:.74rem;color:var(--t2);margin-bottom:4px;}
.exp-img-row input{accent-color:var(--g);}
.btn-exp{flex:1;padding:8px;background:var(--b);color:#000;border:none;
         border-radius:6px;font-family:var(--f);font-size:.76rem;font-weight:700;
         cursor:pointer;transition:opacity .15s;}
.btn-exp:hover{opacity:.85;}
.btn-exp:disabled{opacity:.22;cursor:not-allowed;}

/* saved jobs panel */
.jobs-panel{background:var(--p2);border:1px solid var(--bd);border-radius:6px;
            padding:8px 10px;max-height:160px;overflow-y:auto;}
.job-row{display:flex;justify-content:space-between;align-items:center;
         padding:4px 0;border-bottom:1px solid var(--bd);font-size:.7rem;}
.job-row:last-child{border-bottom:none;}
.job-info{color:var(--t2);line-height:1.4;}
.job-count{font-family:var(--m);color:var(--g);font-weight:700;font-size:.72rem;}
.job-del{color:var(--r);cursor:pointer;font-size:.68rem;padding:2px 5px;
         border:1px solid var(--r);border-radius:3px;transition:all .13s;}
.job-del:hover{background:var(--r);color:#fff;}

/* right panel */
.content{flex:1;display:flex;flex-direction:column;overflow:hidden;}
.prog-wrap{flex-shrink:0;padding:9px 16px;background:var(--p1);
           border-bottom:1px solid var(--bd);}
.prog-track{height:4px;background:var(--p2);border-radius:2px;
            overflow:hidden;margin-bottom:8px;}
.prog-fill{height:100%;background:linear-gradient(90deg,var(--g),var(--b));
           border-radius:2px;width:0%;transition:width .5s;
           box-shadow:0 0 8px rgba(0,255,136,.4);}
.stat-strip{display:flex;gap:12px;align-items:center;flex-wrap:wrap;}
.st{display:flex;align-items:center;gap:4px;font-family:var(--m);font-size:.68rem;}
.vv{font-weight:700;}
.badge-run{display:none;align-items:center;gap:4px;background:var(--g3);
           border:1px solid var(--g);color:var(--g);border-radius:14px;
           padding:2px 9px;font-size:.65rem;font-weight:700;
           animation:blink 1.3s ease-in-out infinite;}
@keyframes blink{0%,100%{opacity:1}50%{opacity:.35}}
.dot{width:5px;height:5px;background:var(--g);border-radius:50%;}

.tab-bar{display:flex;background:var(--p1);border-bottom:1px solid var(--bd);flex-shrink:0;}
.tab{padding:8px 16px;font-size:.72rem;font-weight:600;color:var(--t3);
     cursor:pointer;letter-spacing:.8px;border-bottom:2px solid transparent;transition:all .15s;}
.tab.on{color:var(--g);border-bottom-color:var(--g);}

.pane{display:none;flex-direction:column;overflow:hidden;flex:1;}
.pane.on{display:flex;}

#log-wrap{flex:1;position:relative;overflow:hidden;}
#log{position:absolute;inset:0;font-family:var(--m);font-size:.7rem;
     line-height:1.85;padding:10px 14px;overflow-y:auto;
     color:#3a5048;white-space:pre-wrap;word-break:break-all;}
.l-ok{color:#00cc6a;} .l-err{color:#ef4444;} .l-info{color:#38bdf8;}
.l-warn{color:#f59e0b;} .l-head{color:#a3e635;font-weight:600;}
.l-save{color:#818cf8;}

#cards-ctrl{flex-shrink:0;padding:7px 12px;background:var(--p1);
            border-bottom:1px solid var(--bd);
            display:flex;align-items:center;gap:8px;flex-wrap:wrap;}
#cards-ctrl span{font-size:.68rem;color:var(--t3);font-family:var(--m);}
#cards-wrap{flex:1;overflow-y:auto;padding:10px;
            display:grid;grid-template-columns:repeat(auto-fill,minmax(275px,1fr));
            gap:8px;align-content:start;}

.card{background:var(--p2);border:1px solid var(--bd);border-radius:var(--rad);
      overflow:hidden;display:flex;flex-direction:column;
      transition:border-color .15s,box-shadow .15s;}
.card:hover{border-color:var(--bd2);box-shadow:0 4px 18px rgba(0,0,0,.4);}
.card-img{height:118px;background:var(--p3);position:relative;
          display:flex;align-items:center;justify-content:center;overflow:hidden;}
.card-img img{width:100%;height:100%;object-fit:cover;}
.card-img .no-img{font-size:.64rem;color:var(--t3);font-family:var(--m);}
.card-rating{position:absolute;top:5px;right:5px;background:rgba(0,0,0,.8);
             border-radius:4px;padding:2px 6px;font-size:.68rem;color:var(--y);font-weight:700;}
.card-rev{position:absolute;bottom:5px;right:5px;background:rgba(0,0,0,.7);
          border-radius:3px;padding:1px 5px;font-size:.6rem;color:var(--t2);}
.card-body{padding:9px 10px;flex:1;display:flex;flex-direction:column;gap:4px;}
.card-name{font-weight:600;font-size:.85rem;color:var(--t1);}
.card-meta{font-size:.62rem;color:var(--t3);}
.card-row{display:flex;align-items:flex-start;gap:5px;font-size:.7rem;color:var(--t2);}
.ico{width:12px;flex-shrink:0;margin-top:1px;color:var(--t3);}
.card-row a{color:var(--b);text-decoration:none;overflow:hidden;
            text-overflow:ellipsis;white-space:nowrap;flex:1;}
.card-row a:hover{text-decoration:underline;}
.socials{display:flex;gap:3px;flex-wrap:wrap;margin-top:2px;}
.st-tag{font-size:.58rem;padding:1px 6px;border-radius:3px;
        font-weight:700;border:1px solid;cursor:pointer;text-decoration:none;}
.st-fb{color:#86efac;border-color:#14532d;background:rgba(134,239,172,.07);}
.st-ig{color:#f9a8d4;border-color:#831843;background:rgba(249,168,212,.07);}
.st-tw{color:#7dd3fc;border-color:#075985;background:rgba(125,211,252,.07);}
.st-yt{color:#fca5a5;border-color:#7f1d1d;background:rgba(252,165,165,.07);}
.st-tk{color:#c4b5fd;border-color:#4c1d95;background:rgba(196,181,253,.07);}
.st-li{color:#93c5fd;border-color:#1e3a5f;background:rgba(147,197,253,.07);}
.st-wa{color:#86efac;border-color:#14532d;background:rgba(134,239,172,.05);}
.card-foot{padding:6px 10px;border-top:1px solid var(--bd);
           display:flex;justify-content:space-between;align-items:center;gap:4px;}
.badge{font-size:.58rem;padding:2px 6px;border-radius:3px;font-weight:700;}
.b-green{background:rgba(0,255,136,.08);color:var(--g);border:1px solid rgba(0,255,136,.18);}
.b-red{background:rgba(239,68,68,.08);color:var(--r);border:1px solid rgba(239,68,68,.18);}
.b-blue{background:rgba(14,165,233,.08);color:var(--b);border:1px solid rgba(14,165,233,.18);}
.card-maps{font-size:.6rem;color:var(--t3);text-decoration:none;}
.card-maps:hover{color:var(--b);}
.empty{display:flex;flex-direction:column;align-items:center;justify-content:center;
       flex:1;gap:8px;color:var(--t3);font-family:var(--m);font-size:.8rem;}
.empty span{font-size:2rem;}

.sbar{flex-shrink:0;padding:4px 14px;background:#040709;
      border-top:1px solid var(--bd);
      display:flex;justify-content:space-between;
      font-family:var(--m);font-size:.62rem;color:var(--t3);}
</style>
</head>
<body>

<div class="hdr">
  <div class="logo">
    <div class="logo-pip"></div>
    <div>
      <h1>PK LEADS</h1>
      <p>Pakistan Google Maps Scraper v4.1 &bull; Resume &bull; Mall Search &bull; Full Export</p>
    </div>
  </div>
  <div class="hdr-kpis">
    <div class="kpi"><span class="kv" id="k-ext">0</span><span class="kl">extracted</span></div>
    <div class="kpi"><span class="kv" id="k-ph">0</span><span class="kl">phones</span></div>
    <div class="kpi"><span class="kv" id="k-em">0</span><span class="kl">emails</span></div>
    <div class="kpi"><span class="kv" id="k-soc">0</span><span class="kl">social</span></div>
    <div class="kpi"><span class="kv" id="k-img">0</span><span class="kl">images</span></div>
    <div class="kpi"><span class="kv" id="k-leads">0</span><span class="kl">leads</span></div>
    <div class="lan-pill">📡 Team: http://{{ lan_ip }}:5000</div>
  </div>
</div>

<div class="body">
<div class="sb">

  <div>
    <div class="lbl">City</div>
    <select id="city" onchange="onCity()">
      {% for c in cities %}<option>{{ c }}</option>{% endfor %}
    </select>
    <div class="chips">
      {% for c in cities[:9] %}<button class="chip" onclick="setCity('{{c}}')">{{c[:3].upper()}}</button>{% endfor %}
    </div>
  </div>

  <div>
    <div class="lbl">Location</div>
    <div class="mode-tabs">
      <div class="mtab on" id="mt-area" onclick="setMode('area')">📍 Area / District</div>
      <div class="mtab" id="mt-mall" onclick="setMode('mall')">🏬 Mall / Plaza</div>
    </div>
    <select id="loc-sel"></select>
    <div class="mall-info" id="mall-info"></div>
  </div>

  <div>
    <div class="lbl">Category</div>
    <input class="inp" type="text" id="cat" value="restaurant" placeholder="Type or pick below…">
    <div class="cat-scroll">
      {% for grp,cats in cat_groups.items() %}
      <div class="cgrp-lbl">{{ grp }}</div>
      <div class="cat-grid">
        {% for c in cats %}
        <button class="cb {% if c=='restaurant' %}on{% endif %}"
                onclick="pickCat('{{c}}',this)">{{c}}</button>
        {% endfor %}
      </div>
      {% endfor %}
    </div>
  </div>

  <div>
    <div class="lbl">Max Results (1–200)</div>
    <input class="inp" type="number" id="max-r" value="20" min="1" max="200">
    <div class="chips">
      {% for n in [10,20,30,50,100,150,200] %}
      <button class="chip" onclick="document.getElementById('max-r').value='{{n}}'">{{n}}</button>
      {% endfor %}
    </div>
  </div>

  <!-- Resume banner — shown when saved progress detected -->
  <div class="resume-banner" id="resume-banner">
    <strong>💾 Saved progress found!</strong>
    <span id="resume-info"></span>
    <div class="rbtn">
      <button class="btn-resume" onclick="doStart(false)">▶ Resume from save</button>
      <button class="btn-fresh"  onclick="doStart(true)">🗑 Start fresh</button>
    </div>
  </div>

  <div>
    <div class="lbl">Options</div>
    <div class="tog-row" onclick="document.getElementById('t-em').click()">
      <span class="tog-lbl">📧 Deep email scan (visits websites)</span>
      <label class="sw"><input type="checkbox" id="t-em"><span class="sw-t"></span></label>
    </div>
  </div>

  <div>
    <div class="lbl">Filters</div>
    <div class="filters">
      {% for fid,lbl in [('f-nw','🎯 No website only'),('f-em','📧 Has email'),('f-ph','📞 Has phone'),('f-soc','📱 Has social'),('f-img','🖼️ Has image')] %}
      <div class="frow" onclick="tog('{{fid}}')">
        <input type="checkbox" id="{{fid}}" onchange="reloadCards()">
        <label for="{{fid}}">{{lbl}}</label>
      </div>
      {% endfor %}
    </div>
  </div>

  <button class="btn-go" id="btn-go" onclick="checkAndStart()">▶ START</button>
  <button class="btn-stop" id="btn-stop" onclick="stopScrape()" disabled>■ STOP</button>

  <div>
    <div class="lbl">Export</div>
    <div class="exp-img-row">
      <input type="checkbox" id="exp-img">
      <label for="exp-img" style="cursor:pointer">Embed images in Excel</label>
    </div>
    <div class="exp-row">
      <select class="exp-sel" id="exp-fmt">
        <option value="csv">CSV</option>
        <option value="xlsx">Excel</option>
      </select>
      <button class="btn-exp" id="btn-exp" onclick="doExport()" disabled>⬇ Export</button>
    </div>
  </div>

  <div>
    <div class="lbl">Saved Jobs <span class="mall-link" onclick="loadJobs()">↻ Refresh</span></div>
    <div class="jobs-panel" id="jobs-panel">
      <div style="font-size:.68rem;color:var(--t3);font-family:var(--m)">Loading...</div>
    </div>
  </div>

</div><!-- /sidebar -->

<div class="content">
  <div class="prog-wrap">
    <div class="prog-track"><div class="prog-fill" id="prog"></div></div>
    <div class="stat-strip">
      <div class="st">✅<span class="vv" id="s-ext" style="color:var(--g)">0</span></div>
      <div class="st">❌<span class="vv" id="s-fail" style="color:var(--r)">0</span>fail</div>
      <div class="st">📞<span class="vv" id="s-ph" style="color:var(--g)">0</span></div>
      <div class="st">📧<span class="vv" id="s-em" style="color:var(--b)">0</span></div>
      <div class="st">🌐<span class="vv" id="s-ws" style="color:var(--y)">0</span>web</div>
      <div class="st">📱<span class="vv" id="s-soc" style="color:var(--pu)">0</span>social</div>
      <div class="st">🖼️<span class="vv" id="s-img" style="color:var(--b)">0</span>img</div>
      <div class="st">🎯<span class="vv" id="s-leads" style="color:var(--g2)">0</span>leads</div>
      <div class="st">⏱<span class="vv" id="s-time" style="color:var(--t3)">00:00</span></div>
      <div class="badge-run" id="rbadge"><div class="dot"></div>RUNNING</div>
    </div>
  </div>

  <div class="tab-bar">
    <div class="tab on" onclick="swTab('log')">LIVE LOG</div>
    <div class="tab"    onclick="swTab('cards')">RESULT CARDS</div>
  </div>

  <div class="pane on" id="pane-log">
    <div id="log-wrap"><div id="log"></div></div>
  </div>

  <div class="pane" id="pane-cards">
    <div id="cards-ctrl">
      <span id="c-cnt">0 results</span>
      <button class="chip" onclick="reloadCards()">↻ Refresh</button>
    </div>
    <div id="cards-wrap">
      <div class="empty"><span>🔍</span>Start scraping to see results here</div>
    </div>
  </div>
</div>
</div>

<div class="sbar">
  <span id="sb">Ready — pick city, location &amp; category then press START</span>
  <span>PK LEADS v4.1 &bull; {{ lan_ip }}:5000</span>
</div>

<script>
const AREAS = {{ areas | tojson }};
let SID = 'sess_' + Date.now();
let mode = 'area';
let maxT = 20;
let pollTimer = null;
let sse = null;

// ── City / Location ────────────────────────────────────────────
function onCity(){ refreshLoc(); checkProgress(); }
function setCity(c){ document.getElementById('city').value=c; refreshLoc(); checkProgress(); }
function setMode(m){
  mode = m;
  document.getElementById('mt-area').classList.toggle('on', m==='area');
  document.getElementById('mt-mall').classList.toggle('on', m==='mall');
  refreshLoc(); checkProgress();
}
function refreshLoc(){
  const city = document.getElementById('city').value;
  const sel  = document.getElementById('loc-sel');
  const info = document.getElementById('mall-info');
  if(mode === 'area'){
    const areas = AREAS[city] || [];
    sel.innerHTML = areas.map(a=>`<option>${a}</option>`).join('');
    info.innerHTML = '';
  } else {
    sel.innerHTML = '<option>-- Click "Find Malls Live" --</option>';
    checkMallCache(city);
  }
}
function checkMallCache(city){
  const info = document.getElementById('mall-info');
  fetch(`/malls/${encodeURIComponent(city)}`)
    .then(r=>r.json()).then(d=>{
      if(d.status==='ready' && d.malls.length){
        const sel = document.getElementById('loc-sel');
        sel.innerHTML = d.malls.map(m=>`<option>${m}</option>`).join('');
        info.innerHTML = `<span style="color:var(--g)">✓ ${d.malls.length} found</span>`;
      } else {
        info.innerHTML = `Not fetched yet<span class="mall-link" onclick="findMalls('${city}')"> 🔍 Find Malls Live</span>`;
      }
    });
}
function findMalls(city){
  const info = document.getElementById('mall-info');
  info.innerHTML = '<span style="color:var(--y)">⏳ Searching Google Maps for malls...</span>';
  fetch('/scrape_malls',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({city})}).then(r=>r.json()).then(()=>{
      let tries=0;
      const iv = setInterval(()=>{
        fetch(`/malls/${encodeURIComponent(city)}`).then(r=>r.json()).then(d=>{
          tries++;
          if(d.status==='ready' && d.malls.length){
            clearInterval(iv);
            const sel = document.getElementById('loc-sel');
            sel.innerHTML = d.malls.map(m=>`<option>${m}</option>`).join('');
            info.innerHTML = `<span style="color:var(--g)">✓ ${d.malls.length} found live!</span>`;
            checkProgress();
          } else if(tries>60){ clearInterval(iv); info.innerHTML='<span style="color:var(--r)">Timeout. Try again.</span>'; }
        });
      }, 3000);
    });
}

// ── Category ───────────────────────────────────────────────────
function pickCat(c,el){
  document.getElementById('cat').value=c;
  document.querySelectorAll('.cb').forEach(b=>b.classList.remove('on'));
  el.classList.add('on');
  checkProgress();
}
document.getElementById('cat').addEventListener('input', ()=>checkProgress());

// ── Filters ────────────────────────────────────────────────────
function tog(id){ const cb=document.getElementById(id); cb.checked=!cb.checked; reloadCards(); }

// ── Tabs ───────────────────────────────────────────────────────
function swTab(t){
  ['log','cards'].forEach(n=>document.getElementById(`pane-${n}`).classList.toggle('on',n===t));
  document.querySelectorAll('.tab').forEach((el,i)=>
    el.classList.toggle('on',(i===0&&t==='log')||(i===1&&t==='cards')));
  if(t==='cards') reloadCards();
}

// ── Check saved progress ───────────────────────────────────────
function checkProgress(){
  const city=document.getElementById('city').value;
  const loc=document.getElementById('loc-sel').value;
  const cat=document.getElementById('cat').value.trim();
  if(!city||!cat||loc.startsWith('--')) return;
  fetch('/check_progress',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({city,location:loc,category:cat})})
  .then(r=>r.json()).then(d=>{
    const banner = document.getElementById('resume-banner');
    const info   = document.getElementById('resume-info');
    if(d.has_save){
      info.textContent = `${d.count} results saved on ${d.saved_at.slice(0,16)}`;
      banner.style.display = 'block';
    } else {
      banner.style.display = 'none';
    }
  }).catch(()=>{});
}

// ── Log ────────────────────────────────────────────────────────
const logEl = document.getElementById('log');
function addLog(msg){
  if(msg==='ping') return;
  const d = document.createElement('div');
  if(/✅|COMPLETE|Done/.test(msg))          d.className='l-ok';
  else if(/ERR|FATAL/.test(msg))            d.className='l-err';
  else if(/📞|📧|🌐|📱|🖼/.test(msg))      d.className='l-info';
  else if(/━|LEADS|Searching|City/.test(msg)) d.className='l-head';
  else if(/Scrolling|Found|listings/.test(msg)) d.className='l-warn';
  else if(/💾|saved|RESUMING|Resuming/.test(msg)) d.className='l-save';
  d.textContent=msg; logEl.appendChild(d); logEl.scrollTop=logEl.scrollHeight;
}
function startSSE(){
  if(sse) sse.close();
  sse = new EventSource(`/logs/${SID}`);
  sse.onmessage = e => addLog(e.data);
}

// ── Status polling ─────────────────────────────────────────────
const fmt = s => String(Math.floor(s/60)).padStart(2,'0')+':'+String(s%60).padStart(2,'0');
function pollStatus(){
  fetch(`/status/${SID}`).then(r=>r.json()).then(d=>{
    if(d.error) return;
    const map = {
      's-ext':d.extracted,'s-fail':d.failed,'s-ph':d.has_phone,'s-em':d.has_email,
      's-ws':d.has_website,'s-soc':d.has_social,'s-img':d.has_image,
      's-leads':d.no_website,'s-time':fmt(d.elapsed),
      'k-ext':d.extracted,'k-ph':d.has_phone,'k-em':d.has_email,
      'k-soc':d.has_social,'k-img':d.has_image,'k-leads':d.no_website,
    };
    for(const [id,v] of Object.entries(map)){
      const el=document.getElementById(id); if(el) el.textContent=v;
    }
    document.getElementById('prog').style.width = Math.min(maxT>0?d.extracted/maxT:0,1)*100+'%';
    document.getElementById('rbadge').style.display = d.running?'flex':'none';
    document.getElementById('btn-go').disabled   = d.running;
    document.getElementById('btn-stop').disabled = !d.running;
    if(!d.running && d.extracted>0) document.getElementById('btn-exp').disabled = false;
    if(!d.running && pollTimer){
      clearInterval(pollTimer); pollTimer=null;
      document.getElementById('sb').textContent =
        `Done — ${d.extracted} extracted · ${d.no_website} leads · ${d.has_email} emails · progress saved`;
      document.getElementById('prog').style.width='100%';
      loadJobs();
    }
  }).catch(()=>{});
}

// ── Cards ──────────────────────────────────────────────────────
const SC = {Facebook:'st-fb',Instagram:'st-ig',Twitter:'st-tw',
             YouTube:'st-yt',TikTok:'st-tk',LinkedIn:'st-li',WhatsApp:'st-wa'};
const SL = {Facebook:'FB',Instagram:'IG',Twitter:'X',YouTube:'YT',
             TikTok:'TK',LinkedIn:'LI',WhatsApp:'WA'};
function makeCard(r){
  const hasSite = r.Has_Website==='Yes';
  const socs = ['Facebook','Instagram','Twitter','YouTube','TikTok','LinkedIn','WhatsApp']
    .filter(s=>r[s]&&r[s]!='N/A')
    .map(s=>`<a href="${r[s]}" target="_blank" class="st-tag ${SC[s]}">${SL[s]}</a>`).join('');
  const imgHtml = r.Has_Image==='Yes'
    ? `<img src="data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7"
            class="lazy" data-name="${r.Name.replace(/"/g,'&quot;')}" alt="${r.Name}">`
    : `<div class="no-img">📷 No image</div>`;
  return `<div class="card">
  <div class="card-img">
    ${imgHtml}
    ${r.Rating!='N/A'?`<div class="card-rating">⭐ ${r.Rating}</div>`:''}
    ${r.Reviews!='N/A'?`<div class="card-rev">${r.Reviews} reviews</div>`:''}
  </div>
  <div class="card-body">
    <div class="card-name">${r.Name}</div>
    <div class="card-meta">${r.Category||''} · ${r.Area||''} · ${r.City||''}</div>
    ${r.Phone!='N/A'?`<div class="card-row"><span class="ico">📞</span>${r.Phone}</div>`:''}
    ${r.Email!='N/A'?`<div class="card-row"><span class="ico">📧</span><a href="mailto:${r.Email}">${r.Email}</a></div>`:''}
    ${r.Website!='N/A'?`<div class="card-row"><span class="ico">🌐</span><a href="${r.Website}" target="_blank">${r.Website.replace(/https?:\/\//,'').slice(0,38)}</a></div>`:''}
    ${r.Address!='N/A'?`<div class="card-row"><span class="ico">📍</span>${r.Address.slice(0,60)}</div>`:''}
    ${r.Opening_Hours!='N/A'?`<div class="card-row"><span class="ico">🕐</span>${r.Opening_Hours.slice(0,50)}</div>`:''}
    ${socs?`<div class="socials">${socs}</div>`:''}
  </div>
  <div class="card-foot">
    <span class="badge ${hasSite?'b-blue':'b-red'}">${hasSite?'🌐 Has Site':'🎯 No Site'}</span>
    ${r.Verified==='Yes'?'<span class="badge b-green">✓ Verified</span>':''}
    <a class="card-maps" href="${r.Maps_URL}" target="_blank">Maps ↗</a>
  </div>
</div>`;
}

function reloadCards(){
  const nw=document.getElementById('f-nw').checked?'1':'0';
  const em=document.getElementById('f-em').checked?'1':'0';
  const ph=document.getElementById('f-ph').checked?'1':'0';
  const so=document.getElementById('f-soc').checked?'1':'0';
  const im=document.getElementById('f-img').checked?'1':'0';
  fetch(`/results/${SID}?no_web=${nw}&email=${em}&phone=${ph}&social=${so}&image=${im}`)
    .then(r=>r.json()).then(rows=>{
      document.getElementById('c-cnt').textContent = rows.length+' results';
      const wrap = document.getElementById('cards-wrap');
      if(!rows.length){
        wrap.innerHTML='<div class="empty"><span>📭</span>No results match filters</div>';
        return;
      }
      wrap.innerHTML = rows.map(makeCard).join('');
      wrap.querySelectorAll('.lazy').forEach(img=>{
        fetch(`/image/${SID}/${encodeURIComponent(img.dataset.name)}`)
          .then(r=>r.json()).then(d=>{ if(d.img) img.src=d.img; }).catch(()=>{});
      });
    });
}

// ── Saved jobs panel ───────────────────────────────────────────
function loadJobs(){
  fetch('/saved_jobs').then(r=>r.json()).then(jobs=>{
    const panel = document.getElementById('jobs-panel');
    if(!jobs.length){
      panel.innerHTML='<div style="font-size:.68rem;color:var(--t3);font-family:var(--m)">No saved jobs yet</div>';
      return;
    }
    panel.innerHTML = jobs.map(j=>`
      <div class="job-row">
        <div class="job-info">
          <div style="color:var(--t1);font-weight:600">${j.city} › ${j.location}</div>
          <div>${j.category} · ${j.saved_at.slice(0,16)}</div>
        </div>
        <div style="display:flex;align-items:center;gap:6px">
          <span class="job-count">${j.count}</span>
          <button class="job-del" onclick="deleteJob('${j.city}','${j.location}','${j.category}')">✕</button>
        </div>
      </div>`).join('');
  });
}

function deleteJob(city, location, category){
  if(!confirm(`Clear saved progress for:\n${city} › ${location} › ${category}?`)) return;
  fetch('/clear_job',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({city,location,category})})
  .then(()=>{ loadJobs(); checkProgress(); });
}

// ── Actions ────────────────────────────────────────────────────
function checkAndStart(){
  // Check for existing save then show banner or just start
  const city=document.getElementById('city').value;
  const loc=document.getElementById('loc-sel').value;
  const cat=document.getElementById('cat').value.trim();
  if(!cat){ alert('Please enter or pick a category'); return; }
  if(!loc||loc.startsWith('--')){ alert('Please select a location'); return; }
  fetch('/check_progress',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({city,location:loc,category:cat})})
  .then(r=>r.json()).then(d=>{
    if(d.has_save){
      const info = document.getElementById('resume-info');
      info.textContent = `${d.count} results saved on ${d.saved_at.slice(0,16)}`;
      document.getElementById('resume-banner').style.display='block';
    } else {
      doStart(false);
    }
  });
}

function doStart(fresh){
  document.getElementById('resume-banner').style.display='none';
  const city=document.getElementById('city').value;
  const loc=document.getElementById('loc-sel').value;
  const cat=document.getElementById('cat').value.trim();
  const maxR=Math.min(parseInt(document.getElementById('max-r').value)||20,200);
  const fetchEm=document.getElementById('t-em').checked;
  if(!cat||!loc||loc.startsWith('--')) return;
  SID='sess_'+Date.now(); maxT=maxR;
  logEl.innerHTML='';
  document.getElementById('cards-wrap').innerHTML=
    '<div class="empty"><span>⏳</span>Scraping in progress…</div>';
  document.getElementById('prog').style.width='0%';
  document.getElementById('btn-exp').disabled=true;
  document.getElementById('sb').textContent=`Scraping: ${cat} in ${loc}, ${city}${fresh?' (fresh)':' (resuming)'}…`;
  startSSE();
  fetch('/start',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({
      sid:SID,city,location:loc,location_type:mode,
      category:cat,max_results:maxR,fetch_emails:fetchEm,fresh
    })}).then(r=>r.json()).then(d=>{
      if(!d.ok){ alert(d.msg); return; }
      pollTimer=setInterval(pollStatus,1500);
    });
}

function stopScrape(){
  fetch('/stop',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({sid:SID})});
  document.getElementById('sb').textContent='Stopping…';
}

function doExport(){
  const fmt=document.getElementById('exp-fmt').value;
  const img=document.getElementById('exp-img').checked?'1':'0';
  window.location.href=`/export/${SID}?fmt=${fmt}&images=${img}`;
}

// ── Init ───────────────────────────────────────────────────────
refreshLoc(); loadJobs();
document.getElementById('cat').addEventListener('change', checkProgress);
</script>
</body>
</html>
"""

if __name__ == "__main__":
    print("="*60)
    print("  PK LEADS v4.1 — Pakistan Business Scraper")
    print(f"  Your URL  :  http://localhost:5000")
    print(f"  Team URL  :  http://{LAN_IP}:5000  ← share with team!")
    print("  Progress saves to: ./pk_progress/ folder")
    print("="*60)
    app.run(debug=False, host="0.0.0.0", port=5000, threaded=True)