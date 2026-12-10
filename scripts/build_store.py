import json
import os
import re
import html
import urllib.request
import urllib.parse
from datetime import datetime, timezone

SITE_URL = "https://yemenplaza-spec.github.io/Yemenplaza"
FIREBASE_URL = "https://yemenplaza-8d9d8-default-rtdb.europe-west1.firebasedatabase.app"
BLOGGER_FEED_URL = "https://yemenplaza.blogspot.com/feeds/posts/default?alt=json&max-results=500"
WHATSAPP_NUMBER = "967772020339"
EXCHANGE_RATE = 140
FALLBACK_IMG = "https://blogger.googleusercontent.com/img/a/AVvXsEgr0hNnNS-5JuIFniIGybPWlQAtgmVTjUrR2b3RsiZR3h0zQT2-k77sCGXWrklKUF4O-MtgEx_5jyV3P-P-uCNZ131itiYev4asNLj6EM4IIHk2W5sOFwSQ9tA1-ILXAnz1PRdI8PTIl75h-d8U55rH4qLnUY0ZzI3tyeeysFGCp_sXMETv6PgfgQPSwCY"

def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))

def strip_html(raw):
    text = re.sub(r"<[^>]+>", " ", str(raw or ""))
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()

def normalize_ar(text):
    t = str(text or "").lower().strip()
    t = re.sub(r"[أإآٱ]", "ا", t)
    t = t.replace("ة", "ه").replace("ى", "ي")
    return re.sub(r"\s+", " ", t)

def extract_price(text):
    m = re.search(r"([0-9][0-9,\.]{2,})\s*(?:ر\.ي|ريال\s*يمني|YER)", str(text or ""), re.I)
    if m:
        try:
            return int(float(m.group(1).replace(",", "")))
        except Exception:
            return 0
    return 0

def get_firebase_products():
    data = None
    for ep in [f"{FIREBASE_URL}/products.json", f"{FIREBASE_URL}/.json"]:
        try:
            data = fetch_json(ep)
            if data:
                break
        except Exception:
            continue
    if not data:
        return []
    src = data
    if isinstance(data, dict):
        for k in ["products", "items", "catalog", "store"]:
            if isinstance(data.get(k), (dict, list)):
                src = data[k]
                break
    entries = list(enumerate(src)) if isinstance(src, list) else list(src.items())
    items = []
    for key, item in entries:
        if not isinstance(item, dict) or item.get("active") is False or item.get("hidden") is True:
            continue
        title = str(item.get("title") or item.get("name") or item.get("productName") or "منتج يمن بلازا").strip()
        desc = strip_html(item.get("description") or item.get("desc") or item.get("details") or "")
        try:
            price = int(float(item.get("price") or item.get("priceYER") or 0))
        except Exception:
            price = 0
        imgs = []
        raw_imgs = item.get("images")
        if isinstance(raw_imgs, list):
            for x in raw_imgs:
                u = x if isinstance(x, str) else (x.get("url") or x.get("src") if isinstance(x, dict) else "")
                if u and u.strip() not in imgs:
                    imgs.append(u.strip())
        elif isinstance(raw_imgs, dict):
            for x in raw_imgs.values():
                u = x if isinstance(x, str) else (x.get("url") or x.get("src") if isinstance(x, dict) else "")
                if u and u.strip() not in imgs:
                    imgs.append(u.strip())
        for k in ["image", "image1", "image2", "img", "photo"]:
            u = item.get(k)
            if isinstance(u, str) and u.strip() and u.strip() not in imgs:
                imgs.append(u.strip())
        if not imgs:
            imgs = [FALLBACK_IMG]
        cat = str(item.get("category") or item.get("label") or "منتجات متنوعة").strip()
        clean_id = "fb_" + re.sub(r"[^a-zA-Z0-9_-]", "", str(key))
        items.append({
            "id": clean_id,
            "title": title,
            "desc": desc,
            "price": price,
            "image": imgs[0],
            "images": imgs,
            "category": cat,
            "source": "firebase"
        })
    return items

