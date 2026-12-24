(() => {
  "use strict";
  const STYLE_ID = "ebf-inline-style";
  const BADGE_CLASS = "ebf-inline-badge";
  const MARK_CLASS = "ebf-inline-match";
  const ITEM_LINK = /\/item\/(\d+)(?:\.html)?/i;
  const EARLY = /early\s*bird\s*deal/i;
  const CHOICE = /\bchoice\b/i;
  const SHIPPING = /free\s+shipping\s+over\s*[£￡]\s*([0-9]+(?:[.,][0-9]{1,2})?)/i;
  const seen = new WeakSet();
  let scheduled = false;

  function addStyle() {
    if (document.getElementById(STYLE_ID)) return;
    const style = document.createElement("style");
    style.id = STYLE_ID;
    style.textContent = `
      .${MARK_CLASS} { outline: 2px solid #16a34a !important; outline-offset: 2px !important; border-radius: 8px !important; position: relative !important; }
      .${BADGE_CLASS} { display: inline-flex !important; align-items: center !important; gap: 4px !important; background: #15803d !important; color: #fff !important; font: 700 11px/1.2 Arial,sans-serif !important; letter-spacing: .2px !important; padding: 5px 8px !important; margin: 4px 0 !important; border-radius: 5px !important; z-index: 2147483647 !important; box-shadow: 0 1px 4px #0003 !important; }
    `;
    (document.head || document.documentElement).appendChild(style);
  }

  function productId(href) {
    const match = String(href || "").match(ITEM_LINK);
    return match ? match[1] : null;
  }

  function qualifies(text) {
    if (!EARLY.test(text) || !CHOICE.test(text)) return false;
    const match = text.match(SHIPPING);
    if (!match) return false;
    const threshold = Number(match[1].replace(",", "."));
    return Number.isFinite(threshold) && threshold >= 8;
  }

  function findCard(anchor) {
    let node = anchor;
    let best = null;
    for (let depth = 0; depth < 9 && node && node !== document.body; depth++, node = node.parentElement) {
      const text = (node.innerText || node.textContent || "").replace(/\s+/g, " ").trim();
      if (text.length > 1800) continue;
      const links = [...node.querySelectorAll('a[href*="/item/"]')];
      const ids = new Set(links.map(a => productId(a.href)).filter(Boolean));
      if (ids.size > 1) continue;
      if (ids.size === 1 && qualifies(text)) {
        best = node;
        break;
      }
    }
    return best;
  }

  function scan() {
    scheduled = false;
    addStyle();
    const anchors = document.querySelectorAll('a[href*="/item/"]');
    for (const anchor of anchors) {
      if (!productId(anchor.href)) continue;
      const card = findCard(anchor);
      if (!card || seen.has(card) || card.querySelector("." + BADGE_CLASS)) continue;
      const text = (card.innerText || card.textContent || "").replace(/\s+/g, " ").trim();
      if (!qualifies(text)) continue;
      seen.add(card);
      card.classList.add(MARK_CLASS);
      const badge = document.createElement("div");
      badge.className = BADGE_CLASS;
      badge.textContent = "✓ EARLY BIRD MATCH";
      const title = card.querySelector("a[href*='/item/']");
      if (title && title.parentElement) title.parentElement.insertBefore(badge, title);
      else card.insertBefore(badge, card.firstChild);
    }
  }

  function scheduleScan() {
    if (scheduled) return;
    scheduled = true;
    setTimeout(scan, 450);
  }

  scheduleScan();
  const observer = new MutationObserver(scheduleScan);
  observer.observe(document.documentElement, {childList:true,subtree:true});
  setTimeout(() => observer.disconnect(), 120000);
})();