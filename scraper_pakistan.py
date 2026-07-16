#!/usr/bin/env python3
"""
PK LEADS v3.0 — Pakistan Google Maps Business Scraper
Web UI | Max 200 results | Images | Social Media | Malls | Full Data

INSTALL:
    pip install flask playwright pandas openpyxl requests
    playwright install chromium

RUN:
    python3 scraper_pakistan.py
    Open: http://localhost:5000
"""

import asyncio, base64, json, os, queue, random, re, threading, time, urllib.parse
from datetime import datetime
from typing import Dict, List, Optional

import pandas as pd
import requests
from flask import Flask, Response, jsonify, render_template_string, request, send_file
from playwright.async_api import async_playwright

app = Flask(__name__)

# ── PAKISTAN DATA ─────────────────────────────────────────────────────────────

PAKISTAN_DATA = {
    "Karachi": {
        "areas": [
            "All Karachi","Saddar","Clifton","Defence (DHA)","Gulshan-e-Iqbal",
            "North Nazimabad","Federal B Area","Nazimabad","Orangi Town","Korangi",
            "Landhi","Malir","PECHS","Bahadurabad","Gulistan-e-Johar",
            "Shah Faisal Colony","Liaquatabad","Kemari","Lyari","North Karachi",
            "New Karachi","Scheme 33","Surjani Town","Model Colony","Bin Qasim",
        ],
        "malls": [
            "Dolmen Mall Clifton","Dolmen Mall Tariq Road","Lucky One Mall",
            "Ocean Mall","Packages Mall Karachi","Forum Mall","Millennium Mall",
            "Nueplex Mall","Sea View Mall","Highstreet Mall",
        ],
    },
    "Lahore": {
        "areas": [
            "All Lahore","Gulberg","Defence (DHA)","Model Town","Johar Town",
            "Bahria Town","Cantt","Garden Town","Iqbal Town","Faisal Town",
            "Township","Wapda Town","Allama Iqbal Town","Raiwind Road","Valencia",
            "Askari","Muslim Town","Samanabad","Shahdara","Anarkali","Mall Road",
            "Walton","Kot Lakhpat","Sundar","Thokar Niaz Baig",
        ],
        "malls": [
            "Emporium Mall","Packages Mall","Fortress Square Mall",
            "M.M. Alam Road Gulberg","Xinhua Mall","Al-Fatah Mall",
            "Gulberg Galleria","Defence Raya Mall","Sozo Mall",
        ],
    },
    "Islamabad": {
        "areas": [
            "All Islamabad","F-6","F-7","F-8","F-10","F-11",
            "G-6","G-7","G-8","G-9","G-10","G-11",
            "Blue Area","Jinnah Super","E-7","E-11","I-8","I-9","I-10",
            "Bahria Town","DHA Islamabad","PWD","Soan Garden","Rawat",
        ],
        "malls": [
            "Centaurus Mall","Giga Mall","Kohsar Market F-6","Jinnah Super Market",
            "Safa Gold Mall","Islamabad Stock Exchange Towers Mall","The Springs Mall",
        ],
    },
    "Rawalpindi": {
        "areas": [
            "All Rawalpindi","Saddar","Raja Bazaar","Cantt","Bahria Town",
            "DHA","Chaklala","Murree Road","Airport Road","Westridge",
            "Satellite Town","Gulzar-e-Quaid","Shamsabad","Taxila","Wah Cantt",
        ],
        "malls": [
            "Rawalpindi Commerce Centre","Mega Mall Rawalpindi","City Mall",
            "Giga Mall Rawalpindi","Al-Shafi Tower",
        ],
    },
    "Faisalabad": {
        "areas": [
            "All Faisalabad","D-Ground","Susan Road","Peoples Colony","Madina Town",
            "Ghulam Muhammad Abad","Batala Colony","Jinnah Colony","Gulberg",
            "Civil Lines","Millat Road","Sargodha Road","Jaranwala Road",
        ],
        "malls": [
            "Sitara Mall","Chenab Club Mall","Gourmet Mall","Excel Mall","City Tower Mall",
        ],
    },
    "Multan": {
        "areas": [
            "All Multan","Cantt","New Multan","Gulgasht Colony","Shah Rukn-e-Alam",
            "Bosan Road","Vehari Road","Qasim Bela","Hussain Agahi","Chungi No. 9",
        ],
        "malls": [
            "Broadway Shopping Mall","Chenab Mall Multan","DHA Phase 1 Market",
        ],
    },
    "Peshawar": {
        "areas": [
            "All Peshawar","Hayatabad","University Road","Cantt","Saddar",
            "Gulbahar","Dalazak Road","Chamkani","Ring Road","Regi Lalma","Board Bazaar",
        ],
        "malls": [
            "Arbab Trade Centre","Hayatabad Shopping Mall","City Gate Mall","Pearl Mall",
        ],
    },
    "Quetta": {
        "areas": [
            "All Quetta","Cantt","Satellite Town","Jinnah Town","Brewery Road",
            "Airport Road","Sariab Road","Kirani Road","Sharia Colony",
        ],
        "malls": ["City Mall Quetta","Al-Asad Square","Zarghoon Plaza"],
    },
    "Sialkot": {
        "areas": [
            "All Sialkot","Cantt","Iqbal Road","Paris Road","Shahab Gate",
            "Circular Road","Wazirabad Road","Sambrial",
        ],
        "malls": ["Sialkot Trade Centre","Paris Tower Mall"],
    },
    "Gujranwala": {
        "areas": [
            "All Gujranwala","Trust Colony","Satellite Town","Sheikhupura Road",
            "G.T. Road","Peoples Colony","Model Town","Wapda Town",
        ],
        "malls": ["Gujranwala Expo Centre","Mall of Gujranwala"],
    },
    "Hyderabad": {
        "areas": [
            "All Hyderabad","Latifabad","Qasimabad","Hussainabad","Cantt",
            "Hirabad","Phuleli","Naseem Nagar","Auto Bhan Road",
        ],
        "malls": ["Akbar Shopping Mall","Indus Mall Hyderabad"],
    },
    "Abbottabad": {
        "areas": ["All Abbottabad","Cantt","Jinnahabad","Mandian","Havelian","Nawan Sheher"],
        "malls": ["Abbottabad Mall","Super Mall Abbottabad"],
    },
    "Bahawalpur": {
        "areas": ["All Bahawalpur","Cantt","Model Town","Civil Lines","Satellite Town","Baghdad ul Jadeed"],
        "malls": ["Bahawalpur City Mall","Grand Mall Bahawalpur"],
    },
    "Sargodha": {
        "areas": ["All Sargodha","Cantt","Satellite Town","University Road","Lyallpur Colony"],
        "malls": ["Sargodha City Mall","Alpha Mall"],
    },
    "Sukkur": {
        "areas": ["All Sukkur","Cantt","Rohri","New Sukkur","Military Road","Airport Road"],
        "malls": ["Sukkur Mall","Indus Tower"],
    },
}

