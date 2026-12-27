"""Downloads real train photos from Wikimedia Commons (free licences) into static/photos.
Runs on your laptop and needs internet once. Already downloaded photos are kept."""
import html
import json
import os
import re
import time
import urllib.parse
import urllib.request

FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "photos")
CREDITS = os.path.join(FOLDER, "credits.json")
API = "https://commons.wikimedia.org/w/api.php"
AGENT = "RailFlowStudentProject/2.0 (college mini project; low volume)"

# name: (search words, how many photos)
WANTED = {
    "hero": ("Vande Bharat Express train", 1),
    "bolt": ("Vande Bharat trainset", 4),
    "royal": ("Rajdhani Express train", 4),
    "century": ("Shatabdi Express train", 4),
    "superfast": ("WAP-7 locomotive train", 4),
    "intercity": ("double decker train India", 3),
    "heritage": ("Nilgiri Mountain Railway steam train", 3),
    "japan": ("Shinkansen N700S", 1),
    "france": ("TGV Duplex train", 1),
    "germany": ("ICE 4 train Deutsche Bahn", 1),
    "swiss": ("Glacier Express train", 1),
    "china": ("Fuxing high-speed train", 1),
}
SKIP = re.compile(r"interior|inside|seat|map|logo|diagram|ticket|toilet|food|sign|board|model|accident|crash|derail|fire", re.I)


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def clean(text):
    return html.unescape(re.sub(r"<[^>]+>", "", text or "")).strip()[:80]


def search(words):
    params = {"action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
              "gsrsearch": words + " filetype:bitmap", "gsrlimit": 30, "prop": "imageinfo",
              "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1280}
    data = json.loads(fetch(API + "?" + urllib.parse.urlencode(params)))
    pages = sorted(data.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 0))
    for page in pages:
        info = page.get("imageinfo", [{}])[0]
        meta = info.get("extmetadata", {})
        licence = clean(meta.get("LicenseShortName", {}).get("value"))
        ratio = info.get("width", 0) / max(info.get("height", 1), 1)
        if (info.get("mime") == "image/jpeg" and info.get("width", 0) >= 1000 and 1.25 <= ratio <= 2.3
                and not SKIP.search(page["title"]) and re.match(r"CC|Public domain", licence, re.I)):
            yield {"url": info.get("thumburl") or info["url"], "title": page["title"][5:],
                   "author": clean(meta.get("Artist", {}).get("value")) or "Unknown",
                   "license": licence, "page": info.get("descriptionurl", "")}


def main():
    os.makedirs(FOLDER, exist_ok=True)
    try:
        with open(CREDITS, encoding="utf-8") as f:
            credits = json.load(f)
    except (OSError, ValueError):
        credits = {}
    used = {c["title"] for c in credits.values()}
    for name, (words, count) in WANTED.items():
        missing = [f"{name}_{i}.jpg" for i in range(1, count + 1)
                   if not os.path.exists(os.path.join(FOLDER, f"{name}_{i}.jpg"))]
        if not missing:
            continue
        print("Getting photos:", words)
        try:
            for photo in search(words):
                if not missing:
                    break
                if photo["title"] in used:
                    continue
                image = fetch(photo.pop("url"))
                filename = missing.pop(0)
                with open(os.path.join(FOLDER, filename), "wb") as f:
                    f.write(image)
                credits[filename] = photo
                used.add(photo["title"])
                time.sleep(1)
        except Exception as error:      # offline or busy server: the website still works
            print("  could not download:", error)
        with open(CREDITS, "w", encoding="utf-8") as f:
            json.dump(credits, f, indent=1)
        time.sleep(1)
    total = len([f for f in os.listdir(FOLDER) if f.endswith(".jpg")])
    print(f"{total} photo(s) ready in static/photos")


if __name__ == "__main__":
    main()
