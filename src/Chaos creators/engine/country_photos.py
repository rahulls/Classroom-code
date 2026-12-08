"""Guess the Country: one free-licence Wikimedia Commons photo for each country in games/country/countries.json.

    python country_photos.py [codes...]      (no codes: every country that has no photo yet)

Saves games/country/photos/<code>.jpg (1600 px wide at most) and adds its credit to photos/CREDITS.json:
{"<code>": {"file", "license", "artist", "page"}}. Only free licences (CC0, public domain, CC BY, CC BY-SA), the same
rule as the studio's picture picker. A landscape photo at least 1200 px wide is preferred.
"""
import io
import json
import pathlib
import re
import sys
import time
import urllib.parse
import urllib.error
import urllib.request

from PIL import Image

GAMES = pathlib.Path(__file__).resolve().parent.parent / "games"
OUT = GAMES / "country" / "photos"
API = "https://commons.wikimedia.org/w/api.php"
UA = {"User-Agent": "RSC-Classroom-Media/1.0 (private educational video tool)"}
FREE = re.compile(r"^(cc0|public domain|pd\b|no restrictions|cc[ -]by(-sa)?[ -]\d)", re.I)
NOT_FREE = re.compile(r"\bnc\b|\bnd\b|non-?commercial|no ?deriv", re.I)


def strip(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html or "")).strip()


def get(url, tries=5):
    for i in range(tries):           # Wikimedia asks automated clients to slow down (HTTP 429): wait and try again
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as ex:
            if ex.code != 429 or i == tries - 1:
                raise
            time.sleep(15 * (i + 1))


def search(query, must=None, file=None):
    q = dict(action="query", format="json", generator="search", gsrsearch=f"{query} filetype:bitmap", gsrnamespace="6", gsrlimit="40",
             prop="imageinfo", iiprop="url|size|extmetadata|mime", iiurlwidth="1600", iiextmetadatafilter="LicenseShortName|Artist")
    if file:                       # a photo picked by hand: exactly that file
        q = {k: v for k, v in q.items() if not k.startswith("gsr") and k != "generator"}
        q["titles"] = "File:" + file
    data = json.loads(get(API + "?" + urllib.parse.urlencode(q)))
    pages = sorted((data.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 99))
    out = []
    for p in pages:
        ii = (p.get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata") or {}
        lic = strip((meta.get("LicenseShortName") or {}).get("value", ""))
        if not FREE.search(lic) or NOT_FREE.search(lic) or ii.get("mime") != "image/jpeg":
            continue
        w, h = ii.get("width", 0), ii.get("height", 0)
        out.append(dict(title=p["title"].removeprefix("File:"), url=ii.get("thumburl") or ii.get("url"), w=w, h=h, license=lic,
                        artist=strip((meta.get("Artist") or {}).get("value", ""))[:80] or "unknown", page=ii.get("descriptionurl", "")))
    if must:                       # e.g. "Bangladesh" so a photo of the Indian side isn't picked
        out = [x for x in out if re.search(must, x["title"], re.I)]
    good = [x for x in out if x["w"] >= 1200 and 1.2 <= x["w"] / max(1, x["h"]) <= 2.0]
    return (good or [x for x in out if x["w"] > x["h"]])[:1]


def main(codes):
    data = json.loads((GAMES / "country" / "countries.json").read_text(encoding="utf-8"))["countries"]
    OUT.mkdir(parents=True, exist_ok=True)
    cred_path = OUT / "CREDITS.json"
    credits = json.loads(cred_path.read_text(encoding="utf-8")) if cred_path.is_file() else {}
    for ct in data:
        code = ct["code"]
        if codes and code not in codes:
            continue
        if not codes and (OUT / f"{code}.jpg").is_file():
            continue
        try:
            hit = search(ct.get("search") or ct["photo"], ct.get("must"), ct.get("file"))
            if not hit:
                print(f"{code}: no free photo found for '{ct['photo']}'", flush=True)
                continue
            h = hit[0]
            im = Image.open(io.BytesIO(get(h["url"]))).convert("RGB")
            if im.width > 1600:
                im = im.resize((1600, round(im.height * 1600 / im.width)), Image.LANCZOS)
            im.save(OUT / f"{code}.jpg", quality=88)
            credits[code] = dict(file=h["title"], license=h["license"], artist=h["artist"], page=h["page"])
            cred_path.write_text(json.dumps(credits, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"{code}: {h['title']} ({h['license']}, {h['artist']}) {im.width}x{im.height}", flush=True)
        except Exception as ex:      # one failure shouldn't stop the rest
            print(f"{code}: failed ({ex})", flush=True)
        time.sleep(4.0)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(set(sys.argv[1:]))
