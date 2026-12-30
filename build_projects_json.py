#!/usr/bin/env python3
"""
Scanne automatiquement tous les fichiers HTML du dépôt (racine et dossier projets/)
et génère projets.json pour la page d'accueil dynamique index.html.
Aucune dépendance externe requise (Python 3 standard library uniquement).
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
IGNORED_FILES = {"index.html", "404.html"}
IGNORED_DIRS = {".git", ".github", "scripts", "templates", "node_modules"}


class ProjectHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.lang: str = ""
        self.meta: Dict[str, str] = {}
        self.title: str = ""
        self._in_title: bool = False
        self._in_p: bool = False
        self._first_p: List[str] = []
        self._got_p: bool = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        attr_map = {k.lower(): (v or "").strip() for k, v in attrs}
        t = tag.lower()
        if t == "html" and not self.lang:
            raw_lang = attr_map.get("lang", "").lower()
            if raw_lang.startswith("en"):
                self.lang = "en"
            elif raw_lang.startswith("fr"):
                self.lang = "fr"
        elif t == "title":
            self._in_title = True
        elif t == "meta":
            name = attr_map.get("name", "").lower()
            content = attr_map.get("content", "")
            if name and content:
                self.meta[name] = content
        elif t == "p" and not self._got_p:
            self._in_p = True

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "title":
            self._in_title = False
        elif t == "p" and self._in_p:
            self._in_p = False
            text = " ".join("".join(self._first_p).split())
            if len(text) >= 40:
                self._got_p = True
            else:
                self._first_p = []

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data
        elif self._in_p:
            self._first_p.append(data)

    @property
    def first_paragraph(self) -> str:
        return " ".join("".join(self._first_p).split())[:260]


def clean_stem(path: Path) -> str:
    stem = path.stem.lower()
    stem = re.sub(r"[-_](fr|en)$", "", stem)
    return stem


def split_csv(val: str) -> List[str]:
    return [x.strip() for x in val.split(",") if x.strip()]


def split_pipes(val: str) -> List[str]:
    return [x.strip() for x in val.split("|") if x.strip()]


def discover_html_files() -> List[Path]:
    found: List[Path] = []
    for path in sorted(ROOT.rglob("*.html")):
        rel = path.relative_to(ROOT)
        if any(part in IGNORED_DIRS for part in rel.parts):
            continue
        if path.name.lower() in IGNORED_FILES and len(rel.parts) == 1:
            continue
        found.append(path)
    return found


def build_projects() -> dict:
    grouped: Dict[str, dict] = {}

    for html_path in discover_html_files():
        rel_url = html_path.relative_to(ROOT).as_posix()
        raw = html_path.read_text(encoding="utf-8", errors="ignore")
        parser = ProjectHTMLParser()
        parser.feed(raw)

        lang = parser.lang
        if not lang:
            lang = "en" if re.search(r"[-_]en\.html$", html_path.name.lower()) else "fr"

        m = parser.meta
        proj_id = m.get("portfolio:id") or clean_stem(html_path)
        title = m.get("portfolio:title") or " ".join(parser.title.split()) or html_path.stem
        discipline = m.get("portfolio:discipline") or ("University Project" if lang == "en" else "Projet universitaire")
        course = m.get("portfolio:course", "")
        date_iso = m.get("portfolio:date") or datetime.fromtimestamp(
            html_path.stat().st_mtime, tz=timezone.utc
        ).strftime("%Y-%m")
        date_label = m.get("portfolio:date_label") or date_iso
        summary = m.get("portfolio:summary") or m.get("description") or parser.first_paragraph
        tags = split_csv(m.get("portfolio:tags", ""))
        metrics = split_pipes(m.get("portfolio:metrics", ""))

        entry = grouped.setdefault(
            proj_id,
            {
                "id": proj_id,
                "date": date_iso,
                "course": course,
                "disciplines": {},
                "fr": None,
                "en": None,
            },
        )

        # Keep latest date & non-empty course
        if date_iso > entry["date"]:
            entry["date"] = date_iso
        if course and not entry["course"]:
            entry["course"] = course

        entry["disciplines"][lang] = discipline
        if lang == "fr" and m.get("portfolio:discipline_en"):
            entry["disciplines"].setdefault("en", m["portfolio:discipline_en"])
        if lang == "en" and m.get("portfolio:discipline_fr"):
            entry["disciplines"].setdefault("fr", m["portfolio:discipline_fr"])

        entry[lang] = {
            "title": title,
            "discipline": discipline,
            "course": course,
            "date_label": date_label,
            "summary": summary,
            "tags": tags,
            "metrics": metrics,
            "url": rel_url,
        }

    projects = sorted(grouped.values(), key=lambda p: (p["date"], p["id"]), reverse=True)
    return {
        "owner": "Armand Fankoua",
        "github": "https://github.com/farmand822-star",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "count": len(projects),
        "projects": projects,
    }


def main() -> None:
    payload = build_projects()
    target = ROOT / "projets.json"
    target.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"projets.json mis à jour : {payload['count']} projet(s) détecté(s).")


if __name__ == "__main__":
    main()
