"""Playwright scraper for autoplius.lt listings."""

from __future__ import annotations

import random
import re
import time
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse

from rich.console import Console
from rich.progress import Progress

from lowball import db

# CSS selectors — keep at top for easy updates when site changes
SELECTORS = {
    # Search results page
    "listing_card": "a.announcement-item",
    "card_title": ".announcement-title",
    "card_price": ".announcement-pricing-info strong",
    "card_params": ".announcement-parameters-block .announcement-parameters span",
    "card_year": ".announcement-title-parameters .announcement-parameters span:first-child",
    "next_page": "a.next[rel='next']",
    "cookie_accept": "#onetrust-accept-btn-handler",
    # Detail page
    "detail_title": "h1",
    "detail_price": ".price",
    "detail_params": ".parameter-row",
    "detail_phone": ".owner-phone li",
    "detail_seller": ".seller-contact-name",
}

USER_AGENTS = [
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.3 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
]


def _random_delay(lo: float = 2.0, hi: float = 5.0) -> None:
    time.sleep(random.uniform(lo, hi))


def _build_page_url(base_url: str, page: int) -> str:
    parsed = urlparse(base_url)
    qs = parse_qs(parsed.query, keep_blank_values=True)
    qs["page_nr"] = [str(page)]
    new_query = urlencode(qs, doseq=True)
    return urlunparse(parsed._replace(query=new_query))


def _extract_external_id(url: str) -> str | None:
    # autoplius URLs: .../saab-9-3-...-29566941.html
    match = re.search(r'-(\d{7,})\.html', url)
    if match:
        return match.group(1)
    match = re.search(r'/(\d{5,})', url)
    if match:
        return match.group(1)
    return None


def _extract_price(text: str) -> tuple[int | None, str]:
    text = text.strip().replace("\xa0", " ").replace(" ", "")
    match = re.search(r'([\d]+)', text)
    price = int(match.group(1)) if match else None
    currency = "EUR" if "€" in text or "EUR" in text.upper() else "EUR"
    return price, currency


def _extract_phone(text: str) -> str | None:
    cleaned = re.sub(r'[\s\-\(\)]', '', text)
    match = re.search(r'(\+370\d{8}|8\d{8}|370\d{8})', cleaned)
    if match:
        phone = match.group(1)
        if phone.startswith('8') and len(phone) == 9:
            phone = '+370' + phone[1:]
        elif phone.startswith('370'):
            phone = '+' + phone
        return phone
    return None


def _parse_card(card, base_url: str) -> dict | None:
    """Extract data from a listing card on the search results page."""
    href = card.get_attribute("href") or ""
    if not href:
        return None
    if href.startswith("/"):
        href = "https://autoplius.lt" + href

    external_id = _extract_external_id(href)
    if not external_id:
        return None

    # Title (make + model)
    title_el = card.query_selector(SELECTORS["card_title"])
    title = title_el.inner_text().strip() if title_el else ""

    # Price
    price = None
    currency = "EUR"
    price_el = card.query_selector(SELECTORS["card_price"])
    if price_el:
        price, currency = _extract_price(price_el.inner_text())

    # Year from title parameters (e.g. "2008-07")
    year = None
    year_el = card.query_selector(SELECTORS["card_year"])
    if year_el:
        year_match = re.search(r'(\d{4})', year_el.inner_text())
        if year_match:
            year = int(year_match.group(1))

    # Mileage from parameters block (e.g. "375 000 km")
    mileage = None
    param_spans = card.query_selector_all(SELECTORS["card_params"])
    for span in param_spans:
        text = span.inner_text().strip()
        if "km" in text.lower():
            digits = re.sub(r'[^\d]', '', text)
            if digits:
                mileage = int(digits)
                break

    # Parse make/model from title
    make, model = "", ""
    if title:
        parts = title.split()
        if len(parts) >= 2:
            make = parts[0]
            model = " ".join(parts[1:])
        elif parts:
            make = parts[0]

    return {
        "url": href,
        "external_id": external_id,
        "title": title,
        "make": make,
        "model": model,
        "year": year,
        "mileage": mileage,
        "price": price,
        "currency": currency,
    }


