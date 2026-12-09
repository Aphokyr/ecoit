#!/usr/bin/env python3
"""Scarica il feed RSS ISPRA e aggiorna news.json per l'app EcoIt.

Usa solo la libreria standard Python: nessuna API key o dipendenza esterna.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
import unicodedata
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "news.json"
FEED_URL = "https://www.isprambiente.gov.it/it/news/notizie/RSS"
MAX_ITEMS = 100

# Le chiavi sono i valori raw usati dall'enum EcoCategory nell'app Swift.
CATEGORY_KEYWORDS = {
    "acqua": ["acqua", "mare", "marino", "marina", "oceano", "costier", "costa", "laguna", "fiume", "idrico", "balneazione", "pesca", "tartaruga", "marine litter"],
    "clima": ["clima", "climatic", "emission", "gas serra", "riscaldamento globale", "siccita", "desertificazione", "ondata di calore", "cambiamento climatico"],
    "energia": ["energia", "energetic", "rinnovabil", "fotovolta", "eolic", "solare", "elettricita", "combustibil"],
    "rifiuti": ["rifiut", "ricicl", "plastic", "microplastic", "economia circolare", "raccolta differenziata", "discarica", "marine litter"],
    "natura": ["biodiversita", "specie", "habitat", "fauna", "flora", "foresta", "bosco", "ecosistema", "parco", "protett", "invasiv", "conservazione", "aquila", "uccell", "sardina"],
    "territorio": ["suolo", "geolog", "frana", "dissesto", "idrogeolog", "incendio", "incendi", "sism", "territorio", "consumo di suolo", "erosione", "alluvion", "radar", "rischio", "desertificazione"],
}


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].split(":")[-1].lower()


def child_text(element: ET.Element, names: set[str]) -> str:
    for child in list(element):
        if local_name(child.tag) in names:
            text = " ".join(part.strip() for part in child.itertext() if part.strip())
            if text:
                return text
    return ""


def article_link(element: ET.Element) -> str:
    """Restituisce il link pubblico dell'articolo, evitando link self del feed Atom."""
    candidates = []
    for child in list(element):
        if local_name(child.tag) != "link":
            continue
        rel = child.attrib.get("rel", "alternate").lower()
        href = child.attrib.get("href")
        value = (href or "".join(child.itertext())).strip()
        if value:
            candidates.append((rel, value))

    for rel, value in candidates:
        parsed = urlparse(value)
        if rel != "self" and parsed.scheme in {"http", "https"} and parsed.netloc:
            return value
    return ""


def parse_date(raw: str) -> datetime | None:
    raw = html.unescape(raw.strip())
    if not raw:
        return None
    try:
        value = parsedate_to_datetime(raw)
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
    except (TypeError, ValueError, OverflowError):
        pass
    try:
        value = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
    except ValueError:
        return None


def clean_text(raw: str, limit: int | None = None) -> str:
    raw = html.unescape(raw or "")
    raw = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", raw)
    raw = re.sub(r"(?s)<[^>]+>", " ", raw)
    raw = re.sub(r"\s+", " ", raw).strip()
    if limit is not None and len(raw) > limit:
        raw = raw[:limit].rsplit(" ", 1)[0].rstrip(" .,;:") + "…"
    return raw


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.lower())
    return "".join(ch for ch in value if not unicodedata.combining(ch))


def classify(title: str, summary: str) -> str | None:
    text = normalize(f"{title} {summary}")
    scores = {}
    for category, keywords in CATEGORY_KEYWORDS.items():
        scores[category] = sum(1 for keyword in keywords if normalize(keyword) in text)
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else None


def parse_feed(xml_data: bytes) -> list[dict]:
    root = ET.fromstring(xml_data)
    entries = [node for node in root.iter() if local_name(node.tag) in {"item", "entry"}]
    results = []
    for entry in entries:
        title = clean_text(child_text(entry, {"title"}), 240)
        link = article_link(entry)
        raw_summary = child_text(entry, {"description", "summary", "encoded", "content"})
        # Mantiene tutta la descrizione effettivamente fornita dal feed RSS: niente taglio artificiale.
        summary = clean_text(raw_summary)
        raw_date = child_text(entry, {"pubdate", "published", "updated", "date"})
        published = parse_date(raw_date)
        if not title or not link or not published:
            continue
        category = classify(title, summary)
        if category is None:
            # Non si assegna una categoria a caso: meglio escludere una notizia
            # che mostrarla in una sezione EcoIt non pertinente.
            continue
        stable = link.strip() or f"{title}|{published.isoformat()}"
        item_id = hashlib.sha256(stable.encode("utf-8")).hexdigest()[:24]
        results.append({
            "id": item_id,
            "category": category,
            "title": title,
            "source": "ISPRA",
            "date": published.replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            "summary": summary,
            "url": link,
        })
    return results


def main() -> int:
    request = urllib.request.Request(
        FEED_URL,
        headers={"User-Agent": "EcoIt-NewsUpdater/1.0 (+https://github.com/Aphokyr/eccoit-news)"},
    )
    with urllib.request.urlopen(request, timeout=35) as response:
        if response.status != 200:
            raise RuntimeError(f"ISPRA ha risposto con HTTP {response.status}")
        xml_data = response.read()

    incoming = parse_feed(xml_data)
    if not incoming:
        raise RuntimeError("Il feed non ha restituito notizie classificabili: news.json non verrà sovrascritto.")

    existing = {}
    if OUTPUT.exists():
        try:
            previous = json.loads(OUTPUT.read_text(encoding="utf-8"))
            existing = {item["id"]: item for item in previous.get("items", []) if item.get("id")}
        except (json.JSONDecodeError, OSError, TypeError):
            existing = {}

    for item in incoming:
        existing[item["id"]] = item

    items = sorted(existing.values(), key=lambda item: item.get("date", ""), reverse=True)[:MAX_ITEMS]
    payload = {
        "updatedAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "source": "ISPRA",
        "attribution": "Contenuti ISPRA – salvo diversa indicazione, licenza CC BY 4.0. Verificare le note della singola pagina.",
        "items": items,
    }
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"news.json aggiornato: {len(incoming)} notizie lette, {len(items)} nell'archivio.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(f"ERRORE aggiornamento notizie: {error}", file=sys.stderr)
        raise SystemExit(1)