CATEGORIES = [
    # Food
    "restaurant","cafe","dhaba","bakery","sweet shop","ice cream parlour",
    "fast food","biryani restaurant","bbq restaurant","pizza shop","juice corner",
    # Beauty
    "salon","beauty parlour","barber shop","spa","nail salon","mehndi artist",
    # Retail
    "grocery store","general store","kiryana store","supermarket","mini mart",
    "mobile shop","electronics shop","computer shop","shoe shop","clothing store",
    "boutique","jewellery shop","watch shop","toy shop","gift shop","book shop",
    # Health
    "pharmacy","medical store","clinic","hospital","dentist","laboratory","optician",
    # Fitness & Education
    "gym","fitness center","yoga studio","school","academy","coaching center","college",
    # Hospitality
    "hotel","guest house","hostel","wedding hall","banquet hall",
    # Property & Construction
    "real estate","property dealer","hardware store","construction material","paint shop",
    "tiles shop","plumber","electrician",
    # Automotive
    "auto workshop","car dealer","tyre shop","petrol pump","cng station","car wash",
    # Professional Services
    "lawyer","advocate","accountant","ca firm","travel agency","ticketing office",
    "bank","exchange company","insurance",
    # Tech
    "it services","computer repair","web design","software house","cctv installation",
    # Home & Events
    "furniture shop","interior design","curtains shop","event planner","photography studio",
    "printing shop","stationery shop","laundry","dry cleaner","courier service",
    # Food production
    "dairy shop","chicken shop","fish shop","vegetable shop","fruit shop",
]

CATEGORY_GROUPS = {
    "🍽️ Food & Drink":   CATEGORIES[0:11],
    "💇 Beauty":          CATEGORIES[11:17],
    "🛒 Retail":          CATEGORIES[17:31],
    "🏥 Health":          CATEGORIES[31:37],
    "🏋️ Fitness & Education": CATEGORIES[37:43],
    "🏨 Hospitality":     CATEGORIES[43:48],
    "🏠 Property":        CATEGORIES[48:56],
    "🚗 Automotive":      CATEGORIES[56:62],
    "💼 Professional":    CATEGORIES[62:71],
    "💻 Tech":            CATEGORIES[71:76],
    "🎉 Events & Home":   CATEGORIES[76:87],
    "🥦 Fresh Food":      CATEGORIES[87:],
}

# ── GLOBAL STATE ──────────────────────────────────────────────────────────────

state = {
    "running": False, "stopped": False,
    "results": [],
    "stats": {"extracted":0,"failed":0,"has_phone":0,"has_website":0,
              "has_email":0,"has_image":0,"has_social":0,"start_time":None},
}
log_q: queue.Queue = queue.Queue()
export_df = None
images_store: Dict[str, str] = {}   # name -> base64 image


def log(msg: str):
    log_q.put(f"[{datetime.now().strftime('%H:%M:%S')}]  {msg}")


# ── SCRAPER ───────────────────────────────────────────────────────────────────

