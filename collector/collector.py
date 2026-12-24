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
PRICE = re.compile(r"[£￡]\s?([0-9]+(?:[,.][0-9]{1,2})?)")


def clean_url(url):
    p = urlparse(url)
    return urlunparse((p.scheme, p.netloc, p.path, "", "", ""))


def text_of(locator):
    try:
        visible = locator.inner_text(timeout=1000) or ""
        labels = locator.locator("[alt],[title],[aria-label]")
        extras = []
        for i in range(min(labels.count(), 30)):
            item = labels.nth(i)
            for attr in ("alt", "title", "aria-label"):
                value = item.get_attribute(attr)
                if value:
                    extras.append(value)
        return " ".join((visible + " " + " ".join(extras)).split())
    except Exception:
        return ""


def extract_price(text):
    # Shipping thresholds and discount/coin text must never be mistaken for product price.
    cleaned = re.sub(r"free\s+shipping\s+over\s*[£￡]\s*[0-9]+(?:[.,][0-9]{1,2})?", "", text, flags=re.I)
    matches = PRICE.findall(cleaned)
    if not matches:
        return None
    try:
        return f"{float(matches[0].replace(',', '.')):.2f}"
    except ValueError:
        return None


def extract_card(anchor, page_url):
    href = clean_url(urljoin(page_url, anchor.get_attribute("href") or ""))
    if "aliexpress." not in href or "/item/" not in href:
        return None
    id_match = re.search(r"/item/(\d+)(?:\.html)?", href)
    if not id_match:
        return None
    product_id = id_match.group(1)

    # Accept only the smallest ancestor containing exactly this one product ID.
    node = anchor
    matched = None
    for _ in range(14):
        if not node or node.count() == 0:
            break
        txt = text_of(node)
        if txt and len(txt) <= 1100:
            links = node.locator('a[href*="/item/"]')
            ids = set()
            for i in range(min(links.count(), 12)):
                match = re.search(r"/item/(\d+)(?:\.html)?", links.nth(i).get_attribute("href") or "")
                if match:
                    ids.add(match.group(1))
            shipping = FREE_SHIPPING.search(txt)
            if ids == {product_id} and EARLY_BIRD.search(txt) and CHOICE.search(txt) and shipping:
                try:
                    threshold = float(shipping.group(1).replace(",", "."))
                except ValueError:
                    threshold = 0
                if threshold >= 8:
                    matched = (node, txt, threshold)
                    break
        try:
            node = node.locator("xpath=..")
        except Exception:
            break

    if not matched:
        return None
    card, card_text, threshold = matched
    title = (anchor.get_attribute("title") or text_of(anchor) or card_text).strip()[:450]
    image = None
    images = card.locator("img")
    for i in range(min(images.count(), 5)):
        img = images.nth(i)
        for attr in ("src", "data-src", "data-lazy-src"):
            value = img.get_attribute(attr)
            if value and value.startswith("http"):
                image = value
                break
        if image:
            break

    return {
        "product_id": product_id,
        "title": title,
        "url": href,
        "image_url": image,
        "price": extract_price(card_text),
        "currency": "GBP",
        "source_url": page_url,
        "verified_criteria": {
            "early_bird_deal": True,
            "choice": True,
            "free_shipping_threshold_gbp": threshold,
        },
    }


def scrape_page(page, source):
    response = page.goto(source, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(7000)
    for _ in range(6):
        page.mouse.wheel(0, 1000)
        page.wait_for_timeout(900)

    print(f"Page loaded: {page.url}")
    print(f"HTTP status: {response.status if response else 'unknown'}")
    print(f"Page title: {page.title()}")

    anchors = page.locator('a[href*="/item/"]')
    count = anchors.count()
    print(f"Product links found: {count}")
    found = {}
    checked = 0
    diagnostic_samples = 0
    for index in range(count):
        try:
            anchor = anchors.nth(index)
            checked += 1
            product = extract_card(anchor, page.url)
            if product:
                found[product["product_id"]] = product
            elif diagnostic_samples < 4:
                diagnostic_samples += 1
                node = anchor
                sample = []
                for depth in range(14):
                    if not node or node.count() == 0:
                        break
                    txt = text_of(node)
                    if txt:
                        sample.append({"depth": depth, "chars": len(txt), "early": bool(EARLY_BIRD.search(txt)), "choice": bool(CHOICE.search(txt)), "shipping": bool(FREE_SHIPPING.search(txt)), "text": txt[:350]})
                    try:
                        node = node.locator("xpath=..")
                    except Exception:
                        break
                print(f"Diagnostic card sample {index}: {sample}")
        except Exception as exc:
            print(f"Skipped product link {index}: {exc}")

    print(f"Product links checked: {checked}; individually verified matching cards: {len(found)}")
    return list(found.values())


def main():
    if not SOURCES:
        raise SystemExit("Set SOURCE_URLS to comma-separated AliExpress search/category URLs.")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            total = 0
            source_failures = 0
            for source in SOURCES:
                page = None
                try:
                    page = browser.new_page(locale="en-GB", timezone_id="Europe/London")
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
                        print(f"{source}: {len(batch)} verified matches; saved {response.json().get('upserted', 0)}")
                    else:
                        print(f"{source}: no cards met all three product-level criteria")
                    total += len(batch)
                except Exception as exc:
                    source_failures += 1
                    print(f"Collection error for {source}: {exc}")
                finally:
                    if page:
                        page.close()
            if total == 0 and source_failures == 0:
                response = requests.post(
                    API + "/api/admin/clear-feed",
                    headers=HEADERS,
                    json={},
                    timeout=30,
                )
                response.raise_for_status()
                print("No verified matches in successful source checks; cleared the old product feed.")
            print(f"Collection run complete: {total} individually verified matching products.")
        finally:
            browser.close()


if __name__ == "__main__":
    main()
