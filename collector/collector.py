import os
import re
import hashlib
import requests
from urllib.parse import urljoin, urlparse, urlunparse
from playwright.sync_api import sync_playwright

API = os.environ["API_BASE_URL"].rstrip("/")
TOKEN = os.environ["COLLECTOR_TOKEN"]
SOURCES = [u.strip() for u in os.environ.get("SOURCE_URLS", "").split(",") if u.strip()]
HEADERS = {"x-collector-token": TOKEN, "Content-Type": "application/json"}


def clean_url(url):
    p = urlparse(url)
    return urlunparse((p.scheme, p.netloc, p.path, "", "", ""))


def scrape_page(page, source):
    page.goto(source, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(5000)
    for _ in range(3):
        page.mouse.wheel(0, 1200)
        page.wait_for_timeout(1200)

    found = {}
    for anchor in page.locator('a[href*="/item/"]').all():
        try:
            href = clean_url(urljoin(source, anchor.get_attribute("href") or ""))
            if "aliexpress.com/item/" not in href:
                continue
            card = anchor
            for _ in range(5):
                parent = card.locator("xpath=..")
                txt = (parent.inner_text(timeout=1000) or "").strip()
                if 30 < len(txt) < 1800:
                    card = parent
                else:
                    break
            txt = " ".join((card.inner_text(timeout=1000) or "").split())
            if not re.search(r"early\s*bird\s*deal", txt, re.I):
                continue
            if not re.search(r"\bchoice\b", txt, re.I):
                continue
            if not re.search(r"free\s+shipping\s+over\s*£\s?8(?:\.00)?", txt, re.I):
                continue

            title = (anchor.get_attribute("title") or anchor.inner_text() or txt)[:450]
            image_locator = card.locator("img").first
            image = None
            if image_locator.count():
                image = (image_locator.get_attribute("src")
                         or image_locator.get_attribute("data-src")
                         or image_locator.get_attribute("data-lazy-src"))
            price_match = re.search(r"£\s?\d[\d,.]*", txt)
            id_match = re.search(r"/item/(\d+)\.html", href)
            product_id = id_match.group(1) if id_match else hashlib.sha1(href.encode()).hexdigest()
            found[product_id] = {
                "product_id": product_id,
                "title": title,
                "url": href,
                "image_url": image,
                "price": price_match.group(0) if price_match else None,
                "currency": "GBP",
                "source_url": source,
            }
        except Exception as exc:
            print(f"Skipped one product card: {exc}")
    return list(found.values())


def main():
    if not SOURCES:
        raise SystemExit("Set SOURCE_URLS to comma-separated AliExpress search/category URLs.")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            total = 0
            for source in SOURCES:
                page = None
                try:
                    page = browser.new_page(locale="en-GB")
                    batch = scrape_page(page, source)
                    if batch:
                        response = requests.post(
                            API + "/api/admin/products",
                            headers=HEADERS,
                            json={"products": batch},
                            timeout=30,
                        )
                        response.raise_for_status()
                        print(f"{source}: {len(batch)} matches; saved {response.json().get('upserted', 0)}")
                    else:
                        print(f"{source}: 0 matches")
                    total += len(batch)
                except Exception as exc:
                    print(f"Collection error for {source}: {exc}")
                finally:
                    if page:
                        page.close()
            print(f"Collection run complete: {total} matching products.")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