class Scraper:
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

    def _phone(self, text: str) -> str:
        for p in [r"\+92[-\s]?\d{2,3}[-\s]?\d{7}",
                  r"0[3][0-9]{2}[-\s]?\d{7}",
                  r"0[2-9][0-9][-\s]?\d{7}",
                  r"92\d{10}"]:
            m = re.findall(p, text)
            if m: return re.sub(r"[\s\-]","",m[0])
        return "N/A"

    def _emails(self, text: str) -> str:
        bad = ["example.com","domain.com","sentry.io","wixpress","squarespace",
               "@2x",".png",".jpg",".svg","noreply","no-reply","support@w3"]
        found = []
        for e in re.findall(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}", text):
            e = e.lower()
            if not any(b in e for b in bad) and len(e) < 80:
                found.append(e)
        seen, uniq = set(), []
        for e in found:
            if e not in seen: seen.add(e); uniq.append(e)
        return uniq[0] if uniq else "N/A"

    def _website(self, html: str) -> str:
        for p in [r'data-item-id=["\']authority["\'][^>]*href=["\']([^"\']+?)["\']',
                  r'href=["\'](?!https?://(?:www\.)?google)(https?://[^"\']{5,})["\'][^>]*>\s*[Ww]ebsite']:
            for m in re.findall(p, html, re.I|re.S):
                u = m[0] if isinstance(m,tuple) else m
                if "google" not in u.lower() and "gstatic" not in u.lower():
                    return u.split("?")[0].rstrip("/")
        return "N/A"

    def _social(self, html: str, text: str) -> Dict[str,str]:
        result = {}
        patterns = {
            "Facebook":  r'(?:https?://)?(?:www\.)?facebook\.com/(?!sharer|share|dialog|tr\b|plugins)[a-zA-Z0-9._\-/]+',
            "Instagram": r'(?:https?://)?(?:www\.)?instagram\.com/[a-zA-Z0-9._]{2,}',
            "Twitter":   r'(?:https?://)?(?:www\.)?(?:twitter|x)\.com/[a-zA-Z0-9_]{2,}',
            "YouTube":   r'(?:https?://)?(?:www\.)?youtube\.com/(?:channel|c|user|@)[a-zA-Z0-9._\-]+',
            "TikTok":    r'(?:https?://)?(?:www\.)?tiktok\.com/@[a-zA-Z0-9._]+',
            "LinkedIn":  r'(?:https?://)?(?:www\.)?linkedin\.com/(?:company|in)/[a-zA-Z0-9._\-]+',
            "WhatsApp":  r'(?:https?://)?(?:wa\.me|api\.whatsapp\.com/send\?phone=)[\d]+',
        }
        combined = html + "\n" + text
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

    async def _grab_image(self, name: str) -> str:
        """Try to grab the business photo from the Maps page."""
        try:
            img_selectors = [
                'img[decoding="async"][src*="googleusercontent"]',
                'button[aria-label*="Photo"] img',
                'img[src*="lh5.googleusercontent"]',
                'img[src*="lh3.googleusercontent"]',
                'div[class*="gallery"] img',
            ]
            for sel in img_selectors:
                try:
                    el = await self.page.query_selector(sel)
                    if el:
                        src = await el.get_attribute("src") or ""
                        if src and "googleusercontent" in src and len(src) > 20:
                            # fetch and base64 encode
                            try:
                                resp = requests.get(src, timeout=6,
                                    headers={"User-Agent":"Mozilla/5.0"})
                                if resp.status_code == 200 and resp.content:
                                    ct = resp.headers.get("content-type","image/jpeg")
                                    b64 = base64.b64encode(resp.content).decode()
                                    return f"data:{ct};base64,{b64}"
                            except: pass
                except: continue
        except: pass
        return ""

    async def _listings(self) -> List[Dict]:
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

    async def _details(self, url: str) -> Dict:
        data = {
            "Name":"N/A","City":"N/A","Area":"N/A","Category":"N/A",
            "Phone":"N/A","Email":"N/A","Website":"N/A","Has_Website":"No",
            "Facebook":"N/A","Instagram":"N/A","Twitter":"N/A",
            "YouTube":"N/A","TikTok":"N/A","LinkedIn":"N/A","WhatsApp":"N/A",
            "Has_Social":"No","Rating":"N/A","Reviews":"N/A",
            "Address":"N/A","Opening_Hours":"N/A","Price_Level":"N/A",
            "Verified":"No","Plus_Code":"N/A","Latitude":"N/A","Longitude":"N/A",
            "Image_URL":"N/A","Has_Image":"No","Maps_URL":url,
        }
        try:
            await self.page.goto(url, timeout=35000, wait_until="domcontentloaded")
            await self.wait(2, 3)

            # Name
            try:
                h1 = await self.page.query_selector("h1")
                if h1: data["Name"] = (await h1.inner_text()).strip() or "N/A"
            except: pass
            if data["Name"] == "N/A":
                try: data["Name"] = (await self.page.title()).replace(" - Google Maps","").strip()
                except: pass

            text = await self.page.evaluate("()=>document.body.innerText")
            html = await self.page.evaluate("()=>document.documentElement.outerHTML")
            lines = [l.strip() for l in text.split("\n") if l.strip()]

            # Website
            ws = self._website(html)
            if ws != "N/A":
                data["Website"] = ws
                data["Has_Website"] = "Yes"

            # Phone
            for line in lines:
                ph = self._phone(line)
                if ph != "N/A": data["Phone"] = ph; break

            # Email — check page first, then visit website contact page
            data["Email"] = self._emails(text)
            if data["Email"] == "N/A" and data["Website"] != "N/A":
                data["Email"] = await self._fetch_email_from_site(data["Website"])

            # Social media
            socials = self._social(html, text)
            has_any = False
            for k in ["Facebook","Instagram","Twitter","YouTube","TikTok","LinkedIn","WhatsApp"]:
                if k in socials:
                    data[k] = socials[k]; has_any = True
            data["Has_Social"] = "Yes" if has_any else "No"

            # Address
            addr_kw = ["Road","Street","Block","Phase","Sector","Town","Colony","Scheme",
                       "DHA","Bahria","Cantt","Near","Opposite","Behind","Floor","Plot",
                       "Shop","Building","Plaza","Tower","Market","Bazar","Bazaar",
                       "Karachi","Lahore","Islamabad","Rawalpindi","Faisalabad","Multan",
                       "Peshawar","Quetta","Sialkot","Gujranwala","Pakistan"]
            for line in lines:
                if any(k in line for k in addr_kw) and 12 < len(line) < 140:
                    if "@" not in line and "http" not in line:
                        data["Address"] = line; break

            # Rating
            for p in [r"(\d+\.\d)\s*\(", r"(\d+\.\d)\s*stars?"]:
                m = re.findall(p, text, re.I)
                if m: data["Rating"] = m[0]; break

            # Reviews
            m = re.findall(r"([\d,]+)\s*reviews?", text, re.I)
            if m: data["Reviews"] = m[0].replace(",","")

            # Price level
            m = re.findall(r"(₨{1,4}|PKR\s*[\d,]+)", text)
            if m: data["Price_Level"] = m[0]

            # Opening hours
            m = re.findall(r"(?:Open|Closes|Opens)[^\n]{0,60}", text)
            if m: data["Opening_Hours"] = m[0].strip()

            # Verified
            if "claimed" in text.lower() or "verified" in text.lower():
                data["Verified"] = "Yes"

            # Plus code
            m = re.findall(r"([A-Z0-9]{4,8}\+[A-Z0-9]{2,})", text)
            if m: data["Plus_Code"] = m[0]

            # Coordinates from URL
            try:
                if "@" in url:
                    parts = url.split("@")[1].split(",")
                    if len(parts) >= 2:
                        data["Latitude"]  = parts[0]
                        data["Longitude"] = parts[1]
            except: pass

            # Image
            img = await self._grab_image(data["Name"])
            if img:
                data["Image_URL"] = img[:80]+"..."  # truncate for CSV
                data["Has_Image"] = "Yes"
                images_store[data["Name"]] = img   # full base64 stored in memory

        except Exception as e:
            log(f"  ERROR detail: {str(e)[:60]}")
            state["stats"]["failed"] += 1
        return data

    async def _fetch_email_from_site(self, website: str) -> str:
        """Visit website contact/about page to find email."""
        try:
            ctx = await self.browser.new_context()
            pg  = await ctx.new_page()
            bad = ["example.com","domain.com","sentry.io","@2x",".png",".jpg","noreply"]
            for path in ["", "/contact", "/contact-us", "/about", "/about-us"]:
                try:
                    await pg.goto(website.rstrip("/")+path,
                                  timeout=10000, wait_until="domcontentloaded")
                    txt = await pg.evaluate("()=>document.body.innerText")
                    found = [e for e in re.findall(
                        r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}", txt)
                        if not any(b in e for b in bad) and len(e) < 80]
                    if found:
                        await pg.close(); await ctx.close()
                        return found[0].lower()
                except: continue
            await pg.close(); await ctx.close()
        except: pass
        return "N/A"

    # ── Main loop ─────────────────────────────────────────────────

    async def run(self, city, area, category, max_results, fetch_emails):
        global export_df
        images_store.clear()
        state.update({"results":[],"running":True,"stopped":False,
                      "stats":{"extracted":0,"failed":0,"has_phone":0,
                               "has_website":0,"has_email":0,"has_image":0,
                               "has_social":0,"start_time":time.time()}})
        try:
            log("━"*52)
            log(f"PK LEADS v3.0  |  {city} › {area}")
            log(f"Category : {category}")
            log(f"Target   : {max_results} results")
            log(f"Emails   : {'Deep scan ON' if fetch_emails else 'Maps only'}")
            log("━"*52)

            await self.boot()

            area_c = area.replace("All ","").strip() if area.startswith("All ") else area
            # Check if area is a mall
            malls = PAKISTAN_DATA.get(city,{}).get("malls",[])
            if area in malls:
                query = f"{category} in {area}, {city}, Pakistan"
            elif area_c and area_c != city:
                query = f"{category} in {area_c}, {city}, Pakistan"
            else:
                query = f"{category} in {city}, Pakistan"

            url = f"https://www.google.com/maps/search/{urllib.parse.quote(query)}"
            log(f"Search: {query}")
            await self.page.goto(url, timeout=60000)
            await self.wait(4, 6)

            processed, misses = set(), 0

            while (len(state["results"]) < max_results
                   and not state["stopped"] and misses < 30):

                # scroll sidebar
                try:
                    sb = await self.page.query_selector('div[role="feed"]')
                    if sb: await sb.evaluate("el=>el.scrollBy(0,1000)")
                    else:  await self.page.evaluate("window.scrollBy(0,1000)")
                except: await self.page.evaluate("window.scrollBy(0,1000)")
                await self.wait(2, 3)

                listings = await self._listings()
                new = [l for l in listings if l["url"] not in processed]

                if not new:
                    misses += 1
                    # check for "You've reached the end"
                    try:
                        pg_txt = await self.page.evaluate("()=>document.body.innerText")
                        if "end of results" in pg_txt.lower() or "you've reached" in pg_txt.lower():
                            log("📭 No more results on Google Maps for this query.")
                            break
                    except: pass
                    log(f"Scrolling... ({misses}/30)")
                    continue

                misses = 0
                log(f"📋 {len(listings)} listings visible")

                for listing in new:
                    if len(state["results"]) >= max_results or state["stopped"]: break
                    processed.add(listing["url"])
                    n = len(state["results"]) + 1
                    log(f"\n[{n}/{max_results}] {listing['title'][:55]}")

                    d = await self._details(listing["url"])
                    if d["Name"] == "N/A" and listing["title"] != "Unknown":
                        d["Name"] = listing["title"]
                    d["City"] = city; d["Area"] = area_c; d["Category"] = category

                    state["results"].append(d)
                    s = state["stats"]
                    s["extracted"] += 1
                    if d["Phone"]      != "N/A": s["has_phone"]   += 1
                    if d["Website"]    != "N/A": s["has_website"] += 1
                    if d["Email"]      != "N/A": s["has_email"]   += 1
                    if d["Has_Image"]  == "Yes": s["has_image"]   += 1
                    if d["Has_Social"] == "Yes": s["has_social"]  += 1

                    log(f"  ✅ {d['Name'][:48]}")
                    if d["Phone"]     != "N/A": log(f"  📞 {d['Phone']}")
                    if d["Email"]     != "N/A": log(f"  📧 {d['Email']}")
                    if d["Website"]   != "N/A": log(f"  🌐 {d['Website'][:48]}")
                    soc = [k for k in ["Facebook","Instagram","TikTok","Twitter","YouTube","WhatsApp"] if d.get(k,"N/A")!="N/A"]
                    if soc: log(f"  📱 {' | '.join(soc)}")
                    if d["Address"]   != "N/A": log(f"  📍 {d['Address'][:55]}")
                    if d["Has_Image"] == "Yes": log(f"  🖼️  Image captured")

                    if len(state["results"]) < max_results and not state["stopped"]:
                        await self.page.go_back()
                        await self.wait(2, 3)

            s = state["stats"]
            elapsed = time.time() - s["start_time"]
            no_web  = sum(1 for r in state["results"] if r.get("Has_Website")=="No")
            log("\n"+"━"*52)
            log("✅  COMPLETE")
            log(f"⏱️   {elapsed:.0f}s  |  Extracted: {s['extracted']}")
            log(f"📞  Phone: {s['has_phone']}  |  📧 Email: {s['has_email']}")
            log(f"🌐  Website: {s['has_website']}  |  📱 Social: {s['has_social']}")
            log(f"🖼️   Images: {s['has_image']}  |  🎯 No-Web Leads: {no_web}")
            log("━"*52)
            export_df = pd.DataFrame(state["results"])

        except Exception as e:
            log(f"FATAL: {str(e)}")
        finally:
            await self.shutdown()
            state["running"] = False

    def stop(self): state["stopped"] = True