def get_blogger_products():
    try:
        feed_data = fetch_json(BLOGGER_FEED_URL)
    except Exception:
        return []
    entries = (feed_data.get("feed") or {}).get("entry") or []
    items = []
    for idx, e in enumerate(entries):
        raw_id = (e.get("id") or {}).get("$t") or f"post_{idx}"
        pid = "bl_" + re.sub(r"[^a-zA-Z0-9_-]", "", raw_id.split("post-")[-1])
        title = str((e.get("title") or {}).get("$t") or "منتج يمن بلازا").strip()
        raw_html = (e.get("content") or {}).get("$t") or (e.get("summary") or {}).get("$t") or ""
        desc = strip_html(raw_html)
        price = extract_price(desc)
        imgs = []
        for m in re.finditer(r'<img[^>]+src=["\']([^"\']+)["\']', raw_html, re.I):
            u = m.group(1).strip()
            if u and u not in imgs:
                imgs.append(u)
        thumb = ((e.get("media$thumbnail") or {}).get("url") or "").strip()
        if thumb:
            thumb = re.sub(r"/s[0-9]+(-c)?/", "/s800/", thumb)
            if thumb not in imgs:
                imgs.insert(0, thumb)
        if not imgs:
            imgs = [FALLBACK_IMG]
        cats = e.get("category") or []
        cat = str(cats[0].get("term")).strip() if cats and isinstance(cats[0], dict) and cats[0].get("term") else "منتجات بلوجر"
        items.append({
            "id": pid,
            "title": title,
            "desc": desc,
            "price": price,
            "image": imgs[0],
            "images": imgs,
            "category": cat,
            "source": "blogger"
        })
    return items

def build_product_page(p):
    pid = p["id"]
    title_esc = html.escape(p["title"])
    desc_text = p["desc"] or f"اطلب {p['title']} من متجر يمن بلازا مع توصيل سريع داخل صنعاء وشحن لجميع المحافظات اليمنية."
    meta_desc = html.escape(desc_text[:160])
    full_desc_esc = html.escape(desc_text)
    cat_esc = html.escape(p["category"])
    img_esc = html.escape(p["image"])
    canonical = f"{SITE_URL}/products/{pid}.html"
    price = p["price"]
    sar_price = round(price / EXCHANGE_RATE) if price > 0 else 0
    price_html = f"{price:,} ر.ي <span style='color:#2ecc71;font-size:0.85em;'>({sar_price:,} ر.س)</span>" if price > 0 else "تواصل للاستفسار عن السعر"
    wa_text = urllib.parse.quote(f"السلام عليكم، أريد طلب: {p['title']}\nالرابط: {canonical}\nالعدد: 1")
    thumbs = ""
    if len(p["images"]) > 1:
        thumbs = "<div style='display:flex;gap:8px;overflow-x:auto;margin:12px 0;'>" + "".join(
            f"<img src='{html.escape(u)}' onclick=\"document.getElementById('mainImg').src=this.src\" style='width:68px;height:68px;object-fit:cover;border-radius:10px;border:2px solid #E2E8F0;cursor:pointer;'/>"
            for u in p["images"]
        ) + "</div>"

    schema_json = json.dumps({
        "@context": "https://schema.org/",
        "@type": "Product",
        "name": p["title"],
        "image": p["images"],
        "description": desc_text[:300],
        "brand": {"@type": "Brand", "name": "يمن بلازا"},
        "offers": {
            "@type": "Offer",
            "url": canonical,
            "priceCurrency": "YER",
            "price": price if price > 0 else 0,
            "availability": "https://schema.org/InStock",
            "seller": {"@type": "Organization", "name": "يمن بلازا"}
        }
    }, ensure_ascii=False)

    return f"""<!DOCTYPE html>
<html dir="rtl" lang="ar">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
  <meta name="robots" content="index, follow, max-snippet:-1, max-image-preview:large" />
  <title>{title_esc} | يمن بلازا</title>
  <meta name="description" content="{meta_desc}" />
  <link rel="canonical" href="{canonical}" />
  <meta property="og:title" content="{title_esc} | يمن بلازا" />
  <meta property="og:description" content="{meta_desc}" />
  <meta property="og:image" content="{img_esc}" />
  <meta property="og:url" content="{canonical}" />
  <meta property="og:type" content="product" />
  <meta property="og:site_name" content="يمن بلازا" />
  <meta name="twitter:card" content="summary_large_image" />
  <link href="https://fonts.googleapis.com/css2?family=Tajawal:wght@400;500;700;800&display=swap" rel="stylesheet" />
  <script type="application/ld+json">{schema_json}</script>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{ font-family: "Tajawal", sans-serif; background: #F7F9FC; color: #1E2A3E; direction: rtl; line-height: 1.7; }}
    .topbar {{ background: #0F1A2C; color: #D4A853; padding: 14px 18px; display: flex; justify-content: space-between; align-items: center; }}
    .topbar a {{ color: #fff; text-decoration: none; font-weight: 700; background: rgba(255,255,255,0.1); padding: 6px 14px; border-radius: 30px; font-size: 13px; }}
    .container {{ max-width: 820px; margin: 20px auto; padding: 0 14px; }}
    .card {{ background: #fff; border-radius: 22px; padding: 20px; border: 1px solid #E2E8F0; box-shadow: 0 4px 18px rgba(0,0,0,0.05); }}
    .main-img {{ width: 100%; max-height: 420px; object-fit: contain; border-radius: 16px; background: #F8FAFC; border: 1px solid #F1F5F9; }}
    .badge {{ display: inline-block; background: #F1F5F9; color: #0F1A2C; padding: 4px 14px; border-radius: 30px; font-size: 12px; font-weight: 700; margin: 12px 0 6px; }}
    h1 {{ font-size: 22px; font-weight: 800; color: #0F1A2C; margin-bottom: 10px; }}
    .price-box {{ background: #F8FAFC; border: 1px solid #E2E8F0; padding: 12px; border-radius: 16px; text-align: center; font-size: 20px; font-weight: 800; color: #0F1A2C; margin: 12px 0; }}
    .desc {{ color: #334155; font-size: 15px; white-space: pre-line; margin: 12px 0 20px; }}
    .actions {{ display: flex; gap: 10px; flex-wrap: wrap; }}
    .btn-wa {{ flex: 1; background: #25D366; color: #fff; text-decoration: none; text-align: center; padding: 14px; border-radius: 40px; font-weight: 800; font-size: 15px; }}
    .btn-home {{ flex: 1; background: #0F1A2C; color: #D4A853; text-decoration: none; text-align: center; padding: 14px; border-radius: 40px; font-weight: 800; font-size: 15px; }}
  </style>
</head>
<body>
  <div class="topbar">
    <strong>🛒 متجر يمن بلازا</strong>
    <a href="../">🏠 الرئيسية</a>
  </div>
  <div class="container">
    <div class="card">
      <img id="mainImg" class="main-img" src="{img_esc}" alt="{title_esc}" />
      {thumbs}
      <span class="badge">📁 {cat_esc}</span>
      <h1>{title_esc}</h1>
      <div class="price-box">💰 {price_html}</div>
      <div class="desc">{full_desc_esc}</div>
      <div class="actions">
        <a class="btn-wa" href="https://wa.me/{WHATSAPP_NUMBER}?text={wa_text}" target="_blank">💬 اطلب الآن عبر واتساب</a>
        <a class="btn-home" href="../">🛍️ تصفح جميع المنتجات</a>
      </div>
    </div>
  </div>
</body>
</html>"""

