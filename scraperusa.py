#!/usr/bin/env python3
"""
Google Maps Business Scraper - USA
With Email Extraction from Business Websites
Python 3.11+

DEPENDENCIES:
pip install --upgrade pip
pip install customtkinter playwright pandas openpyxl
playwright install chromium

USAGE:
python scraper_usa.py
"""

import asyncio
import random
import threading
import time
import json
import re
from datetime import datetime
from typing import List, Dict, Optional
import urllib.parse

import customtkinter as ctk
import tkinter as tk
from tkinter import ttk, messagebox

import pandas as pd
from playwright.async_api import async_playwright

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

# ─── USA DATA ─────────────────────────────────────────────────────────────────

USA_DATA = {
    "New York": [
        "All New York", "Manhattan", "Brooklyn", "Queens", "Bronx",
        "Staten Island", "Harlem", "Flushing", "Long Island City",
        "Astoria", "Williamsburg", "Park Slope", "Bushwick"
    ],
    "California": [
        "All California", "Los Angeles", "San Francisco", "San Diego",
        "San Jose", "Sacramento", "Fresno", "Oakland", "Santa Ana",
        "Anaheim", "Riverside", "Stockton", "Irvine", "Long Beach"
    ],
    "Texas": [
        "All Texas", "Houston", "Dallas", "Austin", "San Antonio",
        "Fort Worth", "El Paso", "Arlington", "Corpus Christi",
        "Plano", "Laredo", "Lubbock", "Irving", "Garland"
    ],
    "Florida": [
        "All Florida", "Miami", "Orlando", "Tampa", "Jacksonville",
        "Fort Lauderdale", "St. Petersburg", "Hialeah", "Tallahassee",
        "Pembroke Pines", "Cape Coral", "Hollywood", "Gainesville"
    ],
    "Illinois": [
        "All Illinois", "Chicago", "Aurora", "Naperville", "Joliet",
        "Rockford", "Springfield", "Elgin", "Peoria", "Waukegan"
    ],
    "Pennsylvania": [
        "All Pennsylvania", "Philadelphia", "Pittsburgh", "Allentown",
        "Erie", "Reading", "Scranton", "Bethlehem", "Lancaster"
    ],
    "Ohio": [
        "All Ohio", "Columbus", "Cleveland", "Cincinnati", "Toledo",
        "Akron", "Dayton", "Parma", "Canton", "Youngstown"
    ],
    "Georgia": [
        "All Georgia", "Atlanta", "Augusta", "Columbus", "Savannah",
        "Athens", "Macon", "Roswell", "Albany", "Sandy Springs"
    ],
    "North Carolina": [
        "All North Carolina", "Charlotte", "Raleigh", "Greensboro",
        "Durham", "Winston-Salem", "Fayetteville", "Cary", "Wilmington"
    ],
    "Michigan": [
        "All Michigan", "Detroit", "Grand Rapids", "Warren", "Sterling Heights",
        "Ann Arbor", "Lansing", "Flint", "Dearborn", "Livonia"
    ],
    "Arizona": [
        "All Arizona", "Phoenix", "Tucson", "Mesa", "Chandler",
        "Scottsdale", "Gilbert", "Tempe", "Peoria", "Surprise"
    ],
    "Washington": [
        "All Washington", "Seattle", "Spokane", "Tacoma", "Vancouver",
        "Bellevue", "Kirkland", "Renton", "Redmond", "Everett"
    ],
    "New Jersey": [
        "All New Jersey", "Newark", "Jersey City", "Paterson", "Elizabeth",
        "Edison", "Woodbridge", "Lakewood", "Toms River", "Hamilton"
    ],
    "Virginia": [
        "All Virginia", "Virginia Beach", "Norfolk", "Chesapeake",
        "Richmond", "Newport News", "Alexandria", "Hampton", "Roanoke"
    ],
    "Massachusetts": [
        "All Massachusetts", "Boston", "Worcester", "Springfield",
        "Cambridge", "Lowell", "Brockton", "New Bedford", "Quincy"
    ],
    "Tennessee": [
        "All Tennessee", "Nashville", "Memphis", "Knoxville", "Chattanooga",
        "Clarksville", "Murfreesboro", "Franklin", "Jackson"
    ],
    "Colorado": [
        "All Colorado", "Denver", "Colorado Springs", "Aurora", "Fort Collins",
        "Lakewood", "Thornton", "Arvada", "Westminster", "Pueblo"
    ],
    "Nevada": [
        "All Nevada", "Las Vegas", "Henderson", "Reno", "North Las Vegas",
        "Sparks", "Carson City", "Summerlin", "Enterprise"
    ]
}

USA_CATEGORIES = [
    "restaurant", "cafe", "salon", "grocery store", "pharmacy",
    "gym", "school", "hotel", "bakery", "laundry",
    "plumber", "electrician", "dentist", "auto repair",
    "real estate", "law firm", "accounting", "insurance",
    "pet store", "flower shop", "jewelry store", "clothing store",
    "hardware store", "printing shop", "IT services", "web design",
    "cleaning service", "landscaping", "contractor", "moving company"
]