def run_scraper(city, area, category, max_results, fetch_emails):
    asyncio.run(Scraper().run(city, area, category, max_results, fetch_emails))


# ── FLASK ROUTES ──────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template_string(HTML,
        data=PAKISTAN_DATA,
        cat_groups=CATEGORY_GROUPS,
        cities=list(PAKISTAN_DATA.keys()))

@app.route("/meta/<city>")
def city_meta(city):
    d = PAKISTAN_DATA.get(city, {})
    return jsonify({"areas": d.get("areas",[]), "malls": d.get("malls",[])})

@app.route("/start", methods=["POST"])
def start():
    if state["running"]: return jsonify({"ok":False,"msg":"Already running"})
    d = request.json
    city, area, cat = d.get("city","").strip(), d.get("area","").strip(), d.get("category","").strip()
    fetch_emails = d.get("fetch_emails", False)
    try: max_r = min(int(d.get("max_results",20)), 200)
    except: max_r = 20
    if not city or not cat: return jsonify({"ok":False,"msg":"City and category required"})
    threading.Thread(target=run_scraper, args=(city,area,cat,max_r,fetch_emails), daemon=True).start()
    return jsonify({"ok":True})

@app.route("/stop", methods=["POST"])
def stop():
    state["stopped"] = True
    return jsonify({"ok":True})

@app.route("/status")
def status():
    s = state["stats"]; r = state["results"]
    no_web = sum(1 for x in r if x.get("Has_Website")=="No")
    return jsonify({
        "running":state["running"], "total":len(r),
        "extracted":s["extracted"], "failed":s["failed"],
        "has_phone":s["has_phone"], "has_website":s["has_website"],
        "has_email":s["has_email"], "has_image":s["has_image"],
        "has_social":s["has_social"], "no_website":no_web,
        "elapsed": int(time.time()-s["start_time"]) if s["start_time"] else 0,
    })

@app.route("/logs")
def stream_logs():
    def gen():
        while True:
            try: yield f"data: {json.dumps(log_q.get(timeout=30))}\n\n"
            except queue.Empty: yield "data: ping\n\n"
    return Response(gen(), mimetype="text/event-stream",
                    headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})

@app.route("/results")
def results():
    nw = request.args.get("no_web")=="1"
    em = request.args.get("email")=="1"
    ph = request.args.get("phone")=="1"
    so = request.args.get("social")=="1"
    im = request.args.get("image")=="1"
    r  = state["results"]
    if nw: r=[x for x in r if x.get("Has_Website")=="No"]
    if em: r=[x for x in r if x.get("Email","N/A")!="N/A"]
    if ph: r=[x for x in r if x.get("Phone","N/A")!="N/A"]
    if so: r=[x for x in r if x.get("Has_Social")=="Yes"]
    if im: r=[x for x in r if x.get("Has_Image")=="Yes"]
    return jsonify(r[-200:])

@app.route("/image/<path:name>")
def get_image(name):
    img = images_store.get(name,"")
    return jsonify({"img": img})

@app.route("/export")
def export():
    global export_df
    if export_df is None or export_df.empty: return "No data",400
    fmt  = request.args.get("fmt","csv")
    ts   = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = f"/tmp/pk_leads_{ts}.{fmt}"
    order = ["Name","City","Area","Category","Phone","Email","Website","Has_Website",
             "Facebook","Instagram","Twitter","YouTube","TikTok","LinkedIn","WhatsApp",
             "Has_Social","Rating","Reviews","Address","Opening_Hours","Price_Level",
             "Verified","Plus_Code","Latitude","Longitude","Has_Image","Maps_URL"]
    ex = [c for c in order if c in export_df.columns]
    df = export_df[ex]
    if fmt=="xlsx": df.to_excel(path,index=False,engine="openpyxl")
    else:           df.to_csv(path,index=False,encoding="utf-8-sig")
    mime = ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            if fmt=="xlsx" else "text/csv")
    return send_file(path, mimetype=mime, as_attachment=True,
                     download_name=f"pk_leads_{ts}.{fmt}")


# ── HTML ──────────────────────────────────────────────────────────────────────

HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>PK LEADS v3</title>
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=JetBrains+Mono:wght@400;600&display=swap');
:root{
  --bg:#05080a;--s1:#0a0f12;--s2:#0f1618;--s3:#141e21;
  --bd:#1a2428;--bd2:#243035;
  --g:#00ff88;--g2:#00cc6a;--g3:rgba(0,255,136,.08);
  --b:#0ea5e9;--y:#f59e0b;--r:#ef4444;--p:#a855f7;
  --t1:#f0faf4;--t2:#94a3a8;--t3:#4a6068;
  --font:'Inter',sans-serif;--mono:'JetBrains Mono',monospace;
  --rad:10px;
}
*{box-sizing:border-box;margin:0;padding:0;}
html,body{height:100%;overflow:hidden;}
body{background:var(--bg);color:var(--t1);font-family:var(--font);
     display:flex;flex-direction:column;font-size:13px;}

/* scrollbars */
::-webkit-scrollbar{width:5px;height:5px;}
::-webkit-scrollbar-track{background:var(--s1);}
::-webkit-scrollbar-thumb{background:var(--bd2);border-radius:3px;}
::-webkit-scrollbar-thumb:hover{background:var(--t3);}

