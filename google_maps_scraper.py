#!/usr/bin/env python3
"""
Google Maps Business Scraper for Karachi, Pakistan
ENHANCED VERSION - Better Website & Data Extraction
Python 3.11+

DEPENDENCIES INSTALLATION:
pip install --upgrade pip
pip install customtkinter playwright pandas openpyxl
playwright install chromium

USAGE:
python maps_scraper_enhanced.py
"""

import asyncio
import random
import threading
import time
import json
import re
from datetime import datetime
from typing import List, Dict
import urllib.parse

# GUI imports
import customtkinter as ctk
import tkinter as tk
from tkinter import ttk, messagebox

# Data handling
import pandas as pd

# Web scraping
from playwright.async_api import async_playwright

# Configure CustomTkinter
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")


class GoogleMapsScraper:
    """Enhanced scraper with better website extraction"""
    
    def __init__(self):
        self.results = []
        self.is_running = False
        self.is_stopped = False
        self.page = None
        self.browser = None
        self.playwright = None
        self.stats = {'extracted': 0, 'failed': 0, 'duplicates': 0, 'start_time': None}
        
    async def init_browser(self):
        """Initialize browser"""
        try:
            self.playwright = await async_playwright().start()
            self.browser = await self.playwright.chromium.launch(
                headless=False,
                args=['--no-sandbox', '--disable-blink-features=AutomationControlled']
            )
            self.page = await self.browser.new_page()
            
            # Add script to help with website detection
            await self.page.add_init_script("""
                Object.defineProperty(navigator, 'webdriver', {
                    get: () => undefined
                });
            """)
            
            return True
        except Exception as e:
            print(f"Browser error: {e}")
            return False
            
    async def close_browser(self):
        """Close browser"""
        try:
            if self.page:
                await self.page.close()
            if self.browser:
                await self.browser.close()
            if self.playwright:
                await self.playwright.stop()
        except:
            pass
            
    async def random_delay(self, min_sec=1, max_sec=2):
        """Random delay"""
        await asyncio.sleep(random.uniform(min_sec, max_sec))
        
    async def extract_website_from_text(self, text: str) -> str:
        """Extract website URL from text using regex"""
        # Common URL patterns
        url_patterns = [
            r'https?://(?:www\.)?[-a-zA-Z0-9@:%._\+~#=]{1,256}\.[a-zA-Z0-9()]{1,6}\b(?:[-a-zA-Z0-9()@:%_\+.~#?&//=]*)',
            r'(?:www\.)[-a-zA-Z0-9@:%._\+~#=]{1,256}\.[a-zA-Z0-9()]{1,6}\b(?:[-a-zA-Z0-9()@:%_\+.~#?&//=]*)',
            r'[-a-zA-Z0-9@:%._\+~#=]{1,256}\.(com|org|edu|pk|net|gov|pk)(?:[-a-zA-Z0-9()@:%_\+.~#?&//=]*)'
        ]
        
        for pattern in url_patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            if matches:
                url = matches[0]
                if isinstance(url, tuple):
                    url = ''.join(url)
                if not url.startswith('http'):
                    url = 'https://' + url
                # Filter out Google domains
                if 'google' not in url.lower() and 'maps' not in url.lower():
                    return url
        return "N/A"
        
    async def extract_phone_from_text(self, text: str) -> str:
        """Extract phone numbers from text"""
        # Pakistan phone number patterns
        phone_patterns = [
            r'\+92[- ]?\d{3}[- ]?\d{7}',
            r'03\d{2}[- ]?\d{7}',
            r'021[- ]?\d{8}',
            r'\(\d{3}\)\s?\d{3}[- ]?\d{4}',
            r'\d{4}[- ]?\d{7}'
        ]
        
        for pattern in phone_patterns:
            matches = re.findall(pattern, text)
            if matches:
                return matches[0].replace(' ', '').replace('-', '')
        return "N/A"
        
    async def extract_listings(self):
        """Extract all listing URLs from current page"""
        listings = []
        
        # Find all place links with multiple selectors
        selectors = [
            'a[href*="maps/place"]',
            'a[href*="/place/"]',
            'a[role="article"]',
            'div[role="article"] a'
        ]
        
        for selector in selectors:
            try:
                links = await self.page.query_selector_all(selector)
                if links and len(links) > 0:
                    for link in links:
                        try:
                            href = await link.get_attribute('href')
                            if href and ('/maps/place/' in href or '/place/' in href):
                                # Get the title/name
                                title_selectors = [
                                    '[role="heading"]',
                                    'h3',
                                    'div[class*="font"]',
                                    'div[class*="title"]',
                                    'span[class*="name"]'
                                ]
                                
                                title = "Unknown"
                                for title_sel in title_selectors:
                                    try:
                                        title_elem = await link.query_selector(title_sel)
                                        if title_elem:
                                            title = await title_elem.inner_text()
                                            if title and len(title.strip()) > 0:
                                                break
                                    except:
                                        continue
                                
                                # Get rating if available
                                rating = "N/A"
                                rating_selectors = [
                                    'span[aria-label*="stars"]',
                                    'div[class*="rating"]',
                                    'span[class*="star"]'
                                ]
                                
                                for rating_sel in rating_selectors:
                                    try:
                                        rating_elem = await link.query_selector(rating_sel)
                                        if rating_elem:
                                            rating_text = await rating_elem.get_attribute('aria-label')
                                            if rating_text:
                                                rating = rating_text
                                            else:
                                                rating = await rating_elem.inner_text()
                                            break
                                    except:
                                        continue
                                
                                # Build full URL
                                if href.startswith('/'):
                                    full_url = 'https://www.google.com' + href
                                else:
                                    full_url = href
                                
                                listings.append({
                                    'url': full_url.split('?')[0],  # Clean URL
                                    'title': title.strip() if title else "Unknown",
                                    'rating': rating
                                })
                        except:
                            continue
                    
                    if listings:
                        break
            except:
                continue
        
        # Remove duplicates by URL
        unique_listings = []
        seen_urls = set()
        for listing in listings:
            if listing['url'] not in seen_urls:
                seen_urls.add(listing['url'])
                unique_listings.append(listing)
        
        return unique_listings
        
    async def extract_business_details(self, url: str, status_callback) -> Dict:
        """Extract all details from a business page"""
        
        data = {
            'Name': 'N/A',
            'Address': 'N/A',
            'Phone': 'N/A',
            'Website': 'N/A',
            'Facebook': 'N/A',
            'Instagram': 'N/A',
            'Twitter': 'N/A',
            'Rating': 'N/A',
            'Reviews': 'N/A',
            'Category': 'N/A',
            'Plus_Code': 'N/A',
            'Latitude': 'N/A',
            'Longitude': 'N/A',
            'Opening_Hours': 'N/A',
            'Verified': 'No',
            'Years_in_Business': 'N/A'
        }
        
        try:
            # Navigate to business page
            status_callback(f"  📄 Opening business page...")
            await self.page.goto(url, timeout=30000)
            await self.random_delay(2, 3)
            
            # Get page title as fallback name
            try:
                title = await self.page.title()
                if 'Google Maps' not in title:
                    data['Name'] = title.replace(' - Google Maps', '').strip()
            except:
                pass
            
            # Try to get name from h1 (most reliable)
            try:
                h1 = await self.page.query_selector('h1')
                if h1:
                    name = await h1.inner_text()
                    if name and len(name.strip()) > 0:
                        data['Name'] = name.strip()
            except:
                pass
            
            # Get all page content for text parsing
            try:
                page_text = await self.page.evaluate('() => document.body.innerText')
                page_html = await self.page.evaluate('() => document.documentElement.outerHTML')
                
                # Split into lines for processing
                lines = page_text.split('\n')
                
                # Extract website using multiple methods
                # Method 1: Look for website links in HTML
                website_patterns = [
                    r'<a[^>]*href=["\'](https?://[^"\']+?)["\'][^>]*>.*?Website.*?</a>',
                    r'<a[^>]*href=["\'](https?://[^"\']+?)["\'][^>]*>.*?www\..*?</a>',
                    r'data-item-id=["\']authority["\'][^>]*href=["\']([^"\']+?)["\']'
                ]
                
                for pattern in website_patterns:
                    matches = re.findall(pattern, page_html, re.IGNORECASE | re.DOTALL)
                    for match in matches:
                        url_match = match
                        if isinstance(url_match, tuple):
                            url_match = url_match[0]
                        if 'google' not in url_match.lower() and 'maps' not in url_match.lower():
                            data['Website'] = url_match.split('?')[0]
                            break
                    if data['Website'] != 'N/A':
                        break
                
                # Method 2: Extract from text if not found
                if data['Website'] == 'N/A':
                    for line in lines:
                        if any(x in line.lower() for x in ['http://', 'https://', 'www.']):
                            if 'google' not in line.lower() and 'maps' not in line.lower():
                                website = await self.extract_website_from_text(line)
                                if website != 'N/A':
                                    data['Website'] = website
                                    break
                
                # Extract phone numbers
                for line in lines:
                    phone = await self.extract_phone_from_text(line)
                    if phone != 'N/A':
                        data['Phone'] = phone
                        break
                
                # Extract social media links
                social_patterns = {
                    'Facebook': r'(?:https?://)?(?:www\.)?facebook\.com/[a-zA-Z0-9.]+',
                    'Instagram': r'(?:https?://)?(?:www\.)?instagram\.com/[a-zA-Z0-9_.]+',
                    'Twitter': r'(?:https?://)?(?:www\.)?twitter\.com/[a-zA-Z0-9_]+'
                }
                
                for social, pattern in social_patterns.items():
                    matches = re.findall(pattern, page_text, re.IGNORECASE)
                    if matches:
                        url = matches[0]
                        if not url.startswith('http'):
                            url = 'https://' + url
                        data[social] = url.split('?')[0]
                
                # Extract address
                address_keywords = ['Karachi', 'Sindh', 'Pakistan', 'Road', 'Street', 'Block']
                for line in lines:
                    if any(keyword in line for keyword in address_keywords) and len(line) > 15:
                        if data['Address'] == 'N/A' and 'phone' not in line.lower():
                            data['Address'] = line.strip()
                
                # Extract rating
                rating_patterns = [
                    r'(\d+\.?\d*)\s*★',
                    r'★\s*(\d+\.?\d*)',
                    r'(\d+\.?\d*)\s*stars?',
                    r'rating[:\s]+(\d+\.?\d*)'
                ]
                
                for pattern in rating_patterns:
                    matches = re.findall(pattern, page_text, re.IGNORECASE)
                    if matches:
                        data['Rating'] = matches[0]
                        break
                
                # Extract review count
                review_patterns = [
                    r'(\d+(?:,\d+)?)\s*reviews?',
                    r'reviews?[:\s]+(\d+(?:,\d+)?)'
                ]
                
                for pattern in review_patterns:
                    matches = re.findall(pattern, page_text, re.IGNORECASE)
                    if matches:
                        data['Reviews'] = matches[0].replace(',', '')
                        break
                
                # Extract category
                category_keywords = ['school', 'hospital', 'restaurant', 'gym', 'clinic', 'bakery', 'salon', 'pharmacy']
                for line in lines:
                    line_lower = line.lower()
                    for keyword in category_keywords:
                        if keyword in line_lower and len(line) < 50:
                            data['Category'] = line.strip()
                            break
                    if data['Category'] != 'N/A':
                        break
                
                # Extract opening hours
                hours_pattern = r'(?:open|hours?|timings?)[:\s]+(.*?)(?:\n|$)'
                matches = re.findall(hours_pattern, page_text, re.IGNORECASE)
                if matches:
                    data['Opening_Hours'] = matches[0].strip()
                
                # Check if verified
                if 'verified' in page_text.lower() or 'claim' in page_text.lower():
                    data['Verified'] = 'Yes'
                
                # Extract plus code
                plus_pattern = r'([A-Z0-9]{4,}\+[A-Z0-9]{2,})'
                matches = re.findall(plus_pattern, page_text)
                if matches:
                    data['Plus_Code'] = matches[0]
                
                # Extract years in business (if available)
                year_pattern = r'(\d+)\s*(?:years?|yrs?)\s*(?:in business|established)'
                matches = re.findall(year_pattern, page_text, re.IGNORECASE)
                if matches:
                    data['Years_in_Business'] = matches[0]
                    
            except Exception as e:
                status_callback(f"  ⚠️ Text parsing error: {str(e)[:50]}")
            
            # Get coordinates from URL
            try:
                if '@' in url:
                    coords = url.split('@')[1].split(',')
                    if len(coords) >= 2:
                        data['Latitude'] = coords[0]
                        data['Longitude'] = coords[1]
            except:
                pass
            
        except Exception as e:
            status_callback(f"  ❌ Error extracting: {str(e)[:50]}")
            
        return data
        
    async def scrape(self, area: str, category: str, max_results: int, 
                    status_callback, progress_callback):
        """Main scraping function"""
        
        self.results = []
        self.is_running = True
        self.is_stopped = False
        self.stats = {'extracted': 0, 'failed': 0, 'duplicates': 0, 'start_time': time.time()}
        
        try:
            status_callback("=" * 60)
            status_callback("🚀 Google Maps Scraper Started")
            status_callback(f"📍 Area: {area}")
            status_callback(f"🏢 Category: {category}")
            status_callback(f"🔢 Target: {max_results} results")
            status_callback("=" * 60)
            
            # Initialize browser
            status_callback("🔄 Initializing browser...")
            if not await self.init_browser():
                status_callback("❌ Failed to initialize browser")
                return
            
            # Construct search URL
            search_query = f"{category} in {area}, Karachi"
            encoded_query = urllib.parse.quote(search_query)
            search_url = f"https://www.google.com/maps/search/{encoded_query}"
            
            status_callback(f"🔍 Searching: {search_query}")
            await self.page.goto(search_url, timeout=60000)
            await self.random_delay(3, 4)
            
            # Wait for results to load
            status_callback("⏳ Loading results...")
            await self.random_delay(5, 7)
            
            # Scroll to load more results
            scroll_count = 0
            previous_count = 0
            processed_urls = set()
            
            while len(self.results) < max_results and not self.is_stopped and scroll_count < 30:
                
                # Scroll down
                await self.page.evaluate('window.scrollBy(0, 800)')
                await self.random_delay(2, 3)
                
                # Get current listings
                listings = await self.extract_listings()
                
                if len(listings) > 0:
                    status_callback(f"📋 Found {len(listings)} total listings")
                    
                    # Process new listings
                    new_listings = [l for l in listings if l['url'] not in processed_urls]
                    
                    for i, listing in enumerate(new_listings):
                        if len(self.results) >= max_results or self.is_stopped:
                            break
                        
                        processed_urls.add(listing['url'])
                        
                        # Extract details
                        status_callback(f"\n📌 Processing {len(self.results)+1}/{max_results}:")
                        status_callback(f"   🏷️ {listing['title'][:70]}")
                        
                        details = await self.extract_business_details(listing['url'], status_callback)
                        
                        # Use title from listing if name is N/A
                        if details['Name'] == 'N/A' and listing['title'] != 'Unknown':
                            details['Name'] = listing['title']
                        
                        # Use rating from listing if available
                        if details['Rating'] == 'N/A' and listing['rating'] != 'N/A':
                            details['Rating'] = listing['rating']
                        
                        self.results.append(details)
                        self.stats['extracted'] += 1
                        
                        # Show extracted data summary
                        status_callback(f"   ✅ Name: {details['Name'][:50]}")
                        if details['Website'] != 'N/A':
                            status_callback(f"   🌐 Website: {details['Website'][:50]}")
                        if details['Phone'] != 'N/A':
                            status_callback(f"   📞 Phone: {details['Phone']}")
                        if details['Rating'] != 'N/A':
                            status_callback(f"   ⭐ Rating: {details['Rating']}")
                        
                        progress_callback(len(self.results), max_results)
                        
                        # Go back to search results
                        if len(self.results) < max_results and not self.is_stopped:
                            status_callback(f"   ↩️ Going back to results...")
                            await self.page.go_back()
                            await self.random_delay(2, 3)
                    
                    # Check if we got new listings
                    if len(new_listings) == 0:
                        scroll_count += 1
                        status_callback(f"📜 No new listings found ({scroll_count}/30)")
                    else:
                        scroll_count = 0
                else:
                    scroll_count += 1
                    status_callback(f"📜 No listings found, scrolling ({scroll_count}/30)")
                
                previous_count = len(listings)
            
            # Final statistics
            elapsed = time.time() - self.stats['start_time']
            status_callback("\n" + "=" * 60)
            status_callback("✅ SCRAPING COMPLETED")
            status_callback(f"⏱️ Time: {elapsed:.1f} seconds")
            status_callback(f"✅ Extracted: {self.stats['extracted']}")
            status_callback(f"❌ Failed: {self.stats['failed']}")
            status_callback(f"🔄 Duplicates: {self.stats['duplicates']}")
            status_callback(f"📊 Total: {len(self.results)}")
            
            # Show website extraction stats
            websites_found = sum(1 for r in self.results if r['Website'] != 'N/A')
            status_callback(f"🌐 Websites Found: {websites_found}/{len(self.results)}")
            
            phones_found = sum(1 for r in self.results if r['Phone'] != 'N/A')
            status_callback(f"📞 Phones Found: {phones_found}/{len(self.results)}")
            
            status_callback("=" * 60)
            
        except Exception as e:
            status_callback(f"❌ ERROR: {str(e)}")
        finally:
            await self.close_browser()
            self.is_running = False
            
    def stop(self):
        self.is_stopped = True