def run_scrape(search_id: int | None, url: str, console: Console) -> tuple[int, int]:
    """Scrape all listings from a search URL. Returns (new_count, skipped_count)."""
    from playwright.sync_api import sync_playwright

    new_count = 0
    skipped_count = 0

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent=random.choice(USER_AGENTS),
            viewport={"width": 1920, "height": 1080},
            locale="lt-LT",
        )
        page = context.new_page()

        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        _random_delay(1, 3)

        # Handle cookie consent
        try:
            cookie_btn = page.query_selector(SELECTORS["cookie_accept"])
            if cookie_btn:
                cookie_btn.click()
                _random_delay(0.5, 1)
        except Exception:
            pass

        if _check_captcha(page, console, context):
            pass

        # Phase 1: Collect listing data from all search result pages
        all_cards_data: list[dict] = []
        page_num = 1

        with Progress(console=console) as progress:
            task = progress.add_task("Scanning search results...", total=None)

            while True:
                if page_num > 1:
                    page_url = _build_page_url(url, page_num)
                    page.goto(page_url, wait_until="domcontentloaded", timeout=30000)
                    _random_delay(1, 3)

                    if _check_captcha(page, console, context):
                        pass

                cards = page.query_selector_all(SELECTORS["listing_card"])
                if not cards:
                    break

                page_cards = 0
                for card in cards:
                    data = _parse_card(card, url)
                    if data:
                        all_cards_data.append(data)
                        page_cards += 1

                if page_cards == 0:
                    break

                progress.update(task, description=f"Page {page_num}: {len(all_cards_data)} listings found")

                # Check for next page
                next_btn = page.query_selector(SELECTORS["next_page"])
                if not next_btn:
                    break

                page_num += 1
                _random_delay(1, 3)

        console.print(f"Found {len(all_cards_data)} listings across {page_num} page(s)")

        # Phase 2: Visit each detail page for phone number
        with Progress(console=console) as progress:
            task = progress.add_task("Scraping details (phone)...", total=len(all_cards_data))

            for card_data in all_cards_data:
                progress.advance(task)

                # Check if already in DB
                conn = db.get_conn()
                existing = conn.execute(
                    "SELECT id FROM listings WHERE platform='autoplius' AND external_id=?",
                    (card_data["external_id"],),
                ).fetchone()
                conn.close()

                if existing:
                    skipped_count += 1
                    continue

                # Visit detail page for phone + seller name
                try:
                    phone, seller_name = _scrape_detail_phone(page, card_data["url"], console, context)
                    card_data["seller_phone"] = phone
                    card_data["seller_name"] = seller_name
                    card_data["search_id"] = search_id
                    card_data["platform"] = "autoplius"

                    _, was_inserted = db.upsert_listing(card_data)
                    if was_inserted:
                        new_count += 1
                    else:
                        skipped_count += 1
                except Exception as e:
                    console.print(f"[yellow]Error on {card_data['url']}: {e}[/yellow]")
                    skipped_count += 1

                _random_delay()

        browser.close()

    return new_count, skipped_count


def _scrape_detail_phone(page, url: str, console: Console, context) -> tuple[str | None, str]:
    """Visit detail page to extract phone and seller name."""
    page.goto(url, wait_until="domcontentloaded", timeout=30000)
    _random_delay(1, 2)

    if _check_captcha(page, console, context):
        pass

    # Phone — already visible in the .contact-phone text
    phone = None
    phone_els = page.query_selector_all(SELECTORS["detail_phone"])
    for el in phone_els:
        text = el.inner_text().strip()
        extracted = _extract_phone(text)
        if extracted:
            phone = extracted
            break

    # Fallback: search for tel: links
    if not phone:
        tel_links = page.query_selector_all('a[href^="tel:"]')
        for link in tel_links:
            href = link.get_attribute("href") or ""
            extracted = _extract_phone(href.replace("tel:", ""))
            if extracted:
                phone = extracted
                break

    # Last resort: regex over page text
    if not phone:
        body_text = page.inner_text("body")
        matches = re.findall(r'(?:\+370|8)\s*\d[\d\s\-]{7,}', body_text)
        for m in matches:
            extracted = _extract_phone(m)
            if extracted:
                phone = extracted
                break

    # Seller name
    seller_name = ""
    name_el = page.query_selector(SELECTORS["detail_seller"])
    if name_el:
        # Filter out sub-elements like badges
        seller_name = name_el.inner_text().strip().split("\n")[0].strip()

    return phone, seller_name


def _check_captcha(page, console: Console, context) -> bool:
    """Check if CAPTCHA is present. If so, switch to headed mode and wait for user."""
    title = page.title().lower()
    if any(ind in title for ind in ["captcha", "blocked", "verify", "challenge", "robot"]):
        console.print("\n[bold red]CAPTCHA detected![/bold red]")
        console.print("Opening headed browser for manual solving...")

        browser = context.browser
        if browser:
            headed_browser = browser._browser_type.launch(headless=False)
            headed_context = headed_browser.new_context(
                user_agent=random.choice(USER_AGENTS),
                viewport={"width": 1920, "height": 1080},
                locale="lt-LT",
            )
            headed_page = headed_context.new_page()
            headed_page.goto(page.url)

            console.print("[yellow]Please solve the CAPTCHA in the browser window, then press Enter here...[/yellow]")
            input()

            cookies = headed_context.cookies()
            context.add_cookies(cookies)
            headed_browser.close()

            page.reload()
            _random_delay(1, 2)
            return True

    return False
