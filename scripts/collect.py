#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""غِرْبال (Ghirbal) collector.

Fetches every feed listed in sources.json, keeps the environment stories,
classifies each one by topic and country, and merges the result into the
monthly archive under data/. Standard library only: no install step, no
database, no API key.

Run:  python3 scripts/collect.py [--only SOURCE_ID] [--limit N] [--dry-run]
"""

import argparse
import gzip
import hashlib
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
ITEMS_DIR = os.path.join(DATA, "items")
SOURCES_FILE = os.path.join(ROOT, "sources.json")
INDEX_FILE = os.path.join(DATA, "index.json")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
TIMEOUT = 30
MAX_PER_SOURCE = 80
SUMMARY_CHARS = 240

# --------------------------------------------------------------------------
# Topics. Arabic stems are written without the article so that «مناخ» also
# matches «المناخ» and «مناخية».
# --------------------------------------------------------------------------

TOPICS = {
    "climate": {
        "ar": "المناخ", "en": "Climate",
        "kw": [
            # Arabic stems, written without the article so «مناخ» also catches «المناخ».
            "مناخ", "احتباس حراري", "انبعاثات", "كربون", "جفاف", "موجة حارة", "موجات حارة",
            "حرارة قياسية", "كوب2", "كوب 2", "آي بي سي سي", "التكيف المناخي", "طقس متطرف",
            "فيضان", "فيضانات", "أمطار غزيرة", "تصحر", "الجفاف", "احترار",
            "climate", "warming", "emission", "carbon", "greenhouse", "cop2", "cop 2",
            "ipcc", "drought", "heatwave", "heat wave", "extreme weather", "net zero",
            "decarbon", "adaptation", "mitigation", "el niño", "el nino", "la niña",
            "flood", "rainfall", "temperature rise", "unfccc", "paris agreement",
            "loss and damage", "climate finance", "carbon market", "climate change",
        ],
    },
    "water": {
        "ar": "المياه", "en": "Water",
        "kw": [
            "مياه", "نيل", "السد العالي", "سد النهضة", "ري ", "الري", "تحلية", "جوفية",
            "صرف صحي", "صرف زراعي", "شح المياه", "أزمة المياه", "بحيرة", "بحيرات",
            "نهر", "أنهار", "مياه الشرب", "محطة معالجة", "عطش", "خزان جوفي",
            "water", "nile", "dam", "irrigation", "groundwater", "aquifer",
            "desalination", "wastewater", "water scarcity", "water crisis",
            "reservoir", "river", "lake", "drinking water", "sanitation",
            "watershed", "water stress", "transboundary",
        ],
    },
    "agriculture": {
        "ar": "الزراعة والزراعة البيئية", "en": "Agriculture & agroecology",
        "kw": [
            "زراع", "مزارع", "فلاح", "محصول", "محاصيل", "أمن غذائي", "سماد", "أسمدة",
            "مبيد", "تربة", "الثروة الحيوانية", "بذور", "حصاد", "إنتاج غذائي",
            "الزراعة البيئية", "الزراعة العضوية", "الأغذية", "قمح", "أرز", "نخيل",
            "رعي", "استصلاح الأراضي", "الأمن الغذائي",
            "agricultur", "farm", "farmer", "crop", "harvest", "food security",
            "fertiliz", "pesticid", "soil", "livestock", "seed", "pastoral",
            "agroecolog", "organic farm", "wheat", "rice", "food system",
            "land degradation", "desertification", "fishery", "fisheries",
            "aquaculture", "smallholder",
        ],
    },
    "pollution": {
        "ar": "التلوث", "en": "Pollution",
        "kw": [
            "تلوث", "ملوث", "نفايات", "مخلفات", "قمامة", "جودة الهواء", "دخان",
            "بلاستيك", "سموم", "مواد كيميائية", "مياه الصرف", "ردم", "حرق النفايات",
            "ضجيج", "زئبق", "رصاص", "تسرب نفطي", "عوادم",
            "pollution", "pollut", "waste", "landfill", "plastic", "air quality",
            "smog", "toxic", "chemical", "sewage", "incinerat", "dumpsite",
            "contaminat", "particulate", "lead poisoning", "mercury", "oil spill",
        ],
    },
    "biodiversity": {
        "ar": "التنوع البيولوجي", "en": "Biodiversity",
        "kw": [
            "تنوع بيولوجي", "الحياة البرية", "الحياة الفطرية", "محمية", "محميات",
            "انقراض", "أنواع مهددة", "أسماك", "شعاب مرجانية", "غابة", "غابات",
            "أشجار", "مانجروف", "طيور مهاجرة", "صيد جائر", "نظام بيئي", "نظم بيئية",
            "محمية طبيعية", "أحياء بحرية", "سلاحف", "قرش", "شعاب",
            "biodiversity", "wildlife", "species", "conservation", "extinction",
            "endangered", "habitat", "protected area", "national park", "reef",
            "forest", "mangrove", "wetland", "migratory", "poach", "ecosystem",
            "coral", "marine life", "sanctuary", "game reserve", "ranger",
        ],
    },
    "energy": {
        "ar": "الطاقة", "en": "Energy",
        "kw": [
            "طاقة", "الطاقة الشمسية", "طاقة الرياح", "كهرباء", "وقود", "نفط", "بترول",
            "غاز طبيعي", "هيدروجين", "متجددة", "الطاقة المتجددة", "فحم",
            "شبكة الكهرباء", "تكرير", "ديزل", "بنزين", "محطة كهرباء",
            "انقطاع الكهرباء", "نووي", "أنابيب الغاز",
            "energy", "solar", "wind farm", "wind power", "renewable", "electricity",
            "power grid", "grid", "fossil", "coal", "oil", "petrol", "diesel",
            "gas field", "natural gas", "hydrogen", "hydropower", "nuclear",
            "battery", "geothermal", "refinery", "power plant", "blackout",
            "lng", "fuel", "pipeline",
        ],
    },
    "policy": {
        "ar": "السياسات والقوانين", "en": "Policy & law",
        "kw": [
            "قانون", "تشريع", "لائحة", "مرسوم", "معاهدة", "اتفاقية", "قمة المناخ",
            "وزارة البيئة", "جهاز شئون البيئة", "حظر", "غرامة", "محكمة", "برلمان",
            "مجلس النواب", "سياسة بيئية", "استراتيجية", "خطة وطنية", "قرار جمهوري",
            "تقييم الأثر البيئي", "قانون البيئة", "cop27", "cop28", "cop29", "cop30",
            "cop31", "cop32", "قمة المناخ",
            "law", "legislation", "regulation", "decree", "treaty", "agreement",
            "summit", "cop27", "cop28", "cop29", "cop30", "cop31", "cop32",
            "ministry of environment", "environmental agency", "parliament",
            "court", "ban ", "fine", "subsidy", "policy", "strategy", "framework",
            "unep", "sdg", "environmental impact", "carbon tax", "ets",
            "green bond", "minister of environment", "eia", "convention",
        ],
    },
}

# Countries: code -> (Arabic names, English names). Egypt first, then Africa.
COUNTRIES = {
    "EG": (["مصر", "القاهرة", "الإسكندرية", "الاسكندرية", "الدلتا", "سيناء", "أسوان",
            "الأقصر", "الصعيد", "الجيزة", "السويس", "بورسعيد", "مرسى مطروح",
            "البحر الأحمر", "العين السخنة", "شرم الشيخ"],
           ["egypt", "cairo", "alexandria", "nile delta", "sinai", "aswan", "luxor",
            "giza", "suez", "portsaid", "port said", "marsa matruh", "hurghada",
            "sharm el-sheikh", "red sea governorate"]),
    "SD": (["السودان", "الخرطوم", "دارفور", "كسلا"], ["sudan", "khartoum", "darfur"]),
    "SS": (["جنوب السودان", "جوبا"], ["south sudan", "juba"]),
    "LY": (["ليبيا", "طرابلس الليبية", "بنغازي"], ["libya", "benghazi", "tripoli, libya"]),
    "TN": (["تونس"], ["tunisia", "tunis"]),
    "DZ": (["الجزائر"], ["algeria", "algiers"]),
    "MA": (["المغرب", "الدار البيضاء", "مراكش"], ["morocco", "rabat", "casablanca", "marrakesh"]),
    "MR": (["موريتانيا", "نواكشوط"], ["mauritania", "nouakchott"]),
    "NG": (["نيجيريا", "لاجوس", "أبوجا"], ["nigeria", "lagos", "abuja"]),
    "GH": (["غانا", "أكرا"], ["ghana", "accra"]),
    "KE": (["كينيا", "نيروبي"], ["kenya", "nairobi"]),
    "TZ": (["تنزانيا", "دار السلام"], ["tanzania", "dar es salaam", "dodoma"]),
    "UG": (["أوغندا", "كمبالا"], ["uganda", "kampala"]),
    "ET": (["إثيوبيا", "أديس أبابا", "سد النهضة"], ["ethiopia", "addis ababa", "gerd"]),
    "ER": (["إريتريا", "أسمرة"], ["eritrea", "asmara"]),
    "SO": (["الصومال", "مقديشو"], ["somalia", "mogadishu"]),
    "DJ": (["جيبوتي"], ["djibouti"]),
    "ZA": (["جنوب أفريقيا", "جوهانسبرج", "كيب تاون", "بريتوريا"], ["south africa", "johannesburg", "cape town", "pretoria", "durban"]),
    "ZW": (["زيمبابوي", "هراري"], ["zimbabwe", "harare"]),
    "ZM": (["زامبيا", "لوساكا"], ["zambia", "lusaka"]),
    "MW": (["مالاوي", "ليلونجوي"], ["malawi", "lilongwe"]),
    "MZ": (["موزمبيق", "مابوتو"], ["mozambique", "maputo"]),
    "BW": (["بوتسوانا", "جابورون"], ["botswana", "gaborone"]),
    "NA": (["ناميبيا", "ويندهوك"], ["namibia", "windhoek"]),
    "AO": (["أنغولا", "لواندا"], ["angola", "luanda"]),
    "CD": (["الكونغو الديمقراطية", "كينشاسا"], ["democratic republic of the congo", "dr congo", "drc", "kinshasa"]),
    "CG": (["الكونغو برازافيل"], ["republic of the congo", "brazzaville"]),
    "CM": (["الكاميرون", "ياوندي"], ["cameroon", "yaounde"]),
    "TD": (["تشاد", "إنجمينا"], ["chad", "n'djamena"]),
    "NE": (["النيجر", "نيامي"], ["niger", "niamey"]),
    "ML": (["مالي", "باماكو"], ["mali", "bamako"]),
    "BF": (["بوركينا فاسو", "واغادوغو"], ["burkina faso", "ouagadougou"]),
    "SN": (["السنغال", "داكار"], ["senegal", "dakar"]),
    "CI": (["ساحل العاج", "أبيدجان"], ["ivory coast", "côte d'ivoire", "cote d'ivoire", "abidjan"]),
    "GN": (["غينيا", "كوناكري"], ["guinea", "conakry"]),
    "GM": (["غامبيا", "بانجول"], ["gambia", "banjul"]),
    "SL": (["سيراليون", "فريتاون"], ["sierra leone", "freetown"]),
    "LR": (["ليبيريا", "مونروفيا"], ["liberia", "monrovia"]),
    "TG": (["توجو", "لومي"], ["togo", "lome"]),
    "BJ": (["بنين", "بورتو نوفو"], ["benin", "cotonou"]),
    "GW": (["غينيا بيساو"], ["guinea-bissau", "bissau"]),
    "CV": (["الرأس الأخضر"], ["cape verde", "cabo verde"]),
    "GM2": ([], []),
    "RW": (["رواندا", "كيغالي"], ["rwanda", "kigali"]),
    "BI": (["بوروندي", "بوجومبورا"], ["burundi", "bujumbura", "gitega"]),
    "MG": (["مدغشقر", "أنتاناناريفو"], ["madagascar", "antananarivo"]),
    "MU": (["موريشيوس"], ["mauritius"]),
    "SC": (["سيشل"], ["seychelles"]),
    "KM": (["جزر القمر", "موروني"], ["comoros", "moroni"]),
    "GA": (["الجابون", "ليبرفيل"], ["gabon", "libreville"]),
    "GQ": (["غينيا الاستوائية"], ["equatorial guinea"]),
    "ST": (["ساو تومي"], ["sao tome", "são tomé"]),
    "CF": (["أفريقيا الوسطى", "بانغي"], ["central african republic", "bangui"]),
    "LS": (["ليسوتو", "ماسيرو"], ["lesotho", "maseru"]),
    "SZ": (["إسواتيني", "سوازيلاند"], ["eswatini", "swaziland", "mbabane"]),
}

# A short, unambiguous vocabulary. Items from a general news feed must contain at
# least one of these; the wider topic vocabulary alone is too loose ("Rivers boat
# mishap" is not a water story).
STRONG = [
    "البيئة", "بيئي", "بيئية", "المناخ", "التغير المناخي", "تغير المناخي", "الاحتباس الحراري",
    "الانبعاثات", "انبعاثات", "الكربون", "كربون", "الجفاف", "التصحر", "التلوث", "ملوث",
    "النفايات", "المخلفات", "التنوع البيولوجي", "الحياة البرية", "الحياة الفطرية",
    "المحميات", "محمية", "انقراض", "الغابات", "التشجير", "الزراعة", "زراعي",
    "المزارعين", "الزراعة البيئية", "الأمن الغذائي", "أمن غذائي", "الطاقة المتجددة",
    "الطاقة الشمسية", "طاقة الرياح", "تحلية", "مياه الصرف", "ندرة المياه",
    "أزمة المياه", "الغطاء النباتي", "الشعاب المرجانية", "الصرف الصناعي", "الأسمدة",
    "المبيدات", "الاستدامة", "استدامة", "التربة", "الفيضانات", "فيضان", "موجة حارة",
    "جهاز شئون البيئة", "وزارة البيئة", "كوب27", "كوب28", "كوب29", "كوب30",
    "environment", "climate", "emission", "carbon", "greenhouse", "biodiversity",
    "wildlife", "pollution", "pollut", "conservation", "ecosystem", "deforestation",
    "desertification", "drought", "water scarcity", "wastewater", "sewage", "landfill",
    "recycl", "renewable", "solar power", "solar energy", "wind power", "hydropower",
    "agricultur", "farmer", "food security", "agroecolog", "fertiliz", "pesticid",
    "protected area", "national park", "mangrove", "wetland", "endangered",
    "extinction", "flood", "heatwave", "heat wave", "ipcc", "cop27", "cop28",
    "cop29", "cop30", "unfccc", "sustainability", "sustainable development",
    "energy transition", "oil spill", "air quality", "sanitation", "irrigation",
    "water crisis", "nile", "climate change", "global warming", "decarbon",
]

REGIONS = {
    "north-africa": (["شمال أفريقيا", "المغرب العربي"], ["north africa", "maghreb"]),
    "west-africa": (["غرب أفريقيا"], ["west africa", "ecowas"]),
    "east-africa": (["شرق أفريقيا"], ["east africa"]),
    "horn": (["القرن الأفريقي"], ["horn of africa"]),
    "sahel": (["الساحل الأفريقي", "دول الساحل"], ["sahel"]),
    "southern-africa": (["الجنوب الأفريقي", "جنوب القارة"], ["southern africa", "sadc"]),
    "central-africa": (["وسط أفريقيا"], ["central africa"]),
    "mena": (["الشرق الأوسط وشمال أفريقيا", "الشرق الأوسط"], ["middle east and north africa", "mena", "middle east"]),
    "africa": (["أفريقيا", "القارة الأفريقية"], ["africa", "african"]),
}

MAX_AGE_DAYS = 120
AR_RE = re.compile(r"[\u0600-\u06FF]")
TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")
TRACK_KEYS = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
              "fbclid", "gclid", "mc_cid", "mc_eid", "ref", "source", "cmpid", "at_medium"}


def clean(text, limit=None):
    if not text:
        return ""
    t = TAG_RE.sub(" ", text)
    t = (t.replace("&nbsp;", " ").replace("&amp;", "&").replace("&quot;", '"')
          .replace("&#39;", "'").replace("&lt;", "<").replace("&gt;", ">"))
    t = WS_RE.sub(" ", t).strip()
    if limit and len(t) > limit:
        t = t[:limit].rsplit(" ", 1)[0] + "…"
    return t


def norm_link(url):
    """Drop tracking parameters and the fragment so the same article seen through
    two feeds (or two Google News queries) has one identity."""
    if not url:
        return ""
    parts = urllib.parse.urlsplit(url.strip())
    keep = []
    for k, v in urllib.parse.parse_qsl(parts.query, keep_blank_values=False):
        if k.lower() in TRACK_KEYS:
            continue
        keep.append((k, v))
    query = urllib.parse.urlencode(keep)
    path = parts.path or "/"
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, path, query, ""))


def detect_lang(*texts):
    joined = " ".join(t for t in texts if t)
    ar = len(AR_RE.findall(joined))
    return "ar" if ar > max(10, len(joined) * 0.15) else "en"


def classify(text, topics_out):
    low = " " + text.lower() + " "
    found = []
    for tid, spec in TOPICS.items():
        hit = False
        for kw in spec["kw"]:
            k = kw.lower()
            if AR_RE.match(k):
                if k in low:
                    hit = True
                    break
            elif " " in k or k.endswith(" "):
                if k in low:
                    hit = True
                    break
            elif re.search(r"(?<![a-z])" + re.escape(k), low):
                hit = True
                break
        if hit:
            found.append(tid)
    return found


def has_strong_signal(text):
    low = " " + text.lower() + " "
    for kw in STRONG:
        k = kw.lower()
        if AR_RE.match(k):
            if k in low:
                return True
        elif re.search(r"(?<![a-z])" + re.escape(k), low):
            return True
    return False


def find_countries(text):
    low = " " + text.lower() + " "
    out = []
    for code, (ar_names, en_names) in COUNTRIES.items():
        for n in ar_names:
            if n in text:
                out.append(code)
                break
        else:
            for n in en_names:
                if re.search(r"(?<![a-z])" + re.escape(n.lower()) + r"(?![a-z])", low):
                    out.append(code)
                    break
    regions = []
    for rid, (ar_names, en_names) in REGIONS.items():
        for n in ar_names:
            if n in text:
                regions.append(rid)
                break
        else:
            for n in en_names:
                if re.search(r"(?<![a-z])" + re.escape(n.lower()) + r"(?![a-z])", low):
                    regions.append(rid)
                    break
    return out, regions


# --------------------------------------------------------------------------
# Dates
# --------------------------------------------------------------------------

AR_MONTHS = {
    "يناير": 1, "فبراير": 2, "مارس": 3, "أبريل": 4, "ابريل": 4, "مايو": 5, "يونيو": 6,
    "يونيه": 6, "يوليو": 7, "يوليه": 7, "أغسطس": 8, "اغسطس": 8, "سبتمبر": 9,
    "أكتوبر": 10, "اكتوبر": 10, "نوفمبر": 11, "ديسمبر": 12,
}
AR_TIME_RE = re.compile(
    r"(\d{1,2})\s+(يناير|فبراير|مارس|أبريل|ابريل|مايو|يونيو|يونيه|يوليو|يوليه|أغسطس|اغسطس|سبتمبر|أكتوبر|اكتوبر|نوفمبر|ديسمبر)\s+(\d{4})"
    r"(?:\s+(\d{1,2}):(\d{2})\s*(ص|م)?)?")


def parse_date(raw):
    if not raw:
        return None
    raw = raw.strip()
    for fn in (_parse_rfc, _parse_iso, _parse_ar):
        d = fn(raw)
        if d:
            return d
    return None


def _parse_rfc(raw):
    try:
        d = parsedate_to_datetime(raw)
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return d.astimezone(timezone.utc)
    except Exception:
        return None


def _parse_iso(raw):
    try:
        s = raw.replace("Z", "+00:00")
        d = datetime.fromisoformat(s)
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return d.astimezone(timezone.utc)
    except Exception:
        return None


def _parse_ar(raw):
    m = AR_TIME_RE.search(raw)
    if not m:
        return None
    day, month, year, hh, mm, mer = m.groups()
    try:
        d = datetime(int(year), AR_MONTHS[month], int(day), tzinfo=timezone.utc)
    except Exception:
        return None
    if hh:
        hour = int(hh) % 12
        if mer == "م":
            hour += 12
        d = d.replace(hour=hour, minute=int(mm))
    return d


# --------------------------------------------------------------------------
# Fetch + parse
# --------------------------------------------------------------------------

def fetch(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "application/rss+xml, application/atom+xml, application/xml;q=0.9, text/xml;q=0.8, */*;q=0.5",
        "Accept-Language": "ar,en;q=0.8",
        "Accept-Encoding": "gzip",
    })
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        raw = r.read()
        if r.headers.get("Content-Encoding") == "gzip":
            raw = gzip.GzipFile(fileobj=io.BytesIO(raw)).read()
        return raw


def strip_ns(root):
    for el in root.iter():
        if "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]
    return root


def child_text(el, *names):
    for name in names:
        for c in el:
            if c.tag == name and (c.text or "").strip():
                return c.text.strip()
    return ""


def strip_title_from_summary(title, summary):
    """Most feeds repeat the headline at the start of the description. Left in,
    every item shows its own title twice."""
    if not summary:
        return ""
    t = title.strip()
    head = summary.strip()
    for sep in (" - ", " – ", " — ", ": ", ". ", " | "):
        if head.lower().startswith(t.lower() + sep):
            return head[len(t) + len(sep):].strip()
    if head.lower().startswith(t.lower()):
        return head[len(t):].lstrip(" .:-–—|").strip()
    return head


def parse_feed(raw):
    root = strip_ns(ET.fromstring(raw))
    items = root.findall(".//item")
    if not items:
        items = [e for e in root.iter("entry")]
    out = []
    for it in items:
        title = child_text(it, "title")
        link = child_text(it, "link")
        if not link:
            for c in it:
                if c.tag == "link" and c.attrib.get("href"):
                    rel = c.attrib.get("rel", "alternate")
                    if rel == "alternate":
                        link = c.attrib["href"]
                        break
                    link = link or c.attrib["href"]
        if not link:
            for c in it:
                if c.tag == "guid" and (c.text or "").startswith("http"):
                    link = c.text.strip()
                    break
        published = child_text(it, "pubDate", "published", "updated", "date", "created")
        summary = child_text(it, "description", "summary", "content", "encoded")
        source_el = None
        for c in it:
            if c.tag == "source":
                source_el = c
                break
        out.append({
            "title": clean(title),
            "link": (link or "").strip(),
            "published_raw": published,
            "summary": strip_title_from_summary(clean(title), clean(summary, SUMMARY_CHARS)),
            "gn_source": clean(source_el.text) if source_el is not None and source_el.text else "",
            "gn_source_url": source_el.attrib.get("url", "") if source_el is not None else "",
        })
    return out


# --------------------------------------------------------------------------
# Storage
# --------------------------------------------------------------------------

def load_index():
    if os.path.exists(INDEX_FILE):
        with open(INDEX_FILE, encoding="utf-8") as f:
            return json.load(f)
    return {"generatedAt": None, "months": [], "sources": [], "total": 0}


def load_all_items():
    items = {}
    if not os.path.isdir(ITEMS_DIR):
        return items
    for name in sorted(os.listdir(ITEMS_DIR)):
        if not name.endswith(".json"):
            continue
        with open(os.path.join(ITEMS_DIR, name), encoding="utf-8") as f:
            for it in json.load(f).get("items", []):
                items[it["id"]] = it
    return items


def write_archive(items):
    os.makedirs(ITEMS_DIR, exist_ok=True)
    months = {}
    for it in items.values():
        months.setdefault(it["published"][:7], []).append(it)
    for old in os.listdir(ITEMS_DIR):
        if old.endswith(".json") and old[:-5] not in months:
            os.remove(os.path.join(ITEMS_DIR, old))
    written = []
    for month, rows in sorted(months.items()):
        rows.sort(key=lambda x: x["published"], reverse=True)
        with open(os.path.join(ITEMS_DIR, month + ".json"), "w", encoding="utf-8") as f:
            json.dump({"month": month, "count": len(rows), "items": rows},
                      f, ensure_ascii=False, separators=(",", ":"))
        written.append({"month": month, "count": len(rows)})
    return written


def item_id(link, title):
    basis = norm_link(link) or re.sub(r"\s+", "", title.lower())
    return hashlib.sha1(basis.encode("utf-8")).hexdigest()[:12]


def title_key(title):
    t = title.lower()
    t = re.sub(r"[\u064B-\u0652]", "", t)
    t = re.sub(r"[^\w\u0600-\u06FF]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="collect a single source id")
    ap.add_argument("--limit", type=int, default=MAX_PER_SOURCE)
    ap.add_argument("--dry-run", action="store_true", help="fetch and report, write nothing")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    with open(SOURCES_FILE, encoding="utf-8") as f:
        sources = json.load(f)["sources"]
    if args.only:
        sources = [s for s in sources if s["id"] == args.only]

    known = load_all_items()
    seen_titles = {title_key(it["title"]) for it in known.values()}
    stats = []
    added = 0
    now = datetime.now(timezone.utc)

    for src in sources:
        started = time.time()
        stat = {"id": src["id"], "name": src["name"], "url": src["url"],
                "lang": src["lang"], "country": src.get("country", ""),
                "desk": bool(src.get("desk")), "status": "ok", "seen": 0, "kept": 0,
                "error": "", "ms": 0}
        try:
            entries = parse_feed(fetch(src["url"]))
            stat["seen"] = len(entries)
            for e in entries[:args.limit]:
                title = e["title"]
                if not title or not e["link"]:
                    continue
                published = parse_date(e["published_raw"])
                if not published:
                    continue
                if published < now - timedelta(days=MAX_AGE_DAYS):
                    continue
                text = title + " " + e["summary"]
                topics = classify(text, None)
                countries, regions = find_countries(text)
                if not src.get("desk") and not has_strong_signal(text):
                    continue
                if not topics:
                    # Nothing in the vocabulary matched, so it is not environment
                    # news by this tool's definition. Drop it rather than file it
                    # under a label it does not fit.
                    continue
                if src.get("country") and src["country"] not in countries:
                    countries = [src["country"]] + countries
                gn = e["gn_source"]
                source_name = gn or src["name"]
                source_url = e["gn_source_url"] or src.get("site", "")
                if gn:
                    title = re.sub(r"\s+[-–—]\s+" + re.escape(gn) + r"\s*$", "", title)
                summary = strip_title_from_summary(title, e["summary"])
                if gn:
                    # A Google News description is just the headline plus the outlet
                    # name again. The page already shows both.
                    summary = ""
                lang = detect_lang(title, e["summary"])
                iid = item_id(e["link"], title)
                tkey = title_key(title)
                if iid in known or tkey in seen_titles:
                    continue
                known[iid] = {
                    "id": iid,
                    "title": title,
                    "link": norm_link(e["link"]),
                    "published": published.isoformat().replace("+00:00", "Z"),
                    "source": source_name,
                    "sourceUrl": source_url,
                    "feed": src["id"],
                    "via": "google-news" if gn else "direct",
                    "lang": lang,
                    "topics": topics,
                    "countries": countries,
                    "regions": regions,
                    "summary": summary,
                }
                seen_titles.add(tkey)
                stat["kept"] += 1
                added += 1
        except urllib.error.HTTPError as e:
            stat["status"] = "error"
            stat["error"] = "HTTP %s" % e.code
        except Exception as e:
            stat["status"] = "error"
            stat["error"] = "%s: %s" % (type(e).__name__, str(e)[:120])
        stat["ms"] = int((time.time() - started) * 1000)
        stats.append(stat)
        if args.verbose or stat["status"] != "ok":
            print("%-6s %-28s seen=%-3d kept=%-3d %s %s" % (
                stat["status"], stat["id"], stat["seen"], stat["kept"],
                stat["error"], stat["ms"]))

    topic_counts = {t: 0 for t in TOPICS}
    country_counts = {}
    for it in known.values():
        for t in it["topics"]:
            topic_counts[t] = topic_counts.get(t, 0) + 1
        for c in it["countries"]:
            country_counts[c] = country_counts.get(c, 0) + 1

    if args.dry_run:
        print(json.dumps({"added": added, "total": len(known), "stats": stats},
                         ensure_ascii=False, indent=1)[:4000])
        return

    months = write_archive(known)
    index = {
        "generatedAt": now.isoformat().replace("+00:00", "Z"),
        "total": len(known),
        "months": sorted(months, key=lambda m: m["month"], reverse=True),
        "topics": [{"id": tid, "ar": spec["ar"], "en": spec["en"], "count": topic_counts.get(tid, 0)}
                   for tid, spec in TOPICS.items()],
        "countries": [{"code": code, "ar": COUNTRIES[code][0][0] if COUNTRIES[code][0] else code,
                       "en": COUNTRIES[code][1][0].title() if COUNTRIES[code][1] else code,
                       "count": country_counts.get(code, 0)}
                      for code in sorted(country_counts, key=lambda c: -country_counts[c])],
        "regions": [{"id": rid, "ar": spec[0][0] if spec[0] else rid, "en": spec[1][0].title() if spec[1] else rid}
                    for rid, spec in REGIONS.items()],
        "sources": stats,
        "collector": {"sources": len(sources), "newItems": added},
    }
    with open(INDEX_FILE, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=1)
    print("added=%d total=%d sources_ok=%d sources_failed=%d" % (
        added, len(known), sum(1 for s in stats if s["status"] == "ok"),
        sum(1 for s in stats if s["status"] != "ok")))


if __name__ == "__main__":
    main()