# ─── SCRAPER ──────────────────────────────────────────────────────────────────

class GoogleMapsScraper:

    def __init__(self):
        self.results = []
        self.is_running = False
        self.is_stopped = False
        self.page = None
        self.browser = None
        self.playwright = None
        self.stats = {'extracted': 0, 'failed': 0, 'duplicates': 0,
                      'emails_found': 0, 'start_time': None}

    async def init_browser(self):
        try:
            self.playwright = await async_playwright().start()
            self.browser = await self.playwright.chromium.launch(
                headless=False,
                args=['--no-sandbox', '--disable-blink-features=AutomationControlled']
            )
            self.page = await self.browser.new_page()
            await self.page.add_init_script("""
                Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
            """)
            # Second page for visiting business websites
            self.website_page = await self.browser.new_page()
            return True
        except Exception as e:
            print(f"Browser error: {e}")
            return False

    async def close_browser(self):
        try:
            if self.page: await self.page.close()
            if hasattr(self, 'website_page') and self.website_page:
                await self.website_page.close()
            if self.browser: await self.browser.close()
            if self.playwright: await self.playwright.stop()
        except:
            pass

    async def random_delay(self, min_sec=1, max_sec=2):
        await asyncio.sleep(random.uniform(min_sec, max_sec))

    def extract_emails_from_text(self, text: str) -> List[str]:
        """Extract all email addresses from text"""
        email_pattern = r'[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}'
        emails = re.findall(email_pattern, text)
        # Filter out common false positives
        blacklist = ['example.com', 'domain.com', 'email.com', 'yoursite.com',
                     'sentry.io', 'wix.com', 'squarespace.com', 'shopify.com',
                     '@2x', '.png', '.jpg', '.gif', '.svg']
        cleaned = []
        for email in emails:
            email = email.lower().strip()
            if not any(b in email for b in blacklist):
                if len(email) < 80 and '.' in email.split('@')[-1]:
                    cleaned.append(email)
        # Deduplicate while preserving order
        seen = set()
        unique = []
        for e in cleaned:
            if e not in seen:
                seen.add(e)
                unique.append(e)
        return unique

    async def extract_email_from_website(self, website_url: str, status_callback) -> str:
        """Visit a business website and extract email from contact/about pages"""
        if not website_url or website_url == 'N/A':
            return 'N/A'

        try:
            status_callback(f"  📧 Visiting website for email...")

            # Pages to check for emails (in priority order)
            contact_paths = ['', '/contact', '/contact-us', '/about', '/about-us',
                             '/reach-us', '/get-in-touch', '/info']

            base_url = website_url.rstrip('/')

            for path in contact_paths:
                if self.is_stopped:
                    break
                try:
                    url_to_visit = base_url + path
                    await self.website_page.goto(url_to_visit, timeout=15000,
                                                  wait_until='domcontentloaded')
                    await asyncio.sleep(1.5)

                    # Get page text
                    page_text = await self.website_page.evaluate(
                        '() => document.body ? document.body.innerText : ""'
                    )
                    page_html = await self.website_page.evaluate(
                        '() => document.documentElement ? document.documentElement.outerHTML : ""'
                    )

                    # Try text first
                    emails = self.extract_emails_from_text(page_text)
                    if not emails:
                        # Try HTML (catches mailto: links)
                        emails = self.extract_emails_from_text(page_html)

                    if emails:
                        status_callback(f"  ✉️ Found email: {emails[0]}")
                        return emails[0]

                except Exception:
                    continue

        except Exception as e:
            status_callback(f"  ⚠️ Website visit error: {str(e)[:40]}")

        return 'N/A'

    async def extract_website_from_html(self, page_html: str) -> str:
        website_patterns = [
            r'data-item-id=["\']authority["\'][^>]*href=["\']([^"\']+?)["\']',
            r'<a[^>]*href=["\'](https?://[^"\']+?)["\'][^>]*>.*?Website.*?</a>',
        ]
        for pattern in website_patterns:
            matches = re.findall(pattern, page_html, re.IGNORECASE | re.DOTALL)
            for match in matches:
                url = match[0] if isinstance(match, tuple) else match
                if 'google' not in url.lower() and 'maps' not in url.lower():
                    return url.split('?')[0]
        return 'N/A'

    async def extract_phone_from_text(self, text: str) -> str:
        """USA phone number patterns"""
        phone_patterns = [
            r'\+1[- ]?\(?\d{3}\)?[- ]?\d{3}[- ]?\d{4}',   # +1 (XXX) XXX-XXXX
            r'\(?\d{3}\)?[- .]?\d{3}[- .]?\d{4}',           # (XXX) XXX-XXXX
            r'\d{3}[- .]?\d{3}[- .]?\d{4}',                  # XXX-XXX-XXXX
            r'1[- ]?\d{3}[- ]?\d{3}[- ]?\d{4}'               # 1-XXX-XXX-XXXX
        ]
        for pattern in phone_patterns:
            matches = re.findall(pattern, text)
            if matches:
                phone = matches[0].strip()
                # Basic validation: must have 10+ digits
                digits = re.sub(r'\D', '', phone)
                if len(digits) >= 10:
                    return phone
        return 'N/A'

    async def extract_listings(self):
        listings = []
        selectors = [
            'a[href*="maps/place"]', 'a[href*="/place/"]',
            'a[role="article"]', 'div[role="article"] a'
        ]
        for selector in selectors:
            try:
                links = await self.page.query_selector_all(selector)
                if links:
                    for link in links:
                        try:
                            href = await link.get_attribute('href')
                            if href and ('/maps/place/' in href or '/place/' in href):
                                title = "Unknown"
                                for ts in ['[role="heading"]', 'h3', 'div[class*="font"]']:
                                    try:
                                        te = await link.query_selector(ts)
                                        if te:
                                            t = await te.inner_text()
                                            if t and t.strip():
                                                title = t.strip()
                                                break
                                    except:
                                        continue

                                rating = "N/A"
                                for rs in ['span[aria-label*="stars"]', 'div[class*="rating"]']:
                                    try:
                                        re_elem = await link.query_selector(rs)
                                        if re_elem:
                                            rt = await re_elem.get_attribute('aria-label')
                                            rating = rt if rt else await re_elem.inner_text()
                                            break
                                    except:
                                        continue

                                full_url = ('https://www.google.com' + href) if href.startswith('/') else href
                                listings.append({
                                    'url': full_url.split('?')[0],
                                    'title': title,
                                    'rating': rating
                                })
                        except:
                            continue
                    if listings:
                        break
            except:
                continue

        seen = set()
        unique = []
        for l in listings:
            if l['url'] not in seen:
                seen.add(l['url'])
                unique.append(l)
        return unique

    async def extract_business_details(self, url: str, status_callback,
                                        fetch_email: bool = True) -> Dict:
        data = {
            'Name': 'N/A', 'Address': 'N/A', 'Phone': 'N/A',
            'Email': 'N/A', 'Website': 'N/A', 'Has_Website': 'No',
            'Facebook': 'N/A', 'Instagram': 'N/A', 'Twitter': 'N/A',
            'Rating': 'N/A', 'Reviews': 'N/A', 'Category': 'N/A',
            'Plus_Code': 'N/A', 'Latitude': 'N/A', 'Longitude': 'N/A',
            'Opening_Hours': 'N/A', 'Verified': 'No'
        }

        try:
            await self.page.goto(url, timeout=30000)
            await self.random_delay(2, 3)

            # Name
            try:
                h1 = await self.page.query_selector('h1')
                if h1:
                    name = await h1.inner_text()
                    if name and name.strip():
                        data['Name'] = name.strip()
            except:
                pass

            if data['Name'] == 'N/A':
                try:
                    title = await self.page.title()
                    data['Name'] = title.replace(' - Google Maps', '').strip()
                except:
                    pass

            try:
                page_text = await self.page.evaluate('() => document.body.innerText')
                page_html = await self.page.evaluate('() => document.documentElement.outerHTML')
                lines = page_text.split('\n')

                # Website
                website = await self.extract_website_from_html(page_html)
                if website != 'N/A':
                    data['Website'] = website
                    data['Has_Website'] = 'Yes'
                else:
                    for line in lines:
                        if any(x in line.lower() for x in ['http://', 'https://', 'www.']):
                            if 'google' not in line.lower():
                                matches = re.findall(
                                    r'https?://(?:www\.)?[-a-zA-Z0-9@:%._+~#=]{1,256}\.[a-zA-Z]{2,6}\b(?:[-a-zA-Z0-9()@:%_+.~#?&/=]*)',
                                    line, re.IGNORECASE
                                )
                                for m in matches:
                                    if 'google' not in m.lower():
                                        data['Website'] = m.split('?')[0]
                                        data['Has_Website'] = 'Yes'
                                        break
                                if data['Website'] != 'N/A':
                                    break

                # Email directly on Maps page (rare but possible)
                direct_emails = self.extract_emails_from_text(page_text)
                if direct_emails:
                    data['Email'] = direct_emails[0]
                    self.stats['emails_found'] += 1

                # Phone (USA patterns)
                for line in lines:
                    phone = await self.extract_phone_from_text(line)
                    if phone != 'N/A':
                        data['Phone'] = phone
                        break

                # Social media
                social_patterns = {
                    'Facebook': r'(?:https?://)?(?:www\.)?facebook\.com/(?!sharer)[a-zA-Z0-9.]+',
                    'Instagram': r'(?:https?://)?(?:www\.)?instagram\.com/[a-zA-Z0-9_.]+',
                    'Twitter': r'(?:https?://)?(?:www\.)?(?:twitter|x)\.com/[a-zA-Z0-9_]+'
                }
                for social, pattern in social_patterns.items():
                    matches = re.findall(pattern, page_html, re.IGNORECASE)
                    if matches:
                        u = matches[0]
                        data[social] = ('https://' + u) if not u.startswith('http') else u

                # Address (USA keywords)
                addr_keywords = ['Street', 'St.', 'Avenue', 'Ave.', 'Road', 'Rd.',
                                  'Blvd', 'Drive', 'Dr.', 'Lane', 'Ln.', 'Court', 'Ct.',
                                  'Suite', 'Ste.', 'Floor', 'NY', 'CA', 'TX', 'FL', 'IL',
                                  'PA', 'OH', 'GA', 'NC', 'MI', 'AZ', 'WA', 'NJ', 'VA']
                for line in lines:
                    if any(kw in line for kw in addr_keywords) and 10 < len(line) < 120:
                        if data['Address'] == 'N/A' and 'phone' not in line.lower():
                            data['Address'] = line.strip()
                            break

                # Rating
                for pattern in [r'(\d+\.?\d*)\s*★', r'(\d+\.?\d*)\s*stars?']:
                    matches = re.findall(pattern, page_text, re.IGNORECASE)
                    if matches:
                        data['Rating'] = matches[0]
                        break

                # Reviews
                matches = re.findall(r'(\d+(?:,\d+)?)\s*reviews?', page_text, re.IGNORECASE)
                if matches:
                    data['Reviews'] = matches[0].replace(',', '')

                # Opening hours
                matches = re.findall(r'(?:open|hours?)[:\s]+(.*?)(?:\n|$)', page_text, re.IGNORECASE)
                if matches:
                    data['Opening_Hours'] = matches[0].strip()

                # Verified
                if 'verified' in page_text.lower():
                    data['Verified'] = 'Yes'

                # Plus code
                matches = re.findall(r'([A-Z0-9]{4,}\+[A-Z0-9]{2,})', page_text)
                if matches:
                    data['Plus_Code'] = matches[0]

            except Exception as e:
                status_callback(f"  ⚠️ Parsing error: {str(e)[:50]}")

            # Coordinates
            try:
                if '@' in url:
                    coords = url.split('@')[1].split(',')
                    if len(coords) >= 2:
                        data['Latitude'] = coords[0]
                        data['Longitude'] = coords[1]
            except:
                pass

            # ── EMAIL: visit website if not found yet ──────────────────────
            if data['Email'] == 'N/A' and data['Website'] != 'N/A' and fetch_email:
                email = await self.extract_email_from_website(data['Website'], status_callback)
                if email != 'N/A':
                    data['Email'] = email
                    self.stats['emails_found'] += 1

        except Exception as e:
            status_callback(f"  ❌ Error: {str(e)[:50]}")
            self.stats['failed'] += 1

        return data

    async def scrape(self, state: str, area: str, category: str, max_results: int,
                     fetch_emails: bool, status_callback, progress_callback):

        self.results = []
        self.is_running = True
        self.is_stopped = False
        self.stats = {'extracted': 0, 'failed': 0, 'duplicates': 0,
                      'emails_found': 0, 'start_time': time.time()}

        try:
            status_callback("=" * 60)
            status_callback("🚀 USA Google Maps Scraper Started")
            status_callback(f"🇺🇸 State: {state}")
            status_callback(f"📍 Area: {area if area else 'Entire State'}")
            status_callback(f"🏢 Category: {category}")
            status_callback(f"📧 Fetch Emails: {'Yes' if fetch_emails else 'No'}")
            status_callback(f"🔢 Target: {max_results} results")
            status_callback("=" * 60)

            status_callback("🔄 Initializing browser...")
            if not await self.init_browser():
                status_callback("❌ Failed to initialize browser")
                return

            # Build search query
            area_clean = area.replace("All ", "").strip() if area.startswith("All ") else area
            if area_clean and area_clean != state:
                search_query = f"{category} in {area_clean}, {state}, USA"
            else:
                search_query = f"{category} in {state}, USA"

            encoded = urllib.parse.quote(search_query)
            search_url = f"https://www.google.com/maps/search/{encoded}"

            status_callback(f"🔍 Searching: {search_query}")
            await self.page.goto(search_url, timeout=60000)
            await self.random_delay(3, 5)
            status_callback("⏳ Waiting for results...")
            await self.random_delay(4, 6)

            scroll_count = 0
            processed_urls = set()

            while len(self.results) < max_results and not self.is_stopped and scroll_count < 30:

                # Scroll the Maps sidebar
                try:
                    sidebar = await self.page.query_selector('div[role="feed"]')
                    if sidebar:
                        await sidebar.evaluate('el => el.scrollBy(0, 800)')
                    else:
                        await self.page.evaluate('window.scrollBy(0, 800)')
                except:
                    await self.page.evaluate('window.scrollBy(0, 800)')

                await self.random_delay(2, 3)
                listings = await self.extract_listings()

                if listings:
                    status_callback(f"📋 Found {len(listings)} listings")
                    new_listings = [l for l in listings if l['url'] not in processed_urls]

                    for listing in new_listings:
                        if len(self.results) >= max_results or self.is_stopped:
                            break

                        processed_urls.add(listing['url'])
                        status_callback(f"\n📌 [{len(self.results)+1}/{max_results}] {listing['title'][:60]}")

                        details = await self.extract_business_details(
                            listing['url'], status_callback, fetch_emails
                        )

                        if details['Name'] == 'N/A' and listing['title'] != 'Unknown':
                            details['Name'] = listing['title']
                        if details['Rating'] == 'N/A' and listing['rating'] != 'N/A':
                            details['Rating'] = listing['rating']

                        details['State'] = state
                        details['Area'] = area_clean
                        details['Category'] = category

                        self.results.append(details)
                        self.stats['extracted'] += 1

                        # Summary
                        status_callback(f"   ✅ {details['Name'][:50]}")
                        if details['Phone'] != 'N/A':
                            status_callback(f"   📞 {details['Phone']}")
                        if details['Email'] != 'N/A':
                            status_callback(f"   📧 {details['Email']}")
                        if details['Website'] != 'N/A':
                            status_callback(f"   🌐 {details['Website'][:50]}")
                        if details['Address'] != 'N/A':
                            status_callback(f"   📍 {details['Address'][:60]}")

                        progress_callback(len(self.results), max_results)

                        if len(self.results) < max_results and not self.is_stopped:
                            status_callback("   ↩️ Back to results...")
                            await self.page.go_back()
                            await self.random_delay(2, 3)

                    if not new_listings:
                        scroll_count += 1
                    else:
                        scroll_count = 0
                else:
                    scroll_count += 1
                    status_callback(f"📜 Scrolling for more... ({scroll_count}/30)")

            # Final stats
            elapsed = time.time() - self.stats['start_time']
            status_callback("\n" + "=" * 60)
            status_callback("✅ SCRAPING COMPLETE")
            status_callback(f"⏱️  Time: {elapsed:.1f}s")
            status_callback(f"✅  Extracted: {self.stats['extracted']}")
            status_callback(f"❌  Failed: {self.stats['failed']}")
            emails_found = sum(1 for r in self.results if r['Email'] != 'N/A')
            websites_found = sum(1 for r in self.results if r['Website'] != 'N/A')
            phones_found = sum(1 for r in self.results if r['Phone'] != 'N/A')
            no_website = sum(1 for r in self.results if r['Has_Website'] == 'No')
            status_callback(f"📧  Emails Found: {emails_found}/{len(self.results)}")
            status_callback(f"🌐  Has Website: {websites_found}/{len(self.results)}")
            status_callback(f"📞  Has Phone: {phones_found}/{len(self.results)}")
            status_callback(f"🎯  No Website Leads: {no_website}/{len(self.results)}")
            status_callback("=" * 60)

        except Exception as e:
            status_callback(f"❌ ERROR: {str(e)}")
        finally:
            await self.close_browser()
            self.is_running = False

    def stop(self):
        self.is_stopped = True


