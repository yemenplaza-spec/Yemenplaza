import json
import os
import re
import urllib.request
from datetime import datetime, timezone
from html import escape
from urllib.parse import quote

FIREBASE_BASE_URL = "https://yemenplaza-8d9d8-default-rtdb.europe-west1.firebasedatabase.app"
SITE_BASE_URL = os.environ.get("SITE_BASE_URL", "https://yemenplaza-spec.github.io/Yemenplaza").rstrip("/")
WHATSAPP_NUMBER = "967772020339"
EXCHANGE_RATE = 140
FALLBACK_IMG = "https://blogger.googleusercontent.com/img/a/AVvXsEgr0hNnNS-5JuIFniIGybPWlQAtgmVTjUrR2b3RsiZR3h0zQT2-k77sCGXWrklKUF4O-MtgEx_5jyV3P-P-uCNZ131itiYev4asNLj6EM4IIHk2W5sOFwSQ9tA1-ILXAnz1PRdI8PTIl75h-d8U55rH4qLnUY0ZzI3tyeeysFGCp_sXMETv6PgfgQPSwCY"


def strip_html(text):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", str(text or ""))).strip()


def normalize_img(url):
    if not isinstance(url, str):
        return ""
    u = url.strip()
    if not u or "blank" in u or "placeholder" in u:
        return ""
    if "googleusercontent.com" in u:
        u = re.sub(r"/s\d+(-[a-zA-Z0-9-]+)?/", "/s640/", u)
        u = re.sub(r"([?&])s=\d+", r"\1s=640", u)
    return u


def extract_price(item, title, desc):
    raw = item.get("price") if "price" in item else item.get("priceYER", item.get("السعر", 0))
    if isinstance(raw, (int, float)) and raw > 0:
        return int(raw)
    digits_map = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
    norm = strip_html(f"{raw or ''} {title} {desc}").translate(digits_map)
    m = re.search(r"(\d[\d,]*)\s*(ر\.ي|ريال|ريال يمني|YER|السعر|سعر)", norm, re.I)
    if m:
        d = re.sub(r"[^0-9]", "", m.group(1))
        if d:
            return int(d)
    if raw is not None:
        d = re.sub(r"[^0-9]", "", str(raw).translate(digits_map))
        if d:
            return int(d)
    return 0


def collect_images(item):
    imgs = []

    def add(v):
        if isinstance(v, str):
            u = normalize_img(v)
            if u and u not in imgs:
                imgs.append(u)
        elif isinstance(v, dict):
            add(v.get("url") or v.get("src") or v.get("image"))

    raw_imgs = item.get("images")
    if isinstance(raw_imgs, list):
        for x in raw_imgs:
            add(x)
    elif isinstance(raw_imgs, dict):
        for x in raw_imgs.values():
            add(x)
    elif isinstance(raw_imgs, str) and raw_imgs.strip():
        for part in re.split(r"[\s,]+", raw_imgs.strip()):
            add(part)

    for k in ["image", "image1", "image2", "image3", "img", "img1", "photo", "imageUrl", "الصورة", "رابط_الصورة"]:
        add(item.get(k))

    return imgs or [FALLBACK_IMG]


