import os,re,time,hashlib,requests
from urllib.parse import urljoin,urlparse,urlunparse
from playwright.sync_api import sync_playwright
API=os.environ["API_BASE_URL"].rstrip("/");TOKEN=os.environ["COLLECTOR_TOKEN"]
SOURCES=[u.strip() for u in os.environ.get("SOURCE_URLS","").split(",") if u.strip()]
POLL=max(5,int(os.environ.get("POLL_MINUTES","20")))
HEADERS={"x-collector-token":TOKEN,"Content-Type":"application/json"}
def clean_url(url):
 p=urlparse(url);return urlunparse((p.scheme,p.netloc,p.path,"","",""))
def scrape_page(page,source):
 page.goto(source,wait_until="domcontentloaded",timeout=60000);page.wait_for_timeout(5000)
 for _ in range(3):page.mouse.wheel(0,1200);page.wait_for_timeout(1200)
 found={}
 for a in page.locator('a[href*="/item/"]').all():
  try:
   href=clean_url(urljoin(source,a.get_attribute("href") or ""))
   if "aliexpress.com/item/" not in href:continue
   card=a
   for _ in range(5):
    parent=card.locator("xpath=..");txt=(parent.inner_text(timeout=1000) or "").strip()
    if 30<len(txt)<1800:card=parent
    else:break
   txt=" ".join((card.inner_text(timeout=1000) or "").split())
   if not re.search(r"early\\s*bird\\s*deal",txt,re.I) or not re.search(r"\\bchoice\\b",txt,re.I) or not re.search(r"free\\s+shipping\\s+over\\s*£\\s?8(?:\\.00)?",txt,re.I):continue
   title=(a.get_attribute("title") or a.inner_text() or txt)[:450]
   img=card.locator("img").first;image=img.get_attribute("src") if img.count() else None
   pm=re.search(r"£\\s?\\d[\\d,.]*",txt);pid=re.search(r"/item/(\\d+)\\.html",href)
   product_id=pid.group(1) if pid else hashlib.sha1(href.encode()).hexdigest()
   found[product_id]={"product_id":product_id,"title":title,"url":href,"image_url":image,"price":pm.group(0) if pm else None,"currency":"GBP","source_url":source}
  except Exception:continue
 return list(found.values())
def main():
 if not SOURCES:raise SystemExit("Set SOURCE_URLS to comma-separated AliExpress search/category URLs.")
 with sync_playwright() as p:
  browser=p.chromium.launch(headless=True)
  while True:
   total=0
   for source in SOURCES:
    page=None
    try:
     page=browser.new_page(locale="en-GB");batch=scrape_page(page,source)
     if batch:requests.post(API+"/api/admin/products",headers=HEADERS,json={"products":batch},timeout=30).raise_for_status()
     total+=len(batch);print(f"{source}: {len(batch)} matches")
    except Exception as e:print(f"Collection error for {source}: {e}")
    finally:
     if page:page.close()
   print(f"Cycle complete: {total} matches. Sleeping {POLL} minutes.");time.sleep(POLL*60)
if __name__=="__main__":main()