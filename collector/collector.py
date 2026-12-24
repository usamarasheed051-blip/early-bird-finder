import os
import re
import hashlib
import requests
from urllib.parse import urljoin, urlparse, urlunparse
from playwright.sync_api import sync_playwright

API = os.environ["API_BASE_URL"].rstrip("/")
TOKEN = os.environ["COLLECTOR_TOKEN"]
DEFAULT_EARLY_BIRD_SOURCE = "https://www.aliexpress.com/ssr/300000558/cMKKyaHeex?locale=en_GB&shipTo=GB&currency=GBP"
SOURCES = [u.strip() for u in os.environ.get("SOURCE_URLS", "").split(",") if u.strip()]
# The old wholesale keyword page is a generic search, not the Early Bird campaign feed.
SOURCES = [DEFAULT_EARLY_BIRD_SOURCE if "wholesale-early-bird-deal" in u else u for u in SOURCES]
if not SOURCES:
    SOURCES = [DEFAULT_EARLY_BIRD_SOURCE]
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
    id_match = re.search(r"/item/(?:\d+/)?(\d+)(?:\.html)?", href)
    if not id_match:
        return None
    product_id = id_match.group(1)

    node = anchor
    matched = None
    for _ in range(12):
        if not node or node.count() == 0:
            break
        txt = text_of(node)
        if txt and len(txt) <= 1800:
            links = node.locator('a[href*="/item/"]')
            ids = set()
            for i in range(min(links.count(), 20)):
                match = re.search(r"/item/(?:\d+/)?(\d+)(?:\.html)?", links.nth(i).get_attribute("href") or "")
                if match:
                    ids.add(match.group(1))
            if ids == {product_id} and EARLY_BIRD.search(txt):
                matched = (node, txt)
                break
        try:
            node = node.locator("xpath=..")
        except Exception:
            break

    if not matched:
        return None
    card, card_text = matched
    title = (anchor.get_attribute("title") or text_of(anchor) or card_text).strip()[:450]
    image = None
    images = card.locator("img")
    for i in range(min(images.count(), 8)):
        img = images.nth(i)
        for attr in ("src", "data-src", "data-lazy-src"):
            value = img.get_attribute(attr)
            if value and value.startswith("http") and not any(x in value.lower() for x in ("logo", "icon", "avatar")):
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
        "early_bird_verified": True,
    }


def verify_choice_and_shipping(context, product):
    detail = None
    page = context.new_page()
    try:
        detail_url = product["url"] + ("&" if "?" in product["url"] else "?") + "shipTo=GB&currency=GBP"
        response = page.goto(detail_url, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(3500)
        if response and response.status >= 400:
            print(f"Detail check {product['product_id']}: HTTP {response.status}")
            return None
        body = text_of(page.locator("body"))
        product_section = body.split("Sold By")[0]
        choice_match = CHOICE.search(product_section)
        shipping = FREE_SHIPPING.search(body)
        if not choice_match or not shipping:
            print(f"Detail check {product['product_id']}: Choice={bool(choice_match)}; shipping_threshold={shipping.group(1) if shipping else 'not found'}")
            return None
        try:
            threshold = float(shipping.group(1).replace(",", "."))
        except ValueError:
            return None
        if threshold < 8:
            print(f"Detail check {product['product_id']}: shipping threshold below GBP 8")
            return None
        if not EARLY_BIRD.search(body):
            print(f"Detail check {product['product_id']}: Early Bird label absent on detail page (campaign card confirms it)")
        detail_price = extract_price(body)
        if not detail_price:
            print(f"Detail check {product['product_id']}: GBP product price not available")
            return None
        product["price"] = detail_price
        product["verified_criteria"] = {
            "early_bird_deal": True,
            "choice": True,
            "free_shipping_threshold_gbp": threshold,
        }
        return product
    except Exception as exc:
        print(f"Detail check {product['product_id']} failed: {exc}")
        return None
    finally:
        page.close()


def scrape_page(context, page, source):
    response = page.goto(source, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(6500)
    for _ in range(4):
        page.mouse.wheel(0, 900)
        page.wait_for_timeout(700)

    print(f"Page loaded: {page.url}")
    print(f"HTTP status: {response.status if response else 'unknown'}")
    print(f"Page title: {page.title()}")

    anchors = page.locator('a[href*="/item/"]')
    count = anchors.count()
    print(f"Product links found: {count}")
    candidates = {}
    for index in range(count):
        try:
            product = extract_card(anchors.nth(index), page.url)
            if product:
                candidates[product["product_id"]] = product
        except Exception as exc:
            print(f"Skipped product link {index}: {exc}")

    print(f"Early Bird campaign cards identified: {len(candidates)}")
    verified = []
    for product in list(candidates.values())[:60]:
        match = verify_choice_and_shipping(context, product)
        if match:
            verified.append(match)
    print(f"Individually verified Early Bird + Choice + GBP shipping-threshold products: {len(verified)}")
    return verified

def main():
    if not SOURCES:
        raise SystemExit("Set SOURCE_URLS to comma-separated AliExpress search/category URLs.")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            total = 0
            source_failures = 0
            for source in SOURCES:
                context = None
                page = None
                try:
                    context = browser.new_context(locale="en-GB", timezone_id="Europe/London")
                    context.add_cookies([
                        {
                            "name": "aep_usuc_f",
                            "value": "site=glo&c_tp=GBP&region=GB&b_locale=en_GB",
                            "domain": ".aliexpress.com",
                            "path": "/",
                        },
                        {
                            "name": "aep_usuc_f",
                            "value": "site=glo&c_tp=GBP&region=GB&b_locale=en_GB",
                            "domain": ".aliexpress.us",
                            "path": "/",
                        },
                    ])
                    context.set_extra_http_headers({"Accept-Language": "en-GB,en;q=0.9"})
                    page = context.new_page()
                    batch = scrape_page(context, page, source)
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
                    if context:
                        context.close()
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