/* ── header ── */
.hdr{
  display:flex;align-items:center;gap:14px;
  padding:11px 20px;
  background:var(--s1);
  border-bottom:1px solid var(--bd);
  flex-shrink:0;
}
.logo{
  display:flex;align-items:center;gap:10px;
}
.logo-pip{
  width:4px;height:36px;background:var(--g);border-radius:2px;
  box-shadow:0 0 12px var(--g);
}
.logo-text h1{
  font-size:1.25rem;font-weight:700;letter-spacing:3px;
  color:var(--g);text-shadow:0 0 20px rgba(0,255,136,.3);
}
.logo-text p{color:var(--t3);font-size:.7rem;margin-top:1px;letter-spacing:.5px;}
.hdr-stats{
  margin-left:auto;display:flex;gap:8px;flex-wrap:wrap;
}
.kpi{
  display:flex;align-items:center;gap:6px;
  background:var(--s2);border:1px solid var(--bd);
  border-radius:20px;padding:4px 12px;
  font-family:var(--mono);font-size:.72rem;
}
.kpi-val{font-weight:600;color:var(--g);}
.kpi-lbl{color:var(--t3);}

/* ── layout ── */
.body{display:flex;flex:1;overflow:hidden;}

/* ── sidebar ── */
.sidebar{
  width:300px;flex-shrink:0;
  background:var(--s1);border-right:1px solid var(--bd);
  overflow-y:auto;padding:14px 12px;
  display:flex;flex-direction:column;gap:10px;
}

.field-group{display:flex;flex-direction:column;gap:4px;}
.field-label{
  font-size:.65rem;font-weight:600;letter-spacing:1.5px;
  color:var(--t3);text-transform:uppercase;
}

select,.inp{
  width:100%;background:var(--s2);border:1px solid var(--bd);
  border-radius:6px;color:var(--t1);font-family:var(--font);
  font-size:.82rem;padding:7px 10px;outline:none;
  transition:border-color .18s,box-shadow .18s;
}
select:focus,.inp:focus{
  border-color:var(--g);
  box-shadow:0 0 0 2px rgba(0,255,136,.1);
}
select option{background:var(--s2);}

/* tabs inside area/mall */
.area-tabs{display:flex;gap:4px;margin-bottom:5px;}
.area-tab{
  flex:1;padding:5px;background:var(--s2);border:1px solid var(--bd);
  border-radius:5px;font-size:.72rem;font-weight:600;
  color:var(--t3);cursor:pointer;text-align:center;transition:all .18s;
}
.area-tab.on{background:var(--g3);border-color:var(--g);color:var(--g);}

/* quick chips */
.chips{display:flex;flex-wrap:wrap;gap:3px;margin-top:4px;}
.chip{
  background:var(--s2);border:1px solid var(--bd);
  color:var(--t3);border-radius:4px;padding:2px 8px;
  font-size:.68rem;font-family:var(--mono);cursor:pointer;
  transition:all .15s;
}
.chip:hover{border-color:var(--g);color:var(--g);}