# ─── GUI ──────────────────────────────────────────────────────────────────────

class ScraperGUI:

    def __init__(self):
        self.window = ctk.CTk()
        self.window.title("🇺🇸 Google Maps Business Scraper - USA")
        self.window.geometry("1450x950")
        self.scraper = GoogleMapsScraper()
        self.scrape_thread = None
        self.setup_ui()

    def setup_ui(self):
        self.window.grid_columnconfigure(0, weight=1)
        self.window.grid_rowconfigure(1, weight=1)

        # Title
        title_frame = ctk.CTkFrame(self.window, height=65, fg_color="#1a1a2e")
        title_frame.grid(row=0, column=0, sticky="ew")
        ctk.CTkLabel(
            title_frame,
            text="🇺🇸 Google Maps Business Scraper — USA (with Email Finder)",
            font=ctk.CTkFont(size=22, weight="bold"),
            text_color="white"
        ).pack(pady=18)

        # Main container
        main = ctk.CTkFrame(self.window)
        main.grid(row=1, column=0, sticky="nsew", padx=15, pady=15)
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(2, weight=1)

        # ── Controls ─────────────────────────────────────────────────────────
        ctrl = ctk.CTkFrame(main)
        ctrl.grid(row=0, column=0, sticky="ew", padx=10, pady=5)
        ctrl.grid_columnconfigure((0, 1, 2, 3), weight=1)

        # State
        sf = ctk.CTkFrame(ctrl, fg_color="transparent")
        sf.grid(row=0, column=0, padx=10, pady=10)
        ctk.CTkLabel(sf, text="🇺🇸 State:", font=ctk.CTkFont(size=14, weight="bold")).pack()
        self.state_var = ctk.StringVar(value="California")
        self.state_dropdown = ctk.CTkComboBox(
            sf, values=list(USA_DATA.keys()),
            variable=self.state_var, width=210,
            command=self.on_state_change
        )
        self.state_dropdown.pack(pady=5)

        # Area
        af = ctk.CTkFrame(ctrl, fg_color="transparent")
        af.grid(row=0, column=1, padx=10, pady=10)
        ctk.CTkLabel(af, text="📍 City / Area:", font=ctk.CTkFont(size=14, weight="bold")).pack()
        self.area_var = ctk.StringVar(value="All California")
        self.area_dropdown = ctk.CTkComboBox(
            af, values=USA_DATA["California"],
            variable=self.area_var, width=210
        )
        self.area_dropdown.pack(pady=5)

        # Category
        cf = ctk.CTkFrame(ctrl, fg_color="transparent")
        cf.grid(row=0, column=2, padx=10, pady=10)
        ctk.CTkLabel(cf, text="🏢 Business Type:", font=ctk.CTkFont(size=14, weight="bold")).pack()
        self.category_var = ctk.StringVar(value="restaurant")
        ctk.CTkEntry(cf, textvariable=self.category_var, width=210).pack(pady=5)
        qcat = ctk.CTkFrame(cf, fg_color="transparent")
        qcat.pack()
        for i, cat in enumerate(USA_CATEGORIES[:8]):
            btn = ctk.CTkButton(qcat, text=cat, width=85, height=24,
                                command=lambda c=cat: self.category_var.set(c))
            btn.grid(row=i // 4, column=i % 4, padx=1, pady=1)

        # Max results
        rf = ctk.CTkFrame(ctrl, fg_color="transparent")
        rf.grid(row=0, column=3, padx=10, pady=10)
        ctk.CTkLabel(rf, text="🔢 Max Results:", font=ctk.CTkFont(size=14, weight="bold")).pack()
        self.results_var = ctk.StringVar(value="20")
        ctk.CTkEntry(rf, textvariable=self.results_var, width=210).pack(pady=5)
        qres = ctk.CTkFrame(rf, fg_color="transparent")
        qres.pack()
        for i, n in enumerate(["5", "10", "20", "30", "50", "100"]):
            btn = ctk.CTkButton(qres, text=n, width=45, height=26,
                                command=lambda x=n: self.results_var.set(x))
            btn.grid(row=0, column=i, padx=2)

        # ── Options row ───────────────────────────────────────────────────────
        opt_frame = ctk.CTkFrame(ctrl, fg_color="transparent")
        opt_frame.grid(row=1, column=0, columnspan=2, padx=10, pady=5, sticky="w")

        self.fetch_email_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            opt_frame,
            text="📧 Fetch emails by visiting business websites (recommended)",
            variable=self.fetch_email_var,
            font=ctk.CTkFont(size=13)
        ).pack(side="left", padx=5)

        self.no_website_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            opt_frame,
            text="🎯 Show only NO-WEBSITE businesses",
            variable=self.no_website_var,
            font=ctk.CTkFont(size=13)
        ).pack(side="left", padx=15)

        self.email_only_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            opt_frame,
            text="✉️ Show only leads WITH email",
            variable=self.email_only_var,
            font=ctk.CTkFont(size=13)
        ).pack(side="left", padx=15)

        # ── Buttons ───────────────────────────────────────────────────────────
        btn_frame = ctk.CTkFrame(ctrl, fg_color="transparent")
        btn_frame.grid(row=1, column=2, columnspan=2, pady=10)

        self.start_btn = ctk.CTkButton(btn_frame, text="▶ Start Scraping",
                                       command=self.start_scraping,
                                       fg_color="#28a745", width=170, height=40)
        self.start_btn.pack(side="left", padx=8)

        self.stop_btn = ctk.CTkButton(btn_frame, text="⏹ Stop",
                                      command=self.stop_scraping,
                                      fg_color="#dc3545", width=100, height=40, state="disabled")
        self.stop_btn.pack(side="left", padx=8)

        exp_sub = ctk.CTkFrame(btn_frame, fg_color="transparent")
        exp_sub.pack(side="left", padx=8)
        self.export_var = ctk.StringVar(value="CSV")
        ctk.CTkComboBox(exp_sub, values=["CSV", "Excel", "JSON"],
                        variable=self.export_var, width=90, height=35).pack(side="left", padx=2)
        self.export_btn = ctk.CTkButton(exp_sub, text="📥 Export",
                                        command=self.export_data,
                                        fg_color="#17a2b8", width=85, height=35, state="disabled")
        self.export_btn.pack(side="left", padx=2)

        # ── Progress ──────────────────────────────────────────────────────────
        prog = ctk.CTkFrame(main)
        prog.grid(row=1, column=0, sticky="ew", padx=10, pady=5)

        self.progress_bar = ctk.CTkProgressBar(prog, height=18)
        self.progress_bar.pack(fill="x", padx=10, pady=5)
        self.progress_bar.set(0)

        stats_row = ctk.CTkFrame(prog, fg_color="transparent")
        stats_row.pack(fill="x", padx=10)
        self.extracted_label = ctk.CTkLabel(stats_row, text="✅ Extracted: 0")
        self.extracted_label.pack(side="left", padx=8)
        self.failed_label = ctk.CTkLabel(stats_row, text="❌ Failed: 0")
        self.failed_label.pack(side="left", padx=8)
        self.email_label = ctk.CTkLabel(stats_row, text="📧 Emails: 0", text_color="#5bc0de")
        self.email_label.pack(side="left", padx=8)
        self.leads_label = ctk.CTkLabel(stats_row, text="🎯 No-Website: 0", text_color="#f0ad4e")
        self.leads_label.pack(side="left", padx=8)
        self.time_label = ctk.CTkLabel(stats_row, text="⏱️ 00:00")
        self.time_label.pack(side="right", padx=8)

        # ── Content area ──────────────────────────────────────────────────────
        content = ctk.CTkFrame(main)
        content.grid(row=2, column=0, sticky="nsew", padx=10, pady=5)
        content.grid_columnconfigure(0, weight=1)
        content.grid_columnconfigure(1, weight=2)
        content.grid_rowconfigure(0, weight=1)

        # Log
        log_frame = ctk.CTkFrame(content)
        log_frame.grid(row=0, column=0, sticky="nsew", padx=5)
        log_frame.grid_columnconfigure(0, weight=1)
        log_frame.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(log_frame, text="📋 Live Log",
                     font=ctk.CTkFont(size=15, weight="bold")).grid(row=0, column=0, padx=10, pady=5, sticky="w")
        self.status_text = ctk.CTkTextbox(log_frame, wrap="word", font=ctk.CTkFont(size=11))
        self.status_text.grid(row=1, column=0, sticky="nsew", padx=10, pady=5)

        # Results table
        preview_frame = ctk.CTkFrame(content)
        preview_frame.grid(row=0, column=1, sticky="nsew", padx=5)
        preview_frame.grid_columnconfigure(0, weight=1)
        preview_frame.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(preview_frame, text="📊 Results Preview",
                     font=ctk.CTkFont(size=15, weight="bold")).grid(row=0, column=0, padx=10, pady=5, sticky="w")

        tree_frame = ctk.CTkFrame(preview_frame)
        tree_frame.grid(row=1, column=0, sticky="nsew", padx=10, pady=5)
        tree_frame.grid_columnconfigure(0, weight=1)
        tree_frame.grid_rowconfigure(0, weight=1)

        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Treeview", background="#2b2b2b", foreground="white",
                         fieldbackground="#2b2b2b", rowheight=26)
        style.configure("Treeview.Heading", background="#1a1a1a", foreground="white", relief="flat")
        style.map("Treeview", background=[("selected", "#1a1a2e")])

        cols = ("Name", "Phone", "Email", "Website", "Address", "Rating")
        self.tree = ttk.Treeview(tree_frame, columns=cols, show="headings", height=18)
        widths = {"Name": 160, "Phone": 120, "Email": 200, "Website": 170, "Address": 200, "Rating": 60}
        for col in cols:
            self.tree.heading(col, text=col)
            self.tree.column(col, width=widths[col])

        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(tree_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")

        # Status bar
        status_bar = ctk.CTkFrame(main, height=30)
        status_bar.grid(row=3, column=0, sticky="ew", padx=10, pady=3)
        self.status_label = ctk.CTkLabel(status_bar, text="✨ Ready — Select state, city and business type")
        self.status_label.pack(side="left", padx=10)
        self.count_label = ctk.CTkLabel(status_bar, text="📌 Total: 0")
        self.count_label.pack(side="right", padx=10)

    def on_state_change(self, choice):
        areas = USA_DATA.get(choice, [])
        self.area_dropdown.configure(values=areas)
        self.area_var.set(areas[0] if areas else "")

    def update_status(self, message):
        def _update():
            ts = datetime.now().strftime("%H:%M:%S")
            self.status_text.insert("end", f"[{ts}] {message}\n")
            self.status_text.see("end")
        self.window.after(0, _update)

    def update_progress(self, current, total):
        def _update():
            self.progress_bar.set(current / total if total > 0 else 0)
            self.extracted_label.configure(text=f"✅ Extracted: {self.scraper.stats['extracted']}")
            self.failed_label.configure(text=f"❌ Failed: {self.scraper.stats['failed']}")
            emails = sum(1 for r in self.scraper.results if r.get('Email', 'N/A') != 'N/A')
            no_web = sum(1 for r in self.scraper.results if r.get('Has_Website') == 'No')
            self.email_label.configure(text=f"📧 Emails: {emails}")
            self.leads_label.configure(text=f"🎯 No-Website: {no_web}")
            if self.scraper.stats['start_time']:
                elapsed = int(time.time() - self.scraper.stats['start_time'])
                self.time_label.configure(text=f"⏱️ {elapsed//60:02d}:{elapsed%60:02d}")
            self.count_label.configure(text=f"📌 Total: {len(self.scraper.results)}")
            self.update_preview()
        self.window.after(0, _update)

    def get_filtered_results(self):
        results = self.scraper.results
        if self.no_website_var.get():
            results = [r for r in results if r.get('Has_Website') == 'No']
        if self.email_only_var.get():
            results = [r for r in results if r.get('Email', 'N/A') != 'N/A']
        return results

    def update_preview(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        for r in self.get_filtered_results()[-30:]:
            name = (r['Name'][:28] + "...") if len(r['Name']) > 28 else r['Name']
            email = r.get('Email', 'N/A')
            website = r['Website'] if r['Website'] != 'N/A' else "❌ No website"
            addr = (r['Address'][:30] + "...") if len(r['Address']) > 30 else r['Address']
            self.tree.insert("", "end", values=(name, r['Phone'], email, website, addr, r['Rating']))

    def toggle_buttons(self, scraping):
        if scraping:
            self.start_btn.configure(state="disabled")
            self.stop_btn.configure(state="normal")
            self.export_btn.configure(state="disabled")
        else:
            self.start_btn.configure(state="normal")
            self.stop_btn.configure(state="disabled")
            if self.scraper.results:
                self.export_btn.configure(state="normal")

    def run_scraper(self):
        try:
            state = self.state_var.get().strip()
            area = self.area_var.get().strip()
            category = self.category_var.get().strip()
            fetch_emails = self.fetch_email_var.get()
            try:
                max_results = int(self.results_var.get())
            except:
                max_results = 20
            if not state or not category:
                self.update_status("❌ Please fill state and category")
                self.toggle_buttons(False)
                return
            asyncio.run(self.scraper.scrape(
                state, area, category, max_results, fetch_emails,
                self.update_status, self.update_progress
            ))
        except Exception as e:
            self.update_status(f"❌ Error: {str(e)}")
        finally:
            self.window.after(0, lambda: self.toggle_buttons(False))

    def start_scraping(self):
        self.status_text.delete("1.0", "end")
        self.progress_bar.set(0)
        self.toggle_buttons(True)
        self.scrape_thread = threading.Thread(target=self.run_scraper, daemon=True)
        self.scrape_thread.start()

    def stop_scraping(self):
        self.scraper.stop()
        self.update_status("⏹ Stopping...")

    def export_data(self):
        results = self.get_filtered_results()
        if not results:
            messagebox.showwarning("No Data", "No results match current filters!")
            return

        export_format = self.export_var.get()
        try:
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            state = self.state_var.get().replace(" ", "_")
            area = self.area_var.get().replace(" ", "_")
            cat = self.category_var.get().replace(" ", "_")
            filename = f"USA_{state}_{area}_{cat}_{ts}"

            df = pd.DataFrame(results)
            col_order = ['Name', 'State', 'Area', 'Category', 'Phone', 'Email',
                         'Website', 'Has_Website', 'Facebook', 'Instagram', 'Twitter',
                         'Rating', 'Reviews', 'Address', 'Plus_Code',
                         'Latitude', 'Longitude', 'Opening_Hours', 'Verified']
            existing = [c for c in col_order if c in df.columns]
            df = df[existing]

            if export_format == "CSV":
                df.to_csv(f"{filename}.csv", index=False, encoding='utf-8-sig')
                msg = f"CSV saved: {filename}.csv"
            elif export_format == "Excel":
                df.to_excel(f"{filename}.xlsx", index=False, engine='openpyxl')
                msg = f"Excel saved: {filename}.xlsx"
            else:
                with open(f"{filename}.json", 'w', encoding='utf-8') as f:
                    json.dump(results, f, ensure_ascii=False, indent=2)
                msg = f"JSON saved: {filename}.json"

            emails = sum(1 for r in results if r.get('Email', 'N/A') != 'N/A')
            phones = sum(1 for r in results if r['Phone'] != 'N/A')
            no_web = sum(1 for r in results if r.get('Has_Website') == 'No')

            self.update_status(f"✅ {msg}")
            messagebox.showinfo("Export Successful",
                                f"{msg}\n\n"
                                f"📊 Total Records: {len(df)}\n"
                                f"📧 With Email: {emails}\n"
                                f"📞 With Phone: {phones}\n"
                                f"🎯 No Website: {no_web}")
        except Exception as e:
            messagebox.showerror("Export Error", f"Failed:\n{str(e)}")

    def run(self):
        self.window.mainloop()


def main():
    app = ScraperGUI()
    app.run()


if __name__ == "__main__":
    main()