def fetch_products():
    for ep in [f"{FIREBASE_BASE_URL}/products.json", f"{FIREBASE_BASE_URL}/.json"]:
        try:
            req = urllib.request.Request(ep, headers={"User-Agent": "YemenPlaza-SEO/1.0"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if not data:
                continue
            src = data
            if isinstance(data, dict):
                for n in ["products", "items", "catalog", "store", "goods"]:
                    if isinstance(data.get(n), dict):
                        src = data[n]
                        break
            pairs = enumerate(src) if isinstance(src, list) else src.items()
            out = []
            for k, item in pairs:
                if not isinstance(item, dict):
                    continue
                if item.get("active") is False or item.get("hidden") is True:
                    continue
                title = str(
                    item.get("title")
                    or item.get("name")
                    or item.get("productName")
                    or item.get("الاسم")
                    or item.get("العنوان")
                    or ""
                ).strip()
                desc_raw = str(
                    item.get("description")
                    or item.get("desc")
                    or item.get("details")
                    or item.get("specs")
                    or item.get("الوصف")
                    or item.get("المواصفات")
                    or ""
                ).strip()
                if not title and not desc_raw:
                    continue
                safe_title = title or "منتج يمن بلازا"
                pid = "fb_" + re.sub(r"[^a-zA-Z0-9_-]", "", str(k))
                desc_clean = strip_html(desc_raw)
                meta_desc = (
                    (desc_clean[:157] + "...")
                    if len(desc_clean) > 160
                    else (desc_clean or f"{safe_title} - متوفر في متجر يمن بلازا بأفضل الأسعار.")
                )
                price = extract_price(item, safe_title, desc_clean)
                imgs = collect_images(item)
                cat = (
                    str(item.get("category") or item.get("label") or item.get("section") or item.get("القسم") or "منتجات متنوعة").strip()
                    or "منتجات متنوعة"
                )
                out.append(
                    {
                        "id": pid,
                        "title": safe_title,
                        "desc_clean": desc_clean,
                        "meta_desc": meta_desc,
                        "price": price,
                        "images": imgs,
                        "main_image": imgs[0],
                        "category": cat,
                    }
                )
            if out:
                return out
        except Exception as e:
            print("Fetch error:", e)
    return []


def render_related_card(r):
    r_href = "./" + quote(r["id"]) + ".html"
    r_img = escape(r["main_image"])
    r_title = escape(r["title"])
    r_price = f"{r['price']:,} ر.ي" if r["price"] > 0 else "للاستفسار"
    return (
        f'<a href="{r_href}" style="background:#fff;border:1px solid #E8ECF1;border-radius:16px;padding:10px;text-decoration:none;color:inherit;display:flex;flex-direction:column;">'
        f'<img src="{r_img}" alt="{r_title}" loading="lazy" style="width:100%;aspect-ratio:1/1;object-fit:cover;border-radius:12px;" />'
        f'<h3 style="font-size:13px;font-weight:800;margin:8px 0 4px;color:#0F1A2C;">{r_title}</h3>'
        f'<div style="font-size:13px;font-weight:700;color:#1A2F4A;">{escape(r_price)}</div>'
        f'</a>'
    )


def render_product_page(prod, related):
    pid_q = quote(prod["id"])
    url = f"{SITE_BASE_URL}/products/{pid_q}.html"
    p_yer = prod["price"]
    p_sar = round(p_yer / EXCHANGE_RATE) if p_yer > 0 else 0
    price_txt = f"{p_yer:,} ر.ي ({p_sar} ر.س)" if p_yer > 0 else "للاستفسار"
    schema_price = str(p_yer) if p_yer > 0 else "1"
    wa_q = quote(f"السلام عليكم، أريد طلب: {prod['title']}\nالعدد: 1\nالسعر: {price_txt}")
    wa_url = f"https://wa.me/{WHATSAPP_NUMBER}?text={wa_q}"
    ld = {
        "@context": "https://schema.org",
        "@type": "Product",
        "name": prod["title"],
        "image": prod["images"],
        "description": prod["meta_desc"],
        "sku": prod["id"],
        "category": prod["category"],
        "brand": {"@type": "Brand", "name": "يمن بلازا"},
        "offers": {
            "@type": "Offer",
            "url": url,
            "priceCurrency": "YER",
            "price": schema_price,
            "priceValidUntil": "2027-12-31",
            "availability": "https://schema.org/InStock",
            "seller": {"@type": "Organization", "name": "يمن بلازا"},
        },
    }
    thumbs = "".join(
        f'<img src="{escape(im)}" alt="{escape(prod["title"])} - صورة {i+1}" loading="lazy" onclick="document.getElementById(\'mainImg\').src=this.src" style="width:68px;height:68px;object-fit:cover;border-radius:10px;border:2px solid #E2E8F0;cursor:pointer;" />'
        for i, im in enumerate(prod["images"])
    )
    rel_cards = "".join(render_related_card(r) for r in related[:4])
    body_desc = escape(prod["desc_clean"] or prod["meta_desc"])
    lines = [
        "<!DOCTYPE html>",
        '<html dir="rtl" lang="ar">',
        "<head>",
        '<meta charset="UTF-8" />',
        '<meta name="viewport" content="width=device-width, initial-scale=1" />',
        '<meta name="robots" content="index, follow, max-snippet:-1, max-image-preview:large" />',
        f"<title>{escape(prod['title'])} | يمن بلازا</title>",
        f'<meta name="description" content="{escape(prod["meta_desc"])}" />',
        f'<link rel="canonical" href="{escape(url)}" />',
        f'<meta property="og:title" content="{escape(prod["title"])} | يمن بلازا" />',
        f'<meta property="og:description" content="{escape(prod["meta_desc"])}" />',
        f'<meta property="og:image" content="{escape(prod["main_image"])}" />',
        f'<meta property="og:url" content="{escape(url)}" />',
        '<meta property="og:type" content="product" />',
        '<meta property="og:site_name" content="يمن بلازا" />',
        '<meta name="twitter:card" content="summary_large_image" />',
        f'<meta name="twitter:title" content="{escape(prod["title"])} | يمن بلازا" />',
        f'<meta name="twitter:description" content="{escape(prod["meta_desc"])}" />',
        f'<meta name="twitter:image" content="{escape(prod["main_image"])}" />',
        '<link href="https://fonts.googleapis.com/css2?family=Tajawal:wght@400;500;700;800&display=swap" rel="stylesheet" />',
        f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>',
        "<style>*{margin:0;padding:0;box-sizing:border-box}body{font-family:\'Tajawal\',sans-serif;background:#F7F9FC;color:#1E2A3E;line-height:1.7}header{background:#0F1A2C;color:#fff;padding:22px 16px;text-align:center;border-bottom:3px solid #D4A853}header a{color:#D4A853;text-decoration:none;font-weight:800;font-size:22px}.wrap{max-width:980px;margin:24px auto;padding:0 14px}.box{background:#fff;border:1px solid #E2E8F0;border-radius:20px;padding:20px;display:grid;grid-template-columns:1fr 1.2fr;gap:24px}@media(max-width:768px){.box{grid-template-columns:1fr}}.main-img{width:100%;aspect-ratio:1/1;object-fit:contain;background:#F8FAFC;border-radius:16px}.price-box{background:#F8FAFC;border:1px dashed #D4A853;border-radius:40px;padding:12px;font-size:19px;font-weight:800;margin:14px 0;text-align:center}.desc-box{background:#F8FAFC;border-radius:14px;padding:14px;font-size:14px;white-space:pre-line;margin:14px 0}.actions{display:flex;gap:10px;flex-wrap:wrap}.btn{flex:1;min-width:150px;text-align:center;padding:12px;border-radius:40px;text-decoration:none;font-weight:800}.btn-wa{background:#25D366;color:#fff}.btn-home{background:#0F1A2C;color:#D4A853}.rel{display:grid;grid-template-columns:repeat(auto-fill,minmax(190px,1fr));gap:14px;margin-top:14px}footer{background:#0F1A2C;color:#eee;text-align:center;padding:22px;margin-top:36px;border-top:3px solid #D4A853}</style>",
        "</head><body>",
        '<header><a href="../">يمن بلازا - Yemen Plaza</a></header>',
        '<main class="wrap">',
        f'<div style="margin-bottom:14px;font-size:13px;color:#64748B"><a href="../" style="color:#0F1A2C;text-decoration:none;font-weight:700">الرئيسية</a> / <span>{escape(prod["category"])}</span> / <span>{escape(prod["title"])}</span></div>',
        '<article class="box">',
        f'<div><img id="mainImg" class="main-img" src="{escape(prod["main_image"])}" alt="{escape(prod["title"])}" /><div style="display:flex;gap:8px;margin-top:10px;flex-wrap:wrap">{thumbs}</div></div>',
        f'<div><span style="background:#F1F5F9;padding:4px 12px;border-radius:30px;font-size:12px;font-weight:700">القسم: {escape(prod["category"])}</span><h1 style="font-size:22px;font-weight:800;margin-top:8px;color:#0F1A2C">{escape(prod["title"])}</h1><div class="price-box">💰 {escape(price_txt)}</div><div class="desc-box">{body_desc}</div><div class="actions"><a class="btn btn-wa" href="{escape(wa_url)}" target="_blank" rel="noopener noreferrer">💬 طلب عبر واتساب</a><a class="btn btn-home" href="../">🏠 العودة للمتجر</a></div></div>',
        "</article>",
        f'<section style="margin-top:30px"><h2 style="font-size:19px;font-weight:800;color:#0F1A2C">منتجات ذات صلة</h2><div class="rel">{rel_cards}</div></section>',
        "</main>",
        "<footer><p>جميع الحقوق محفوظة © 2026 - يمن بلازا | للتواصل: 772020339 | yemenplaza@gmail.com</p></footer>",
        "</body></html>",
    ]
    return "\n".join(lines)


def main():
    os.makedirs("products", exist_ok=True)
    prods = fetch_products()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    urls = [
        f"  <url>\n    <loc>{SITE_BASE_URL}/</loc>\n    <lastmod>{today}</lastmod>\n    <changefreq>daily</changefreq>\n    <priority>1.0</priority>\n  </url>"
    ]
    for i, p in enumerate(prods):
        rel = [x for j, x in enumerate(prods) if j != i]
        with open(os.path.join("products", f"{p['id']}.html"), "w", encoding="utf-8") as f:
            f.write(render_product_page(p, rel))
        ploc = f"{SITE_BASE_URL}/products/{quote(p['id'])}.html"
        urls.append(
            f"  <url>\n    <loc>{escape(ploc)}</loc>\n    <lastmod>{today}</lastmod>\n    <changefreq>weekly</changefreq>\n    <priority>0.8</priority>\n    <image:image>\n      <image:loc>{escape(p['main_image'])}</image:loc>\n      <image:title>{escape(p['title'])}</image:title>\n    </image:image>\n  </url>"
        )
    sm = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">\n'
        + "\n".join(urls)
        + "\n</urlset>\n"
    )
    with open("sitemap.xml", "w", encoding="utf-8") as f:
        f.write(sm)
    with open("robots.txt", "w", encoding="utf-8") as f:
        f.write(f"User-agent: *\nAllow: /\n\nSitemap: {SITE_BASE_URL}/sitemap.xml\n")
    with open("products_manifest.json", "w", encoding="utf-8") as f:
        json.dump({"generatedAt": now_iso, "productsCount": len(prods)}, f, ensure_ascii=False, indent=2)
    print("Built", len(prods), "pages")


if __name__ == "__main__":
    main()