/* category grid */
.cat-scroll{max-height:190px;overflow-y:auto;padding-right:3px;}
.cat-group-label{
  font-size:.6rem;font-weight:700;color:var(--t3);
  letter-spacing:1px;text-transform:uppercase;
  margin:7px 0 3px;padding-left:2px;
}
.cat-grid{display:grid;grid-template-columns:1fr 1fr;gap:2px;}
.cat-btn{
  background:var(--s2);border:1px solid var(--bd);color:var(--t3);
  border-radius:4px;padding:4px 6px;font-size:.7rem;
  cursor:pointer;text-align:left;transition:all .15s;
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis;
}
.cat-btn:hover{border-color:var(--b);color:var(--b);}
.cat-btn.on{background:rgba(14,165,233,.1);border-color:var(--b);color:#7dd3fc;}

/* toggle switch */
.toggle-row{
  display:flex;align-items:center;justify-content:space-between;
  padding:6px 8px;background:var(--s2);border:1px solid var(--bd);
  border-radius:6px;cursor:pointer;transition:border-color .15s;
}
.toggle-row:hover{border-color:var(--g);}
.toggle-label{font-size:.78rem;color:var(--t2);}
.toggle{position:relative;width:34px;height:18px;flex-shrink:0;}
.toggle input{opacity:0;width:0;height:0;}
.toggle-slider{
  position:absolute;inset:0;background:var(--s3);
  border-radius:9px;transition:.2s;border:1px solid var(--bd);
}
.toggle-slider:before{
  content:"";position:absolute;width:12px;height:12px;
  left:2px;top:2px;background:var(--t3);border-radius:50%;transition:.2s;
}
input:checked+.toggle-slider{background:rgba(0,255,136,.2);border-color:var(--g);}
input:checked+.toggle-slider:before{transform:translateX(16px);background:var(--g);}

/* filter checkboxes */
.filters{display:flex;flex-direction:column;gap:3px;}
.frow{
  display:flex;align-items:center;gap:7px;
  padding:5px 8px;background:var(--s2);border:1px solid var(--bd);
  border-radius:5px;cursor:pointer;transition:border-color .15s;font-size:.78rem;
}
.frow:hover{border-color:var(--bd2);}
.frow input{accent-color:var(--g);width:13px;height:13px;}
.frow label{cursor:pointer;color:var(--t2);}

/* buttons */
.btn-go{
  width:100%;padding:11px;background:var(--g);color:#000;
  border:none;border-radius:8px;font-family:var(--font);
  font-size:.88rem;font-weight:700;letter-spacing:1.5px;
  cursor:pointer;transition:all .2s;
  box-shadow:0 0 16px rgba(0,255,136,.25);
}
.btn-go:hover{box-shadow:0 0 26px rgba(0,255,136,.45);}
.btn-go:disabled{opacity:.3;cursor:not-allowed;box-shadow:none;}

.btn-stop{
  width:100%;padding:8px;background:transparent;
  border:1px solid var(--r);color:var(--r);border-radius:7px;
  font-family:var(--font);font-size:.82rem;font-weight:600;
  cursor:pointer;transition:all .18s;
}
.btn-stop:hover{background:var(--r);color:#fff;}
.btn-stop:disabled{opacity:.25;cursor:not-allowed;}

.exp-row{display:flex;gap:5px;}
.exp-fmt{width:72px!important;font-size:.78rem;}
.btn-exp{
  flex:1;padding:8px;background:var(--b);color:#000;
  border:none;border-radius:6px;font-family:var(--font);
  font-size:.78rem;font-weight:700;cursor:pointer;transition:opacity .18s;
}
.btn-exp:hover{opacity:.85;}
.btn-exp:disabled{opacity:.25;cursor:not-allowed;}

/* ── content ── */
.content{flex:1;display:flex;flex-direction:column;overflow:hidden;}

/* progress */
.prog-bar{
  flex-shrink:0;padding:10px 18px;
  background:var(--s1);border-bottom:1px solid var(--bd);
}
.prog-track{
  height:5px;background:var(--s2);border-radius:3px;overflow:hidden;margin-bottom:9px;
}
.prog-fill{
  height:100%;background:linear-gradient(90deg,var(--g),var(--b));
  border-radius:3px;width:0%;transition:width .5s;
  box-shadow:0 0 8px rgba(0,255,136,.35);
}
.stat-strip{display:flex;gap:16px;align-items:center;flex-wrap:wrap;}
.st{display:flex;align-items:center;gap:5px;font-family:var(--mono);font-size:.7rem;}
.st .v{font-weight:600;}
.running-pill{
  display:none;align-items:center;gap:5px;
  background:rgba(0,255,136,.08);border:1px solid var(--g);
  color:var(--g);border-radius:20px;padding:2px 10px;
  font-size:.68rem;font-weight:700;
  animation:pulse 1.4s ease-in-out infinite;
}
@keyframes pulse{0%,100%{opacity:1}50%{opacity:.4}}
.dot{width:6px;height:6px;background:var(--g);border-radius:50%;}

/* tabs */
.tab-bar{
  display:flex;background:var(--s1);
  border-bottom:1px solid var(--bd);flex-shrink:0;
}
.tab{
  padding:9px 18px;font-size:.75rem;font-weight:600;
  color:var(--t3);cursor:pointer;letter-spacing:.8px;
  border-bottom:2px solid transparent;transition:all .18s;
}
.tab.on{color:var(--g);border-bottom-color:var(--g);}

/* panes */
.pane{display:none;flex-direction:column;overflow:hidden;flex:1;}
.pane.on{display:flex;}

/* log */
#log-wrap{flex:1;overflow:hidden;position:relative;}
#log{
  position:absolute;inset:0;
  font-family:var(--mono);font-size:.72rem;line-height:1.8;
  padding:12px 16px;overflow-y:auto;color:#4a6068;
  white-space:pre-wrap;word-break:break-all;
}
.l-ok{color:#00cc6a;} .l-err{color:#ef4444;}
.l-info{color:#38bdf8;} .l-warn{color:#f59e0b;}
.l-head{color:#a3e635;font-weight:600;}

/* results grid */
#grid-wrap{
  flex:1;overflow:hidden;
  display:grid;
  grid-template-columns:repeat(auto-fill,minmax(290px,1fr));
  gap:10px;padding:12px;overflow-y:auto;
  align-content:start;
}
.card{
  background:var(--s2);border:1px solid var(--bd);border-radius:var(--rad);
  overflow:hidden;transition:border-color .18s,transform .18s;
  display:flex;flex-direction:column;
}
.card:hover{border-color:var(--bd2);transform:translateY(-1px);}
.card-img{
  height:130px;background:var(--s3);
  display:flex;align-items:center;justify-content:center;
  overflow:hidden;position:relative;
}
.card-img img{width:100%;height:100%;object-fit:cover;}
.card-img .no-img{color:var(--t3);font-size:.7rem;font-family:var(--mono);}
.card-rating{
  position:absolute;top:6px;right:6px;
  background:rgba(0,0,0,.75);border-radius:4px;
  padding:2px 7px;font-size:.72rem;color:var(--y);font-weight:600;
}
.card-body{padding:10px 12px;flex:1;display:flex;flex-direction:column;gap:5px;}
.card-name{font-weight:600;font-size:.88rem;color:var(--t1);
           white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
.card-cat{font-size:.65rem;color:var(--t3);letter-spacing:.5px;text-transform:uppercase;}
.card-row{display:flex;align-items:center;gap:6px;font-size:.72rem;color:var(--t2);}
.card-row .ico{width:13px;flex-shrink:0;color:var(--t3);}
.card-row a{color:var(--b);text-decoration:none;overflow:hidden;
            text-overflow:ellipsis;white-space:nowrap;}
.card-row a:hover{text-decoration:underline;}
.socials{display:flex;gap:4px;flex-wrap:wrap;margin-top:3px;}
.soc-tag{
  font-size:.62rem;padding:2px 7px;border-radius:3px;
  font-weight:600;border:1px solid;
}
.soc-fb{color:#4ade80;border-color:#166534;background:rgba(74,222,128,.08);}
.soc-ig{color:#f472b6;border-color:#831843;background:rgba(244,114,182,.08);}
.soc-tw{color:#38bdf8;border-color:#075985;background:rgba(56,189,248,.08);}
.soc-yt{color:#f87171;border-color:#7f1d1d;background:rgba(248,113,113,.08);}
.soc-tk{color:#a78bfa;border-color:#4c1d95;background:rgba(167,139,250,.08);}
.soc-li{color:#60a5fa;border-color:#1e3a5f;background:rgba(96,165,250,.08);}
.soc-wa{color:#4ade80;border-color:#14532d;background:rgba(74,222,128,.05);}
.card-footer{
  padding:7px 12px;border-top:1px solid var(--bd);
  display:flex;justify-content:space-between;align-items:center;
}
.badge{font-size:.6rem;padding:2px 7px;border-radius:3px;font-weight:700;}
.badge-green{background:rgba(0,255,136,.1);color:var(--g);border:1px solid rgba(0,255,136,.2);}
.badge-red{background:rgba(239,68,68,.1);color:var(--r);border:1px solid rgba(239,68,68,.2);}
.badge-blue{background:rgba(14,165,233,.1);color:var(--b);border:1px solid rgba(14,165,233,.2);}

/* grid controls */
.grid-ctrl{
  flex-shrink:0;padding:8px 14px;background:var(--s1);
  border-bottom:1px solid var(--bd);
  display:flex;align-items:center;gap:10px;flex-wrap:wrap;
}
.grid-ctrl span{font-size:.72rem;color:var(--t3);font-family:var(--mono);}

/* status bar */
.statusbar{
  flex-shrink:0;padding:4px 16px;background:#030506;
  border-top:1px solid var(--bd);
  display:flex;justify-content:space-between;
  font-family:var(--mono);font-size:.65rem;color:var(--t3);
}
</style>
</head>
<body>

<!-- HEADER -->
<div class="hdr">
  <div class="logo">
    <div class="logo-pip"></div>
    <div class="logo-text">
      <h1>PK LEADS</h1>
      <p>Pakistan Google Maps Business Scraper v3.0</p>
    </div>
  </div>
  <div class="hdr-stats">
    <div class="kpi"><span class="kpi-val" id="k-ext">0</span><span class="kpi-lbl">extracted</span></div>
    <div class="kpi"><span class="kpi-val" id="k-ph">0</span><span class="kpi-lbl">phones</span></div>
    <div class="kpi"><span class="kpi-val" id="k-em">0</span><span class="kpi-lbl">emails</span></div>
    <div class="kpi"><span class="kpi-val" id="k-soc">0</span><span class="kpi-lbl">social</span></div>
    <div class="kpi"><span class="kpi-val" id="k-img">0</span><span class="kpi-lbl">images</span></div>
    <div class="kpi"><span class="kpi-val" id="k-leads">0</span><span class="kpi-lbl">no-web leads</span></div>
  </div>
</div>

<div class="body">
<!-- SIDEBAR -->
<div class="sidebar">

  <!-- City -->
  <div class="field-group">
    <div class="field-label">City</div>
    <select id="city" onchange="onCityChange()">
      {% for city in cities %}<option>{{ city }}</option>{% endfor %}
    </select>
    <div class="chips" id="city-chips">
      {% for city in cities[:8] %}
      <button class="chip" onclick="setCity('{{city}}')">{{city[:3].upper()}}</button>
      {% endfor %}
    </div>
  </div>

  <!-- Area / Mall -->
  <div class="field-group">
    <div class="field-label">Location</div>
    <div class="area-tabs">
      <div class="area-tab on" id="tab-area" onclick="switchAreaTab('area')">📍 Area</div>
      <div class="area-tab" id="tab-mall" onclick="switchAreaTab('mall')">🏬 Mall</div>
    </div>
    <select id="area"></select>
  </div>

  <!-- Category -->
  <div class="field-group">
    <div class="field-label">Category</div>
    <input class="inp" type="text" id="category" value="restaurant" placeholder="Type or pick…">
    <div class="cat-scroll" id="cat-scroll">
      {% for grp, cats in cat_groups.items() %}
      <div class="cat-group-label">{{ grp }}</div>
      <div class="cat-grid">
        {% for cat in cats %}
        <button class="cat-btn {% if cat=='restaurant' %}on{% endif %}"
                onclick="pickCat('{{cat}}',this)">{{ cat }}</button>
        {% endfor %}
      </div>
      {% endfor %}
    </div>
  </div>

  <!-- Max Results -->
  <div class="field-group">
    <div class="field-label">Max Results (up to 200)</div>
    <input class="inp" type="number" id="max-r" value="20" min="1" max="200">
    <div class="chips">
      {% for n in [10,20,30,50,100,150,200] %}
      <button class="chip" onclick="document.getElementById('max-r').value='{{n}}'">{{n}}</button>
      {% endfor %}
    </div>
  </div>

  <!-- Options -->
  <div class="field-group">
    <div class="field-label">Options</div>
    <div class="toggle-row" onclick="document.getElementById('t-email').click()">
      <span class="toggle-label">📧 Deep email scan (visits websites)</span>
      <label class="toggle"><input type="checkbox" id="t-email"><span class="toggle-slider"></span></label>
    </div>
  </div>

  <!-- Filters -->
  <div class="field-group">
    <div class="field-label">Result Filters</div>
    <div class="filters">
      {% for fid,lbl in [('f-nw','🎯 No website only'),('f-em','📧 Has email'),('f-ph','📞 Has phone'),('f-soc','📱 Has social media'),('f-img','🖼️ Has image')] %}
      <div class="frow" onclick="tog('{{fid}}')">
        <input type="checkbox" id="{{fid}}" onchange="reloadGrid()">
        <label for="{{fid}}">{{lbl}}</label>
      </div>
      {% endfor %}
    </div>
  </div>

  <!-- Actions -->
  <button class="btn-go" id="btn-go" onclick="startScrape()">▶ START SCRAPING</button>
  <button class="btn-stop" id="btn-stop" onclick="stopScrape()" disabled>■ STOP</button>

  <!-- Export -->
  <div class="field-group">
    <div class="field-label">Export</div>
    <div class="exp-row">
      <select class="exp-fmt" id="exp-fmt">
        <option value="csv">CSV</option>
        <option value="xlsx">Excel</option>
      </select>
      <button class="btn-exp" id="btn-exp" onclick="doExport()" disabled>⬇ Export</button>
    </div>
  </div>

</div><!-- /sidebar -->

<!-- CONTENT -->
<div class="content">

  <!-- Progress -->
  <div class="prog-bar">
    <div class="prog-track"><div class="prog-fill" id="prog"></div></div>
    <div class="stat-strip">
      <div class="st">✅ <span class="v" id="s-ext" style="color:var(--g)">0</span></div>
      <div class="st">❌ <span class="v" id="s-fail" style="color:var(--r)">0</span> fail</div>
      <div class="st">📞 <span class="v" id="s-ph" style="color:var(--g)">0</span></div>
      <div class="st">📧 <span class="v" id="s-em" style="color:var(--b)">0</span></div>
      <div class="st">🌐 <span class="v" id="s-ws" style="color:var(--y)">0</span></div>
      <div class="st">📱 <span class="v" id="s-soc" style="color:var(--p)">0</span></div>
      <div class="st">🖼️ <span class="v" id="s-img" style="color:var(--b)">0</span></div>
      <div class="st">🎯 <span class="v" id="s-leads" style="color:var(--g2)">0</span> leads</div>
      <div class="st">⏱ <span class="v" id="s-time" style="color:var(--t3)">00:00</span></div>
      <div class="running-pill" id="rbadge"><div class="dot"></div>RUNNING</div>
    </div>
  </div>

  <!-- Tabs -->
  <div class="tab-bar">
    <div class="tab on"  onclick="switchTab('log')">LIVE LOG</div>
    <div class="tab"     onclick="switchTab('grid')">RESULTS CARDS</div>
  </div>

  <!-- Log -->
  <div class="pane on" id="pane-log">
    <div id="log-wrap"><div id="log"></div></div>
  </div>

  <!-- Grid -->
  <div class="pane" id="pane-grid">
    <div class="grid-ctrl">
      <span id="grid-cnt">0 results</span>
      <button class="chip" onclick="reloadGrid()">↻ Refresh</button>
    </div>
    <div id="grid-wrap"></div>
  </div>

</div><!-- /content -->
</div><!-- /body -->

<div class="statusbar">
  <span id="sb">Ready — configure and press START</span>
  <span>PK LEADS v3.0 &bull; Max 200 results</span>
</div>

<script>
// ── City / Area data ───────────────────────────────────────────
const DATA = {{ data | tojson }};
let areaMode = 'area'; // 'area' or 'mall'

function onCityChange(){
  refreshAreaSelect();
}
function setCity(c){
  document.getElementById('city').value = c;
  refreshAreaSelect();
}
function switchAreaTab(mode){
  areaMode = mode;
  document.getElementById('tab-area').classList.toggle('on', mode==='area');
  document.getElementById('tab-mall').classList.toggle('on', mode==='mall');
  refreshAreaSelect();
}
function refreshAreaSelect(){
  const city = document.getElementById('city').value;
  const d    = DATA[city] || {};
  const list = areaMode === 'mall' ? (d.malls||[]) : (d.areas||[]);
  document.getElementById('area').innerHTML =
    list.map(a=>`<option>${a}</option>`).join('');
}

// ── Category ───────────────────────────────────────────────────
function pickCat(c, el){
  document.getElementById('category').value = c;
  document.querySelectorAll('.cat-btn').forEach(b=>b.classList.remove('on'));
  el.classList.add('on');
}

// ── Filters ────────────────────────────────────────────────────
function tog(id){
  const cb = document.getElementById(id);
  cb.checked = !cb.checked;
  reloadGrid();
}

// ── Tabs ───────────────────────────────────────────────────────
function switchTab(t){
  ['log','grid'].forEach(n=>{
    document.getElementById(`pane-${n}`).classList.toggle('on', n===t);
  });
  document.querySelectorAll('.tab').forEach((el,i)=>{
    el.classList.toggle('on', (i===0&&t==='log')||(i===1&&t==='grid'));
  });
  if(t==='grid') reloadGrid();
}

// ── Log streaming ──────────────────────────────────────────────
const logEl = document.getElementById('log');
let sse = null;

function addLog(msg){
  if(msg==='ping') return;
  const d = document.createElement('div');
  if(/✅|OK:|COMPLETE|Done/.test(msg))      d.className='l-ok';
  else if(/ERROR|error|FATAL/.test(msg))    d.className='l-err';
  else if(/📞|📧|🌐|📱|🖼/.test(msg))      d.className='l-info';
  else if(/━|LEADS|Started|Search/.test(msg)) d.className='l-head';
  else if(/Scrolling|Found|listings/.test(msg)) d.className='l-warn';
  d.textContent = msg;
  logEl.appendChild(d);
  logEl.scrollTop = logEl.scrollHeight;
}

function startSSE(){
  if(sse) sse.close();
  sse = new EventSource('/logs');
  sse.onmessage = e => addLog(e.data);
}

// ── Status polling ─────────────────────────────────────────────
let maxT=20, pollT=null;
const fmt = s => String(Math.floor(s/60)).padStart(2,'0')+':'+String(s%60).padStart(2,'0');

function pollStatus(){
  fetch('/status').then(r=>r.json()).then(d=>{
    const ids = {
      's-ext':d.extracted,'s-fail':d.failed,'s-ph':d.has_phone,
      's-em':d.has_email,'s-ws':d.has_website,'s-soc':d.has_social,
      's-img':d.has_image,'s-leads':d.no_website,'s-time':fmt(d.elapsed),
      'k-ext':d.extracted,'k-ph':d.has_phone,'k-em':d.has_email,
      'k-soc':d.has_social,'k-img':d.has_image,'k-leads':d.no_website,
    };
    for(const [id,val] of Object.entries(ids))
      document.getElementById(id).textContent = val;
    document.getElementById('prog').style.width =
      Math.min(maxT>0?d.extracted/maxT:0,1)*100+'%';
    document.getElementById('rbadge').style.display = d.running?'flex':'none';
    document.getElementById('btn-go').disabled   = d.running;
    document.getElementById('btn-stop').disabled = !d.running;
    if(!d.running && d.extracted>0){
      document.getElementById('btn-exp').disabled = false;
      document.getElementById('prog').style.width = '100%';
    }
    if(!d.running && pollT){
      clearInterval(pollT); pollT=null;
      document.getElementById('sb').textContent =
        `Done — ${d.extracted} extracted · ${d.no_website} no-website leads · ${d.has_email} emails`;
    }
  }).catch(()=>{});
}

// ── Card grid ──────────────────────────────────────────────────
function socTag(name, val){
  if(!val||val==='N/A') return '';
  const cls = {Facebook:'soc-fb',Instagram:'soc-ig',Twitter:'soc-tw',
                YouTube:'soc-yt',TikTok:'soc-tk',LinkedIn:'soc-li',WhatsApp:'soc-wa'};
  const icons = {Facebook:'FB',Instagram:'IG',Twitter:'X ',YouTube:'YT',
                 TikTok:'TK',LinkedIn:'LI',WhatsApp:'WA'};
  return `<a href="${val}" target="_blank" class="soc-tag ${cls[name]||''}">${icons[name]||name}</a>`;
}

function makeCard(r, i){
  const hasImg = r.Has_Image === 'Yes';
  const imgHtml = hasImg
    ? `<img src="data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7"
            data-name="${r.Name.replace(/"/g,'')}" class="lazy-img">`
    : `<div class="no-img">No image</div>`;

  const socials = ['Facebook','Instagram','Twitter','YouTube','TikTok','LinkedIn','WhatsApp']
    .map(s=>socTag(s,r[s])).filter(Boolean).join('');

  const webBadge = r.Has_Website==='Yes'
    ? `<span class="badge badge-blue">🌐 Has Site</span>`
    : `<span class="badge badge-red">🎯 No Site</span>`;

  const ratingBadge = r.Rating!='N/A'
    ? `<div class="card-rating">⭐ ${r.Rating}</div>` : '';

  return `
  <div class="card">
    <div class="card-img">
      ${imgHtml}${ratingBadge}
    </div>
    <div class="card-body">
      <div class="card-name" title="${r.Name}">${r.Name}</div>
      <div class="card-cat">${r.Category} · ${r.Area}</div>
      ${r.Phone!='N/A' ? `<div class="card-row"><span class="ico">📞</span>${r.Phone}</div>` : ''}
      ${r.Email!='N/A' ? `<div class="card-row"><span class="ico">📧</span><a href="mailto:${r.Email}">${r.Email}</a></div>` : ''}
      ${r.Website!='N/A' ? `<div class="card-row"><span class="ico">🌐</span><a href="${r.Website}" target="_blank">${r.Website.replace(/https?:\/\//,'').slice(0,36)}</a></div>` : ''}
      ${r.Address!='N/A' ? `<div class="card-row"><span class="ico">📍</span>${r.Address.slice(0,55)}</div>` : ''}
      ${socials ? `<div class="socials">${socials}</div>` : ''}
    </div>
    <div class="card-footer">
      ${webBadge}
      ${r.Reviews!='N/A' ? `<span style="font-size:.65rem;color:var(--t3)">${r.Reviews} reviews</span>` : ''}
      <a href="${r.Maps_URL}" target="_blank" style="font-size:.65rem;color:var(--b)">Maps ↗</a>
    </div>
  </div>`;
}

function reloadGrid(){
  const nw  = document.getElementById('f-nw').checked?'1':'0';
  const em  = document.getElementById('f-em').checked?'1':'0';
  const ph  = document.getElementById('f-ph').checked?'1':'0';
  const soc = document.getElementById('f-soc').checked?'1':'0';
  const img = document.getElementById('f-img').checked?'1':'0';
  fetch(`/results?no_web=${nw}&email=${em}&phone=${ph}&social=${soc}&image=${img}`)
    .then(r=>r.json()).then(rows=>{
      document.getElementById('grid-cnt').textContent = rows.length + ' results';
      document.getElementById('grid-wrap').innerHTML = rows.map(makeCard).join('');
      // lazy load images
      document.querySelectorAll('.lazy-img').forEach(img=>{
        const name = img.dataset.name;
        if(!name) return;
        fetch(`/image/${encodeURIComponent(name)}`)
          .then(r=>r.json()).then(d=>{
            if(d.img) img.src = d.img;
          }).catch(()=>{});
      });
    });
}

// ── Actions ────────────────────────────────────────────────────
function startScrape(){
  const city     = document.getElementById('city').value;
  const area     = document.getElementById('area').value;
  const category = document.getElementById('category').value.trim();
  const maxR     = Math.min(parseInt(document.getElementById('max-r').value)||20, 200);
  const fetchEm  = document.getElementById('t-email').checked;
  if(!category){ alert('Please enter a category'); return; }
  maxT = maxR;
  logEl.innerHTML = '';
  document.getElementById('prog').style.width = '0%';
  document.getElementById('grid-wrap').innerHTML = '';
  document.getElementById('btn-exp').disabled = true;
  document.getElementById('sb').textContent = `Scraping: ${category} in ${area}, ${city}…`;
  startSSE();
  fetch('/start',{
    method:'POST', headers:{'Content-Type':'application/json'},
    body: JSON.stringify({city,area,category,max_results:maxR,fetch_emails:fetchEm})
  }).then(r=>r.json()).then(d=>{
    if(!d.ok){ alert(d.msg); return; }
    pollT = setInterval(pollStatus, 1500);
  });
}

function stopScrape(){
  fetch('/stop',{method:'POST'});
  document.getElementById('sb').textContent = 'Stopping…';
}

function doExport(){
  const fmt = document.getElementById('exp-fmt').value;
  window.location.href = `/export?fmt=${fmt}`;
}

// ── Init ───────────────────────────────────────────────────────
refreshAreaSelect();
</script>
</body>
</html>
"""

# ── ENTRY ─────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("="*55)
    print("  PK LEADS v3.0 — Pakistan Business Scraper")
    print("  Open in browser:  http://localhost:5000")
    print("="*55)
    app.run(debug=False, port=5000, threaded=True)