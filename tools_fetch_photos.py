#!/usr/bin/env python3
"""Download the bundled galaxy photos from the NASA Image and Video Library (images.nasa.gov).
NASA imagery is generally not copyrighted; credits are kept in photos/credits.json.
Usage: python3 tools_fetch_photos.py [nasa_id ...]"""
import io, json, sys, urllib.request
from pathlib import Path
from PIL import Image

IDS = ["PIA04230", "PIA04224", "PIA04217", "PIA10392", "PIA10387", "PIA09579", "PIA10389", "PIA10388", "PIA10391",
       "PIA04213", "PIA04209", "PIA08093", "PIA21087", "GSFC_20171208_Archive_e000117", "GSFC_20171208_Archive_e002154",
       "GSFC_20171208_Archive_e000877", "GSFC_20171208_Archive_e000539", "GSFC_20171208_Archive_e000207", "GSFC_20171208_Archive_e000097"]
OUT = Path(__file__).resolve().parent / "photos"


def get(url):
    with urllib.request.urlopen(url, timeout=60) as r:
        return r.read()


def fetch(nasa_id, out=OUT, max_side=2600, min_side=1400):
    meta = json.loads(get(f"https://images-api.nasa.gov/search?nasa_id={nasa_id}"))["collection"]["items"][0]["data"][0]
    assets = [i["href"] for i in json.loads(get(f"https://images-api.nasa.gov/asset/{nasa_id}"))["collection"]["items"]]
    pick = next((a for p in ("~orig.jpg", "~large.jpg") for a in assets if a.endswith(p)), None)
    im = Image.open(io.BytesIO(get(pick.replace("http://", "https://")))).convert("RGB")
    if min(im.size) < min_side:
        raise ValueError(f"too small {im.size}")
    im.thumbnail((max_side, max_side), Image.LANCZOS)
    im.save(out / f"{nasa_id}.jpg", quality=86, optimize=True)
    return {"file": f"{nasa_id}.jpg", "title": meta["title"], "credit": meta.get("secondary_creator") or meta.get("photographer") or "NASA",
            "center": meta.get("center"), "source": f"https://images.nasa.gov/details/{nasa_id}"}


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True); credits = []
    for i in sys.argv[1:] or IDS:
        try:
            credits.append(fetch(i)); print("ok", i, credits[-1]["title"])
        except Exception as e:
            print("skip", i, e)
    (OUT / "credits.json").write_text(json.dumps(credits, indent=2))