def main():
    fb_items = get_firebase_products()
    bl_items = get_blogger_products()
    seen = {normalize_ar(p["title"]) for p in fb_items}
    merged = list(fb_items)
    for item in bl_items:
        norm = normalize_ar(item["title"])
        if norm not in seen:
            seen.add(norm)
            merged.append(item)

    os.makedirs("products", exist_ok=True)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    urls = [
        f"  <url><loc>{SITE_URL}/</loc><lastmod>{today}</lastmod><changefreq>daily</changefreq><priority>1.0</priority></url>"
    ]

    for p in merged:
        page_path = os.path.join("products", f"{p['id']}.html")
        with open(page_path, "w", encoding="utf-8") as f:
            f.write(build_product_page(p))
        urls.append(
            f"  <url><loc>{SITE_URL}/products/{p['id']}.html</loc><lastmod>{today}</lastmod><changefreq>weekly</changefreq><priority>0.8</priority></url>"
        )

    sitemap_xml = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(urls) + "\n</urlset>\n"
    with open("sitemap.xml", "w", encoding="utf-8") as f:
        f.write(sitemap_xml)

    with open("robots.txt", "w", encoding="utf-8") as f:
        f.write(f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}/sitemap.xml\n")

    print(f"Generated {len(merged)} product pages ({len(fb_items)} Firebase + {len(merged) - len(fb_items)} Blogger).")

if __name__ == "__main__":
    main()

