#!/usr/bin/env python3
"""Kmart Australia bedding and home-styling product scraper.

Install (already used by the other scrapers in this folder):
    pip install playwright pandas openpyxl
    playwright install chromium

Examples:
    python kmart_australia_scraper.py --category bedding --max-products 20
    python kmart_australia_scraper.py --category home-styling
    python kmart_australia_scraper.py --category all --headless

The script writes one Excel workbook (Products and Reviews sheets), plus CSV files.
It only reads public product pages. Please use a considerate delay and comply with
Kmart's terms and robots policy.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urljoin, urlsplit, urlunsplit

import pandas as pd
from playwright.async_api import Page, TimeoutError as PlaywrightTimeoutError, async_playwright


BASE_URL = "https://www.kmart.com.au"
CATEGORY_URLS = {
    "bedding": [
        f"{BASE_URL}/category/home-and-living/bedding/",
    ],
    "home-styling": [
        f"{BASE_URL}/category/home-and-living/home-decor/",
        f"{BASE_URL}/category/home-and-living/rugs/",
        f"{BASE_URL}/category/home-and-living/lighting/",
        f"{BASE_URL}/category/home-and-living/furniture/",
        f"{BASE_URL}/category/home-and-living/storage-and-organisation/",
    ],
}

PRODUCT_COLUMNS = [
    "name", "sku", "brand", "category", "subcategory", "price_aud",
    "original_price_aud", "currency", "rating", "review_count", "availability",
    "seller", "marketplace", "description", "colour", "size", "material",
    "dimensions", "variants", "main_image_url", "all_image_urls", "product_url",
    "scraped_at_utc",
]
REVIEW_COLUMNS = ["sku", "product_url", "author", "rating", "title", "text", "date"]


def clean(value: Any) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def number(value: Any) -> float | None:
    if value in (None, ""):
        return None
    match = re.search(r"\d+(?:[.,]\d+)?", clean(value).replace(",", ""))
    return float(match.group()) if match else None


def canonical_url(url: str) -> str:
    parts = urlsplit(urljoin(BASE_URL, url))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def walk_json(value: Any) -> Iterable[dict[str, Any]]:
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from walk_json(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk_json(child)


def first(*values: Any) -> Any:
    return next((v for v in values if v not in (None, "", [], {})), "")


async def text_of(page: Page, selectors: list[str]) -> str:
    for selector in selectors:
        try:
            locator = page.locator(selector).first
            if await locator.count():
                value = clean(await locator.inner_text(timeout=1500))
                if value:
                    return value
        except Exception:
            pass
    return ""


async def accept_cookies(page: Page) -> None:
    for label in ("Accept all", "Accept All", "Accept cookies", "I agree"):
        try:
            button = page.get_by_role("button", name=re.compile(label, re.I)).first
            if await button.count() and await button.is_visible():
                await button.click(timeout=1500)
                return
        except Exception:
            pass


async def goto(page: Page, url: str, attempts: int = 3) -> bool:
    for attempt in range(1, attempts + 1):
        try:
            response = await page.goto(url, wait_until="domcontentloaded", timeout=60_000)
            await page.wait_for_timeout(1800)
            body = (await page.locator("body").inner_text(timeout=5000)).lower()
            if response and response.status >= 400:
                raise RuntimeError(f"HTTP {response.status}")
            if "access denied" in body or "reference #" in body and len(body) < 3000:
                raise RuntimeError("anti-bot page received")
            return True
        except Exception as exc:
            print(f"  attempt {attempt}/{attempts} failed: {clean(exc)}")
            await page.wait_for_timeout(attempt * 4000)
    return False


async def discover_products(page: Page, category_url: str, limit: int) -> list[str]:
    print(f"Discovering: {category_url}")
    if not await goto(page, category_url):
        return []
    await accept_cookies(page)
    found: set[str] = set()
    unchanged = 0

    for _ in range(120):
        hrefs = await page.locator('a[href*="/product/"]').evaluate_all(
            "els => els.map(e => e.href)"
        )
        before = len(found)
        found.update(canonical_url(h) for h in hrefs if "/product/" in h)
        if limit and len(found) >= limit:
            break

        clicked = False
        for pattern in (r"load more", r"show more", r"view more"):
            try:
                button = page.get_by_role("button", name=re.compile(pattern, re.I)).last
                if await button.count() and await button.is_visible():
                    await button.click(timeout=2500)
                    clicked = True
                    await page.wait_for_timeout(1700)
                    break
            except Exception:
                pass
        if not clicked:
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            await page.wait_for_timeout(1300)

        unchanged = unchanged + 1 if len(found) == before else 0
        if unchanged >= 5:
            break

    urls = sorted(found)
    print(f"  found {len(urls)} product URLs")
    return urls[:limit] if limit else urls


async def json_ld(page: Page) -> list[dict[str, Any]]:
    values: list[dict[str, Any]] = []
    for raw in await page.locator('script[type="application/ld+json"]').all_text_contents():
        try:
            parsed = json.loads(raw)
            values.extend(walk_json(parsed))
        except (json.JSONDecodeError, TypeError):
            pass
    return values


async def product_images(page: Page, product_name: str, structured: dict[str, Any]) -> list[str]:
    candidates: list[str] = []
    image = structured.get("image", [])
    if isinstance(image, str):
        candidates.append(image)
    elif isinstance(image, list):
        candidates.extend(i.get("url", "") if isinstance(i, dict) else i for i in image)

    dom_images = await page.locator("main img, img").evaluate_all(
        """els => els.map(i => ({src:i.currentSrc || i.src, alt:i.alt || ''}))"""
    )
    name_words = set(re.findall(r"[a-z0-9]+", product_name.lower()))
    for item in dom_images:
        url, alt = item.get("src", ""), item.get("alt", "")
        overlap = name_words.intersection(re.findall(r"[a-z0-9]+", alt.lower()))
        if url and (len(overlap) >= 2 or "/product" in url.lower() or "productimages" in url.lower()):
            candidates.append(url)

    output: list[str] = []
    for candidate in candidates:
        candidate = canonical_url(candidate) if candidate.startswith("/") else candidate
        if candidate.startswith("http") and candidate not in output:
            output.append(candidate)
    return output


async def scrape_reviews(page: Page, sku: str, url: str, structured: dict[str, Any]) -> list[dict[str, Any]]:
    reviews: list[dict[str, Any]] = []
    raw_reviews = structured.get("review", [])
    if isinstance(raw_reviews, dict):
        raw_reviews = [raw_reviews]
    for review in raw_reviews if isinstance(raw_reviews, list) else []:
        author = review.get("author", "")
        if isinstance(author, dict):
            author = author.get("name", "")
        rating = review.get("reviewRating", {})
        reviews.append({
            "sku": sku, "product_url": url, "author": clean(author),
            "rating": number(rating.get("ratingValue") if isinstance(rating, dict) else rating),
            "title": clean(review.get("name")), "text": clean(review.get("reviewBody")),
            "date": clean(review.get("datePublished")),
        })

    # Visible review-card fallback. Kmart may lazy-load these after the section is opened.
    if not reviews:
        for label in (r"ratings and reviews", r"reviews"):
            try:
                control = page.get_by_text(re.compile(label, re.I), exact=False).first
                if await control.count():
                    await control.scroll_into_view_if_needed()
                    await control.click(timeout=1500)
                    await page.wait_for_timeout(1200)
                    break
            except Exception:
                pass
        cards = page.locator('[data-testid*="review" i], [class*="review-card" i], article:has([aria-label*="star" i])')
        for index in range(min(await cards.count(), 100)):
            card = cards.nth(index)
            text = clean(await card.inner_text())
            if len(text) < 15:
                continue
            aria = " ".join(await card.locator('[aria-label*="star" i]').get_attribute("aria-label") or "" for _ in [0])
            reviews.append({"sku": sku, "product_url": url, "author": "", "rating": number(aria),
                            "title": "", "text": text, "date": ""})
    return reviews


async def scrape_product(page: Page, url: str, category: str) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    if not await goto(page, url):
        return None, []
    nodes = await json_ld(page)
    product = next((n for n in nodes if str(n.get("@type", "")).lower() == "product"), {})
    offer = product.get("offers", {})
    if isinstance(offer, list):
        offer = offer[0] if offer else {}
    aggregate = product.get("aggregateRating", {}) or {}

    name = clean(first(product.get("name"), await text_of(page, ["main h1", "h1"])))
    if not name:
        print("  skipped: no product name")
        return None, []
    body_raw = await page.locator("body").inner_text()
    body = clean(body_raw)
    sku_text = first(product.get("sku"), product.get("mpn"), re.search(r"SKU\s*:\s*([A-Z0-9_-]+)", body, re.I))
    sku = clean(sku_text.group(1) if hasattr(sku_text, "group") else sku_text)
    price_text = first(offer.get("price") if isinstance(offer, dict) else "",
                       await text_of(page, ['[itemprop="price"]', '[data-testid*="price" i]', 'main [class*="price" i]']))
    images = await product_images(page, name, product)
    rating = number(first(aggregate.get("ratingValue"), await text_of(page, ['[data-testid*="rating" i]'])))
    review_count = number(first(aggregate.get("reviewCount"), aggregate.get("ratingCount")))
    if review_count is None:
        match = re.search(r"(?:reviews?|ratings?)\s*\(?\s*(\d[\d,]*)\s*\)?|\((\d[\d,]*)\)", body, re.I)
        review_count = number(first(*(match.groups() if match else [])))

    description = clean(first(product.get("description"), await text_of(page, [
        '[data-testid*="description" i]', 'section:has(h2:text-is("Description"))',
        'div:has(> h2:text-is("Description"))'
    ])))
    seller_match = re.search(r"Sold and shipped by\s+([^\n]+)", body_raw, re.I)
    seller = clean(first(
        offer.get("seller", {}).get("name") if isinstance(offer, dict) and isinstance(offer.get("seller"), dict) else "",
        seller_match.group(1) if seller_match else "",
    ))

    def detail(label: str) -> str:
        match = re.search(rf"(?:^|\n){label}\s*:?\s*([^\n]+)", body_raw, re.I)
        return clean(match.group(1)) if match else ""

    availability = clean(offer.get("availability", "").rsplit("/", 1)[-1] if isinstance(offer, dict) else "")
    record = {
        "name": name, "sku": sku, "brand": clean(product.get("brand", {}).get("name") if isinstance(product.get("brand"), dict) else product.get("brand")),
        "category": category, "subcategory": clean(product.get("category")), "price_aud": number(price_text),
        "original_price_aud": None, "currency": clean(offer.get("priceCurrency", "AUD") if isinstance(offer, dict) else "AUD") or "AUD",
        "rating": rating, "review_count": int(review_count) if review_count is not None else None,
        "availability": availability, "seller": seller or "Kmart", "marketplace": bool(seller and seller.lower() != "kmart"),
        "description": description, "colour": detail("Colour"), "size": detail("Size"),
        "material": detail("Material"), "dimensions": detail("Dimensions(?:/Size)?"), "variants": "",
        "main_image_url": images[0] if images else "", "all_image_urls": " | ".join(images),
        "product_url": canonical_url(url), "scraped_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    reviews = await scrape_reviews(page, sku, canonical_url(url), product)
    return record, reviews


def save(products: list[dict[str, Any]], reviews: list[dict[str, Any]], output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    product_df = pd.DataFrame(products, columns=PRODUCT_COLUMNS)
    review_df = pd.DataFrame(reviews, columns=REVIEW_COLUMNS)
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        product_df.to_excel(writer, index=False, sheet_name="Products")
        review_df.to_excel(writer, index=False, sheet_name="Reviews")
    product_df.to_csv(output.with_name(output.stem + "_products.csv"), index=False, encoding="utf-8-sig")
    review_df.to_csv(output.with_name(output.stem + "_reviews.csv"), index=False, encoding="utf-8-sig")


async def run(args: argparse.Namespace) -> None:
    categories = list(CATEGORY_URLS) if args.category == "all" else [args.category]
    targets = [(category, url) for category in categories for url in CATEGORY_URLS[category]]
    products: list[dict[str, Any]] = []
    reviews: list[dict[str, Any]] = []
    checkpoint = Path(args.output).with_suffix(".checkpoint.json")
    completed: set[str] = set()

    if args.resume and checkpoint.exists():
        state = json.loads(checkpoint.read_text(encoding="utf-8"))
        products, reviews = state.get("products", []), state.get("reviews", [])
        completed = {p["product_url"] for p in products}
        print(f"Resuming with {len(products)} saved products")

    async with async_playwright() as playwright:
        # A persistent, normal Chrome profile is substantially less likely to be
        # challenged by Akamai than Playwright's temporary bundled browser.
        context = await playwright.chromium.launch_persistent_context(
            user_data_dir=args.profile_dir,
            channel="chrome" if args.browser == "chrome" else None,
            headless=args.headless,
            args=["--disable-blink-features=AutomationControlled", "--no-sandbox"],
            locale="en-AU", timezone_id="Australia/Sydney", viewport={"width": 1440, "height": 1000},
            user_agent=("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                        "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"),
        )
        await context.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        page = await context.new_page()
        urls: list[tuple[str, str]] = []
        remaining = max(0, args.max_products - len(products)) if args.max_products else 0
        for category, category_url in targets:
            found = await discover_products(page, category_url, remaining)
            urls.extend((category, url) for url in found if url not in completed)
            if args.max_products:
                remaining = max(0, args.max_products - len(products) - len(urls))
                if remaining == 0:
                    break

        seen = set(completed)
        urls = [(c, u) for c, u in urls if not (u in seen or seen.add(u))]
        for index, (category, url) in enumerate(urls, 1):
            print(f"[{index}/{len(urls)}] {url}")
            record, product_reviews = await scrape_product(page, url, category)
            if record:
                products.append(record)
                reviews.extend(product_reviews)
                checkpoint.write_text(json.dumps({"products": products, "reviews": reviews}, ensure_ascii=False), encoding="utf-8")
                save(products, reviews, Path(args.output))
                print(f"  saved: {record['name'][:70]}")
            await page.wait_for_timeout(int(random.uniform(args.min_delay, args.max_delay) * 1000))
        await context.close()

    if not products:
        raise RuntimeError(
            "No products were collected. Kmart may be showing an anti-bot page. "
            "Run without --headless, complete any browser check, then retry with --resume."
        )
    save(products, reviews, Path(args.output))
    print(f"\nDone: {len(products)} products and {len(reviews)} reviews")
    print(f"Excel: {Path(args.output).resolve()}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Scrape public Kmart Australia product information")
    parser.add_argument("--category", choices=["bedding", "home-styling", "all"], default="bedding")
    parser.add_argument("--max-products", type=int, default=20, help="0 means no limit (default: 20)")
    parser.add_argument("--output", default="kmart_australia.xlsx")
    parser.add_argument("--headless", action="store_true", help="run without showing Chromium")
    parser.add_argument("--browser", choices=["chrome", "chromium"], default="chrome")
    parser.add_argument("--profile-dir", default=".kmart_browser_profile",
                        help="persistent browser profile used for cookies/checks")
    parser.add_argument("--resume", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--min-delay", type=float, default=1.5)
    parser.add_argument("--max-delay", type=float, default=3.5)
    args = parser.parse_args()
    if args.max_products < 0 or args.min_delay < 0 or args.max_delay < args.min_delay:
        parser.error("invalid product limit or delay range")
    return args


if __name__ == "__main__":
    try:
        asyncio.run(run(parse_args()))
    except KeyboardInterrupt:
        print("\nStopped safely. Run again with --resume to continue.")