class ScraperGUI:
    """GUI Application"""
    
    def __init__(self):
        self.window = ctk.CTk()
        self.window.title("Google Maps Scraper - Karachi")
        self.window.geometry("1300x850")
        
        self.scraper = GoogleMapsScraper()
        self.scrape_thread = None
        self.setup_ui()
        
    def setup_ui(self):
        """Setup user interface"""
        
        # Configure grid
        self.window.grid_columnconfigure(0, weight=1)
        self.window.grid_rowconfigure(1, weight=1)
        
        # Title
        title_frame = ctk.CTkFrame(self.window, height=60, fg_color="#1a1a1a")
        title_frame.grid(row=0, column=0, sticky="ew")
        
        title_label = ctk.CTkLabel(
            title_frame,
            text="🗺️ Google Maps Business Scraper - Karachi (Enhanced)",
            font=ctk.CTkFont(size=24, weight="bold")
        )
        title_label.pack(pady=15)
        
        # Main container
        main_container = ctk.CTkFrame(self.window)
        main_container.grid(row=1, column=0, sticky="nsew", padx=15, pady=15)
        main_container.grid_columnconfigure(0, weight=1)
        main_container.grid_rowconfigure(2, weight=1)
        
        # Control Panel
        control_panel = ctk.CTkFrame(main_container)
        control_panel.grid(row=0, column=0, sticky="ew", padx=10, pady=5)
        control_panel.grid_columnconfigure((0, 1, 2, 3), weight=1)
        
        # Area
        area_frame = ctk.CTkFrame(control_panel, fg_color="transparent")
        area_frame.grid(row=0, column=0, padx=5, pady=10)
        
        ctk.CTkLabel(area_frame, text="📍 Area:", font=ctk.CTkFont(size=14, weight="bold")).pack()
        
        self.area_var = ctk.StringVar(value="Gulistan-e-Johar")
        areas = ["DHA", "Clifton", "Gulshan-e-Iqbal", "Gulistan-e-Johar", "Saddar", 
                 "Korangi", "Nazimabad", "Malir", "North Karachi", "Shah Faisal",
                 "Landhi", "Lyari", "Gulberg", "Federal B Area", "Johar Town",
                 "University Road", "Rashid Minhas Road", "Shahrah-e-Faisal"]
        
        area_dropdown = ctk.CTkComboBox(area_frame, values=areas, variable=self.area_var, width=200)
        area_dropdown.pack(pady=5)
        
        # Category
        cat_frame = ctk.CTkFrame(control_panel, fg_color="transparent")
        cat_frame.grid(row=0, column=1, padx=5, pady=10)
        
        ctk.CTkLabel(cat_frame, text="🏢 Category:", font=ctk.CTkFont(size=14, weight="bold")).pack()
        
        self.category_var = ctk.StringVar(value="school")
        category_entry = ctk.CTkEntry(cat_frame, textvariable=self.category_var, width=200)
        category_entry.pack(pady=5)
        
        # Quick categories
        quick_frame = ctk.CTkFrame(cat_frame, fg_color="transparent")
        quick_frame.pack()
        categories = ["school", "hospital", "restaurant", "gym", "clinic", "bakery", 
                     "salon", "pharmacy", "hotel", "cafe", "bank", "supermarket"]
        for i, cat in enumerate(categories[:6]):
            btn = ctk.CTkButton(quick_frame, text=cat, width=55, height=28,
                              command=lambda c=cat: self.category_var.set(c))
            btn.grid(row=0, column=i, padx=2, pady=1)
        
        for i, cat in enumerate(categories[6:]):
            btn = ctk.CTkButton(quick_frame, text=cat, width=55, height=28,
                              command=lambda c=cat: self.category_var.set(c))
            btn.grid(row=1, column=i, padx=2, pady=1)
        
        # Max Results
        res_frame = ctk.CTkFrame(control_panel, fg_color="transparent")
        res_frame.grid(row=0, column=2, padx=5, pady=10)
        
        ctk.CTkLabel(res_frame, text="🔢 Max Results:", font=ctk.CTkFont(size=14, weight="bold")).pack()
        
        self.results_var = ctk.StringVar(value="10")
        results_entry = ctk.CTkEntry(res_frame, textvariable=self.results_var, width=200)
        results_entry.pack(pady=5)
        
        # Quick results
        quick_res = ctk.CTkFrame(res_frame, fg_color="transparent")
        quick_res.pack()
        for i, num in enumerate(["5", "10", "20", "30", "50", "100"]):
            btn = ctk.CTkButton(quick_res, text=num, width=45, height=28,
                              command=lambda n=num: self.results_var.set(n))
            btn.grid(row=0, column=i, padx=2)
        
        # Buttons
        btn_frame = ctk.CTkFrame(control_panel, fg_color="transparent")
        btn_frame.grid(row=0, column=3, padx=5, pady=10)
        
        ctk.CTkLabel(btn_frame, text="⚡ Actions:", font=ctk.CTkFont(size=14, weight="bold")).pack()
        
        self.start_btn = ctk.CTkButton(btn_frame, text="▶ Start", command=self.start_scraping,
                                      fg_color="#28a745", width=160, height=35)
        self.start_btn.pack(pady=2)
        
        self.stop_btn = ctk.CTkButton(btn_frame, text="⏹ Stop", command=self.stop_scraping,
                                     fg_color="#dc3545", width=160, height=35, state="disabled")
        self.stop_btn.pack(pady=2)
        
        # Export
        export_frame = ctk.CTkFrame(btn_frame, fg_color="transparent")
        export_frame.pack(pady=2)
        
        self.export_var = ctk.StringVar(value="CSV")
        export_dropdown = ctk.CTkComboBox(export_frame, values=["CSV", "Excel", "JSON"], 
                                         variable=self.export_var, width=100, height=30)
        export_dropdown.pack(side="left", padx=2)
        
        self.export_btn = ctk.CTkButton(export_frame, text="Export", command=self.export_data,
                                      fg_color="#17a2b8", width=55, height=30, state="disabled")
        self.export_btn.pack(side="left", padx=2)
        
        # Progress
        progress_frame = ctk.CTkFrame(main_container)
        progress_frame.grid(row=1, column=0, sticky="ew", padx=10, pady=5)
        
        self.progress_bar = ctk.CTkProgressBar(progress_frame, height=20)
        self.progress_bar.pack(fill="x", padx=10, pady=5)
        self.progress_bar.set(0)
        
        # Stats
        stats_frame = ctk.CTkFrame(progress_frame, fg_color="transparent")
        stats_frame.pack(fill="x", padx=10, pady=2)
        
        self.extracted_label = ctk.CTkLabel(stats_frame, text="✅ Extracted: 0")
        self.extracted_label.pack(side="left", padx=5)
        
        self.failed_label = ctk.CTkLabel(stats_frame, text="❌ Failed: 0")
        self.failed_label.pack(side="left", padx=5)
        
        self.duplicates_label = ctk.CTkLabel(stats_frame, text="🔄 Duplicates: 0")
        self.duplicates_label.pack(side="left", padx=5)
        
        self.time_label = ctk.CTkLabel(stats_frame, text="⏱️ Time: 00:00")
        self.time_label.pack(side="right", padx=5)
        
        # Main content
        content_frame = ctk.CTkFrame(main_container)
        content_frame.grid(row=2, column=0, sticky="nsew", padx=10, pady=5)
        content_frame.grid_columnconfigure(0, weight=1)
        content_frame.grid_columnconfigure(1, weight=1)
        content_frame.grid_rowconfigure(0, weight=1)
        
        # Status log
        log_frame = ctk.CTkFrame(content_frame)
        log_frame.grid(row=0, column=0, sticky="nsew", padx=5)
        log_frame.grid_columnconfigure(0, weight=1)
        log_frame.grid_rowconfigure(1, weight=1)
        
        ctk.CTkLabel(log_frame, text="📋 Status Log", font=ctk.CTkFont(size=16, weight="bold")).grid(row=0, column=0, padx=10, pady=5, sticky="w")
        
        self.status_text = ctk.CTkTextbox(log_frame, wrap="word", font=ctk.CTkFont(size=12))
        self.status_text.grid(row=1, column=0, sticky="nsew", padx=10, pady=5)
        
        # Results preview
        preview_frame = ctk.CTkFrame(content_frame)
        preview_frame.grid(row=0, column=1, sticky="nsew", padx=5)
        preview_frame.grid_columnconfigure(0, weight=1)
        preview_frame.grid_rowconfigure(1, weight=1)
        
        ctk.CTkLabel(preview_frame, text="📊 Results Preview", font=ctk.CTkFont(size=16, weight="bold")).grid(row=0, column=0, padx=10, pady=5, sticky="w")
        
        # Treeview
        tree_frame = ctk.CTkFrame(preview_frame)
        tree_frame.grid(row=1, column=0, sticky="nsew", padx=10, pady=5)
        tree_frame.grid_columnconfigure(0, weight=1)
        tree_frame.grid_rowconfigure(0, weight=1)
        
        # Style for treeview
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Treeview", 
                        background="#2b2b2b",
                        foreground="white",
                        fieldbackground="#2b2b2b",
                        rowheight=28)
        style.configure("Treeview.Heading", 
                        background="#1a1a1a",
                        foreground="white",
                        relief="flat")
        style.map("Treeview", background=[("selected", "#1a5fb4")])
        
        self.tree = ttk.Treeview(tree_frame, columns=("Name", "Phone", "Website", "Rating"), 
                                 show="headings", height=15)
        self.tree.heading("Name", text="Business Name")
        self.tree.heading("Phone", text="Phone")
        self.tree.heading("Website", text="Website")
        self.tree.heading("Rating", text="Rating")
        
        self.tree.column("Name", width=200)
        self.tree.column("Phone", width=120)
        self.tree.column("Website", width=200)
        self.tree.column("Rating", width=70)
        
        vsb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(tree_frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns")
        hsb.grid(row=1, column=0, sticky="ew")
        
        # Status bar
        status_bar = ctk.CTkFrame(main_container, height=30)
        status_bar.grid(row=3, column=0, sticky="ew", padx=10, pady=5)
        
        self.status_label = ctk.CTkLabel(status_bar, text="✨ Ready")
        self.status_label.pack(side="left", padx=10)
        
        self.count_label = ctk.CTkLabel(status_bar, text="📌 Total: 0")
        self.count_label.pack(side="right", padx=10)
        
    def update_status(self, message):
        def _update():
            timestamp = datetime.now().strftime("%H:%M:%S")
            self.status_text.insert("end", f"[{timestamp}] {message}\n")
            self.status_text.see("end")
        self.window.after(0, _update)
        
    def update_progress(self, current, total):
        def _update():
            self.progress_bar.set(current / total if total > 0 else 0)
            self.extracted_label.configure(text=f"✅ Extracted: {self.scraper.stats['extracted']}")
            self.failed_label.configure(text=f"❌ Failed: {self.scraper.stats['failed']}")
            self.duplicates_label.configure(text=f"🔄 Duplicates: {self.scraper.stats['duplicates']}")
            
            if self.scraper.stats['start_time']:
                elapsed = int(time.time() - self.scraper.stats['start_time'])
                self.time_label.configure(text=f"⏱️ Time: {elapsed//60:02d}:{elapsed%60:02d}")
            
            self.count_label.configure(text=f"📌 Total: {len(self.scraper.results)}")
            self.update_preview()
        self.window.after(0, _update)
        
    def update_preview(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        for result in self.scraper.results[-20:]:
            name = result['Name'][:35] + "..." if len(result['Name']) > 35 else result['Name']
            website = result['Website'][:30] + "..." if len(result['Website']) > 30 and result['Website'] != 'N/A' else result['Website']
            
            self.tree.insert("", "end", values=(
                name,
                result['Phone'],
                website,
                result['Rating']
            ))
            
    def toggle_buttons(self, scraping):
        if scraping:
            self.start_btn.configure(state="disabled")
            self.stop_btn.configure(state="normal")
            self.export_btn.configure(state="disabled")
        else:
            self.start_btn.configure(state="normal")
            self.stop_btn.configure(state="disabled")
            if len(self.scraper.results) > 0:
                self.export_btn.configure(state="normal")
                
    def run_scraper(self):
        try:
            area = self.area_var.get()
            category = self.category_var.get().strip().lower()
            
            try:
                max_results = int(self.results_var.get())
            except:
                max_results = 10
            
            if not category:
                self.update_status("❌ Please enter a category")
                self.toggle_buttons(False)
                return
            
            asyncio.run(self.scraper.scrape(area, category, max_results, self.update_status, self.update_progress))
            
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
        if not self.scraper.results:
            messagebox.showwarning("No Data", "No results to export!")
            return
            
        export_format = self.export_var.get()
        
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            area = self.area_var.get().replace(" ", "_")
            category = self.category_var.get().replace(" ", "_")
            filename = f"karachi_{area}_{category}_{timestamp}"
            
            df = pd.DataFrame(self.scraper.results)
            
            # Reorder columns for better readability
            column_order = ['Name', 'Phone', 'Website', 'Facebook', 'Instagram', 'Twitter',
                           'Rating', 'Reviews', 'Category', 'Address', 'Plus_Code',
                           'Latitude', 'Longitude', 'Opening_Hours', 'Verified', 
                           'Years_in_Business']
            
            # Only include columns that exist
            existing_columns = [col for col in column_order if col in df.columns]
            df = df[existing_columns]
            
            if export_format == "CSV":
                df.to_csv(f"{filename}.csv", index=False, encoding='utf-8-sig')
                msg = f"CSV saved: {filename}.csv"
            elif export_format == "Excel":
                df.to_excel(f"{filename}.xlsx", index=False, engine='openpyxl')
                msg = f"Excel saved: {filename}.xlsx"
            else:  # JSON
                with open(f"{filename}.json", 'w', encoding='utf-8') as f:
                    json.dump(self.scraper.results, f, ensure_ascii=False, indent=2)
                msg = f"JSON saved: {filename}.json"
            
            # Show statistics
            websites = sum(1 for r in self.scraper.results if r['Website'] != 'N/A')
            phones = sum(1 for r in self.scraper.results if r['Phone'] != 'N/A')
            
            self.update_status(f"✅ {msg}")
            messagebox.showinfo("Export Successful", 
                              f"{msg}\n\n"
                              f"📊 Records: {len(df)}\n"
                              f"🌐 Websites found: {websites}\n"
                              f"📞 Phones found: {phones}")
            
        except Exception as e:
            messagebox.showerror("Error", f"Export failed:\n{str(e)}")
            
    def run(self):
        self.window.mainloop()


def main():
    app = ScraperGUI()
    app.run()


if __name__ == "__main__":
    main()