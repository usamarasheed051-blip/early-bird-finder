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

EARLY_BIRD = re.compile(r"early\s*bird\s*deal", re.I)
CHOICE = re.compile(r"\bchoice\b", re.I)
FREE_SHIPPING = re.compile(r"free\s+shipping\s+over\s*[£￡]\s*([0-9]+(?:[.,][0-9]{1,2})?)", re.I)


def clean_url(url):
    p = urlparse(url)
    return urlunparse((p.scheme, p.netloc, p.path, "", "", ""))


def visible_text(locator):
    try:
        return " ".join((locator.inner_text(timeout=1200) or "").split())
    except Exception:
        return ""


def scrape_page(page, source):
    response = page.goto(source, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(6500)
    for _ in range(5):
        page.mouse.wheel(0, 1100)
        page.wait_for_timeout(1000)

    print(f"Page loaded: {page.url}")
    print(f"HTTP status: {response.status if response else 'unknown'}")
    print(f"Page title: {page.title()}")
    body_text = visible_text(page.locator("body"))
    print(f"Page text sample: {body_text[:900]}")

    anchors = page.locator('a[href*="/item/"]')
    anchor_count = anchors.count()
    print(f"Product links found: {anchor_count}")
    found = {}
    checked = 0
    early_hits = choice_hits = shipping_hits = 0

    for index in range(anchor_count):
        anchor = anchors.nth(index)
        try:
            raw_href = anchor.get_attribute("href") or ""
            href = clean_url(urljoin(page.url, raw_href))
            if "aliexpress." not in href or "/item/" not in href:
                continue

            # AliExpress nests badges and product text differently across layouts.
            # Search several ancestors and retain the smallest useful product-card text.
            candidate_texts = []
            parent = anchor
            for _ in range(9):
                txt = visible_text(parent)
                if txt and txt not in candidate_texts:
                    candidate_texts.append(txt)
                try:
                    parent = parent.locator("xpath=..")
                except Exception:
                    break

            if not candidate_texts:
                continue
            checked += 1
            card_text = next((t for t in candidate_texts
                              if EARLY_BIRD.search(t) and CHOICE.search(t)
                              and (shipping := FREE_SHIPPING.search(t))
                              and float(shipping.group(1).replace(",", ".")) >= 8.0), None)

            # Diagnostics distinguish which badge/filter is missing on the rendered page.
            combined = " ".join(candidate_texts)
            early_hits += int(bool(EARLY_BIRD.search(combined)))
            choice_hits += int(bool(CHOICE.search(combined)))
            shipping_match = FREE_SHIPPING.search(combined)
            shipping_hits += int(bool(shipping_match and float(shipping_match.group(1).replace(",", ".")) >= 8.0))
            if not card_text:
                continue

            # Pick the ancestor that contains all badges; it may be wider than the title link.
            card = anchor
            for _ in range(9):
                if visible_text(card) == card_text:
                    break
                try:
                    card = card.locator("xpath=..")
                except Exception:
                    break

            title = (anchor.get_attribute("title") or visible_text(anchor) or card_text)[:450]
            image = None
            image_locator = card.locator("img").first
            if image_locator.count():
                for attr in ("src", "data-src", "data-lazy-src", "srcset"):
                    value = image_locator.get_attribute(attr)
                    if value:
                        image = value.split(",")[0].strip().split(" ")[0]
                        break

            price_match = re.search(r"[£￡]\s?\d[\d,.]*", card_text)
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
            print(f"Skipped product link {index}: {exc}")

    print(f"Cards checked: {checked}; Early Bird mentions: {early_hits}; Choice mentions: {choice_hits}; £8 shipping mentions: {shipping_hits}")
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
                    page = browser.new_page(locale="en-GB", timezone_id="Europe/London")
                    # Set AliExpress storefront preferences before navigation; locale alone does not override its region cookie.
                    page.context.add_cookies([{
                        "name": "aep_usuc_f",
                        "value": "site=glo&c_tp=GBP&region=GB&b_locale=en_GB",
                        "domain": ".aliexpress.com",
                        "path": "/",
                    }])
                    page.set_extra_http_headers({"Accept-Language": "en-GB,en;q=0.9"})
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
