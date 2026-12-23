"""Searchable Humblewood campaign knowledge store backed by ingested JSON datasets."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.dm.config import REPO_ROOT

STOPWORDS = {
    "a", "an", "the", "of", "in", "on", "to", "for", "and", "or", "is", "are",
    "was", "were", "with", "at", "by", "from", "about", "what", "who", "where",
    "when", "how", "tell", "me", "i", "we", "you", "my", "our",
}


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _tokenize(text: str) -> List[str]:
    return [t for t in _norm(text).split() if len(t) > 1 and t not in STOPWORDS]


def _score_text(query_norm: str, tokens: List[str], title: str, body: str) -> float:
    title_norm = _norm(title)
    body_norm = _norm(body)
    score = 0.0
    if query_norm and query_norm in title_norm:
        score += 12.0
    if query_norm and query_norm in body_norm:
        score += 5.0
    for tok in tokens:
        if tok in title_norm:
            score += 4.0
        count = body_norm.count(tok)
        if count:
            score += min(count, 5) * 1.0
    return score


def _excerpt(text: str, query_tokens: List[str], max_chars: int = 1200) -> str:
    text = text.strip()
    if len(text) <= max_chars:
        return text
    # Try to center excerpt around the first matching token
    low = text.lower()
    pos = -1
    for tok in query_tokens:
        idx = low.find(tok)
        if idx != -1:
            pos = idx
            break
    if pos == -1:
        return text[:max_chars].rstrip() + "..."
    start = max(0, pos - 220)
    end = min(len(text), start + max_chars)
    prefix = "..." if start > 0 else ""
    suffix = "..." if end < len(text) else ""
    return f"{prefix}{text[start:end].strip()}{suffix}"


class HumblewoodKnowledge:
    """In-memory index over ingested Humblewood JSON datasets and visual manifest."""

    def __init__(
        self,
        data_dir: Optional[Path] = None,
        manifest_path: Optional[Path] = None,
    ) -> None:
        self.data_dir = data_dir or (REPO_ROOT / "data" / "humblewood")
        self.manifest_path = manifest_path or (
            REPO_ROOT / "ui" / "public" / "humblewood" / "manifest.json"
        )

        self.races: List[Dict[str, Any]] = self._load_json("races.json", [])
        self.locations: List[Dict[str, Any]] = self._load_json("locations.json", [])
        self.adventure_parts: List[Dict[str, Any]] = self._load_json("adventure_parts.json", [])
        self.bestiary: List[Dict[str, Any]] = self._load_json("bestiary.json", [])
        self.npcs: List[Dict[str, Any]] = self._load_json("npcs.json", [])
        self.spells: List[Dict[str, Any]] = self._load_json("spells.json", [])
        self.magic_items: List[Dict[str, Any]] = self._load_json("magic_items.json", [])
        self.random_encounters: List[Dict[str, Any]] = self._load_json("random_encounters.json", [])
        self.sections: List[Dict[str, Any]] = self._load_json("sections.json", [])
        self.manifest: Dict[str, Any] = self._load_json_path(
            self.manifest_path,
            {"maps": [], "battlemaps": [], "gifs": [], "standees": []},
        )

    def _load_json(self, filename: str, default: Any) -> Any:
        return self._load_json_path(self.data_dir / filename, default)

    @staticmethod
    def _load_json_path(path: Path, default: Any) -> Any:
        if not path.exists():
            return default
        with open(path, "r", encoding="utf-8") as fp:
            return json.load(fp)

    def get_manifest(self) -> Dict[str, Any]:
        return self.manifest

    def get_creature(self, name: str) -> Optional[Dict[str, Any]]:
        target = _norm(name)
        if not target:
            return None
        pool = [
            (entry, "bestiary") for entry in self.bestiary
        ] + [
            (entry, "npc") for entry in self.npcs
        ]
        # Exact match first
        for entry, kind in pool:
            if _norm(entry["name"]) == target or _norm(entry.get("slug", "")) == target:
                return {**entry, "category": kind}
        # Substring fallback
        best: Optional[Dict[str, Any]] = None
        best_score = 0.0
        tokens = _tokenize(name)
        for entry, kind in pool:
            nm = _norm(entry["name"])
            if target in nm or nm in target:
                score = 10.0 - abs(len(nm) - len(target)) * 0.05
            else:
                score = _score_text(target, tokens, entry["name"], "")
            if score > best_score:
                best_score = score
                best = {**entry, "category": kind}
        return best if best_score >= 4.0 else None

    def get_spell(self, name: str) -> Optional[Dict[str, Any]]:
        target = _norm(name)
        if not target:
            return None
        for spell in self.spells:
            if _norm(spell["name"]) == target or _norm(spell.get("slug", "")) == target:
                return spell
        for spell in self.spells:
            if target in _norm(spell["name"]) or _norm(spell["name"]) in target:
                return spell
        return None

    def get_location(self, name: str) -> Optional[Dict[str, Any]]:
        target = _norm(name)
        if not target:
            return None
        for loc in self.locations:
            if _norm(loc["title"]) == target or _norm(loc.get("id", "")) == target:
                return loc
        for loc in self.locations:
            if target in _norm(loc["title"]) or _norm(loc["title"]) in target:
                return loc
        return None

    def get_race(self, name: str) -> Optional[Dict[str, Any]]:
        target = _norm(name)
        for race in self.races:
            if _norm(race["title"]) == target or target in _norm(race["title"]):
                return race
        return None

    def search_lore(
        self,
        query: str,
        category: Optional[str] = None,
        include_adventure: bool = False,
        limit: int = 5,
    ) -> List[Dict[str, Any]]:
        query_norm = _norm(query)
        tokens = _tokenize(query)
        if not query_norm and not tokens:
            return []

        cat = (category or "").lower().strip()
        candidates: List[Dict[str, Any]] = []

        def add_items(items: List[Dict[str, Any]], item_cat: str, title_fn, body_fn, extra_fn=None) -> None:
            if cat and cat not in (item_cat, "all"):
                return
            for item in items:
                title = title_fn(item)
                body = body_fn(item)
                score = _score_text(query_norm, tokens, title, body)
                if score > 0:
                    hit: Dict[str, Any] = {
                        "category": item_cat,
                        "title": title,
                        "excerpt": _excerpt(body, tokens, max_chars=1200),
                        "score": round(score, 2),
                    }
                    if extra_fn:
                        hit.update(extra_fn(item))
                    candidates.append(hit)

        add_items(self.locations, "locations", lambda x: x["title"], lambda x: x["text"])
        add_items(self.races, "races", lambda x: x["title"], lambda x: x["text"])
        add_items(
            self.spells,
            "spells",
            lambda x: x["name"],
            lambda x: f"{x.get('level_school', '')}\n{x.get('description', '')}",
            lambda x: {"gif": x.get("gif"), "level_school": x.get("level_school")},
        )
        add_items(
            self.magic_items,
            "magic_items",
            lambda x: x["name"],
            lambda x: f"{x.get('type_rarity', '')}\n{x.get('description', '')}",
            lambda x: {"type_rarity": x.get("type_rarity")},
        )
        add_items(
            self.bestiary,
            "bestiary",
            lambda x: x["name"],
            lambda x: x.get("raw_text", ""),
            lambda x: {"cr": x.get("challenge"), "ac": x.get("ac_value"), "hp": x.get("hp_average")},
        )
        add_items(
            self.npcs,
            "npcs",
            lambda x: x["name"],
            lambda x: x.get("raw_text", ""),
            lambda x: {"cr": x.get("challenge"), "ac": x.get("ac_value"), "hp": x.get("hp_average")},
        )
        add_items(
            self.random_encounters,
            "random_encounters",
            lambda x: x["title"],
            lambda x: x.get("text", ""),
        )
        if not cat or cat in ("sections", "lore", "all"):
            skip_chapters = {"Appendix A: Bestiary", "Appendix B: Nonplayer Characters", "Traversing the Wood"}
            if not include_adventure:
                skip_chapters.add("Adventure in the Wood")
            for sec in self.sections:
                if sec.get("chapter") in skip_chapters:
                    continue
                if sec.get("title") in ("Spell Descriptions", "Appendix D: New Magic Items", "Appendix E: Random Encounters"):
                    continue
                score = _score_text(query_norm, tokens, sec.get("title", ""), sec.get("text", ""))
                if score >= 3.0:
                    candidates.append(
                        {
                            "category": sec.get("chapter", "lore"),
                            "title": sec.get("title", ""),
                            "excerpt": _excerpt(sec.get("text", ""), tokens, max_chars=1000),
                            "score": round(score, 2),
                        }
                    )

        candidates.sort(key=lambda x: x["score"], reverse=True)
        return candidates[:limit]

    def lookup_adventure(
        self,
        part_number: Optional[int] = None,
        query: Optional[str] = None,
        limit: int = 4,
    ) -> List[Dict[str, Any]]:
        selected_parts: List[Dict[str, Any]] = []
        for part in self.adventure_parts:
            title = part.get("title", "")
            if part_number is None:
                selected_parts.append(part)
            elif part_number == 0 and "overview" in title.lower():
                selected_parts.append(part)
            elif f"part {part_number}:" in title.lower() or f"part {part_number} " in title.lower():
                selected_parts.append(part)

        if not selected_parts:
            selected_parts = self.adventure_parts

        query_norm = _norm(query or "")
        tokens = _tokenize(query or "")

        chunks: List[Dict[str, Any]] = []
        for part in selected_parts:
            text = part.get("text", "")
            # Chunk into ~1400 char segments at paragraph boundaries
            paragraphs = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
            if not paragraphs:
                continue
            buf: List[str] = []
            buf_len = 0
            seg_idx = 0
            for para in paragraphs:
                if buf and buf_len + len(para) > 1400:
                    seg_text = "\n\n".join(buf)
                    score = _score_text(query_norm, tokens, part.get("title", ""), seg_text) if (query_norm or tokens) else (10.0 - seg_idx * 0.1)
                    if score > 0 or not (query_norm or tokens):
                        chunks.append(
                            {
                                "part": part.get("title", ""),
                                "segment": seg_idx,
                                "excerpt": seg_text[:1500],
                                "score": round(score, 2),
                            }
                        )
                    buf = [para]
                    buf_len = len(para)
                    seg_idx += 1
                else:
                    buf.append(para)
                    buf_len += len(para)
            if buf:
                seg_text = "\n\n".join(buf)
                score = _score_text(query_norm, tokens, part.get("title", ""), seg_text) if (query_norm or tokens) else (10.0 - seg_idx * 0.1)
                if score > 0 or not (query_norm or tokens):
                    chunks.append(
                        {
                            "part": part.get("title", ""),
                            "segment": seg_idx,
                            "excerpt": seg_text[:1500],
                            "score": round(score, 2),
                        }
                    )

        chunks.sort(key=lambda x: x["score"], reverse=True)
        return chunks[:limit]

    def resolve_visual_asset(
        self, asset_type: str, asset_id_or_name: str
    ) -> Optional[Dict[str, Any]]:
        key_map = {
            "map": "maps",
            "maps": "maps",
            "battlemap": "battlemaps",
            "battlemaps": "battlemaps",
            "gif": "gifs",
            "gifs": "gifs",
            "spell": "gifs",
            "standee": "standees",
            "standees": "standees",
        }
        bucket_name = key_map.get(asset_type.lower().strip())
        if not bucket_name:
            return None
        items = self.manifest.get(bucket_name, [])
        target = _norm(asset_id_or_name)
        target_compact = target.replace(" ", "")
        for item in items:
            if bucket_name == "standees":
                if str(item.get("page")) == asset_id_or_name.strip():
                    return {"type": "standee", "id": f"standee_{item['page']}", "name": f"Standees Page {item['page']}", "file": item["file"]}
                continue
            item_id = _norm(str(item.get("id", "")))
            item_name = _norm(str(item.get("name", "")))
            item_id_compact = item_id.replace(" ", "")
            item_name_compact = item_name.replace(" ", "")
            if (
                target == item_id
                or target == item_name
                or target_compact == item_id_compact
                or target_compact == item_name_compact
                or target_compact in item_id_compact
                or target_compact in item_name_compact
            ):
                return {
                    "type": bucket_name.rstrip("s"),
                    "id": item.get("id"),
                    "name": item.get("name"),
                    "file": item.get("file"),
                }
        return None

    def get_compendium_summary(self) -> Dict[str, Any]:
        return {
            "races": [{"id": r["id"], "name": r["title"]} for r in self.races],
            "locations": [{"id": l["id"], "name": l["title"]} for l in self.locations],
            "spells": [
                {
                    "slug": s["slug"],
                    "name": s["name"],
                    "level_school": s.get("level_school"),
                    "gif": s.get("gif"),
                }
                for s in self.spells
            ],
            "magic_items": [
                {
                    "slug": m["slug"],
                    "name": m["name"],
                    "type_rarity": m.get("type_rarity"),
                }
                for m in self.magic_items
            ],
            "bestiary": [
                {
                    "slug": b["slug"],
                    "name": b["name"],
                    "ac": b.get("ac_value"),
                    "hp": b.get("hp_average"),
                    "cr": b.get("challenge"),
                    "size_type": b.get("size_type_alignment"),
                }
                for b in self.bestiary
            ],
            "npcs": [
                {
                    "slug": n["slug"],
                    "name": n["name"],
                    "ac": n.get("ac_value"),
                    "hp": n.get("hp_average"),
                    "cr": n.get("challenge"),
                    "size_type": n.get("size_type_alignment"),
                }
                for n in self.npcs
            ],
            "adventure_parts": [
                {"title": p["title"], "start_page": p["start_page"], "end_page": p["end_page"]}
                for p in self.adventure_parts
            ],
        }
