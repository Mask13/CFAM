"""Ingest HumblewoodMaster-V1.04 archive into structured data and UI visual assets."""

import argparse
import glob
import json
import os
import re
import shutil
from pathlib import Path
from typing import Any, Dict, List

import pymupdf


def clean_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # Collapse excessive blank lines while keeping paragraph breaks
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def render_pdf_pages(
    pdf_path: Path,
    out_dir: Path,
    prefix: str,
    dpi: int = 150,
    single_name: str | None = None,
) -> List[str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open(pdf_path)
    rendered: List[str] = []
    zoom = dpi / 72.0
    mat = pymupdf.Matrix(zoom, zoom)

    for idx, page in enumerate(doc, start=1):
        if single_name and len(doc) == 1:
            filename = f"{single_name}.png"
        else:
            filename = f"{prefix}_p{idx:02d}.png"
        out_path = out_dir / filename
        pix = page.get_pixmap(matrix=mat, alpha=False)
        pix.save(str(out_path))
        rendered.append(filename)
    doc.close()
    return rendered


def ingest_visual_assets(src_root: Path, ui_public: Path) -> Dict[str, Any]:
    hw_ui = ui_public / "humblewood"
    maps_out = hw_ui / "maps"
    battlemaps_out = hw_ui / "battlemaps"
    gifs_out = hw_ui / "gifs"
    standees_out = hw_ui / "standees"

    manifest: Dict[str, Any] = {
        "maps": [],
        "battlemaps": [],
        "gifs": [],
        "standees": [],
    }

    # 1. Region / City maps (skip -map-pnp and License)
    for pdf_path in sorted((src_root / "Maps").glob("*.pdf")):
        name = pdf_path.stem
        if name.endswith("-map-pnp") or name == "License":
            continue
        files = render_pdf_pages(pdf_path, maps_out, name, dpi=180, single_name=name)
        for f in files:
            manifest["maps"].append(
                {
                    "id": name.lower().replace("-map", "").replace(" ", "_"),
                    "name": name.replace("-Map", "").replace("-", " "),
                    "file": f"/humblewood/maps/{f}",
                }
            )

    # 2. Digital Battlemaps
    for pdf_path in sorted((src_root / "Maps" / "Battlemaps").glob("*.pdf")):
        name = pdf_path.stem
        files = render_pdf_pages(
            pdf_path, battlemaps_out, name, dpi=180, single_name=name
        )
        for f in files:
            # Split CamelCase for readable display name
            display = re.sub(r"(?<!^)(?=[A-Z])", " ", name)
            manifest["battlemaps"].append(
                {
                    "id": name.lower(),
                    "name": display,
                    "file": f"/humblewood/battlemaps/{f}",
                }
            )

    # 3. Spell / Ability GIFs (note source folder has a leading space: " Gifs")
    gifs_out.mkdir(parents=True, exist_ok=True)
    gif_src_candidates = [
        src_root / "ReferenceCards" / " Gifs",
        src_root / "ReferenceCards" / "Gifs",
    ]
    for gif_dir in gif_src_candidates:
        if gif_dir.exists():
            for gif_path in sorted(gif_dir.glob("*.gif")):
                dest = gifs_out / gif_path.name
                shutil.copy2(gif_path, dest)
                display = re.sub(r"(?<!^)(?=[A-Z])", " ", gif_path.stem)
                manifest["gifs"].append(
                    {
                        "id": gif_path.stem.lower(),
                        "name": display,
                        "file": f"/humblewood/gifs/{gif_path.name}",
                    }
                )

    # 4. Standees
    standee_pdf = src_root / "Standees" / "Standee-PNP.pdf"
    if standee_pdf.exists():
        files = render_pdf_pages(standee_pdf, standees_out, "standee", dpi=150)
        for i, f in enumerate(files, start=1):
            manifest["standees"].append(
                {
                    "page": i,
                    "file": f"/humblewood/standees/{f}",
                }
            )

    with open(hw_ui / "manifest.json", "w", encoding="utf-8") as fp:
        json.dump(manifest, fp, indent=2)

    return manifest


def parse_stat_block(text: str, name: str) -> Dict[str, Any]:
    """Extract key 5e stat block fields when present in monster/NPC text."""
    info: Dict[str, Any] = {"name": name, "raw_text": text}

    ac_match = re.search(r"Armor Class\s+([^\n]+)", text)
    if ac_match:
        info["armor_class"] = ac_match.group(1).strip()

    hp_match = re.search(r"Hit Points\s+([^\n]+)", text)
    if hp_match:
        info["hit_points"] = hp_match.group(1).strip()

    speed_match = re.search(r"Speed\s+([^\n]+)", text)
    if speed_match:
        info["speed"] = speed_match.group(1).strip()

    cr_match = re.search(r"Challenge\s+([^\n]+)", text)
    if cr_match:
        info["challenge"] = cr_match.group(1).strip()

    # Ability scores often appear as: STR DEX CON INT WIS CHA followed by "10 (+0) ..."
    scores_match = re.search(
        r"(\d+)\s*\(([+-]\d+)\)\s+(\d+)\s*\(([+-]\d+)\)\s+(\d+)\s*\(([+-]\d+)\)\s+"
        r"(\d+)\s*\(([+-]\d+)\)\s+(\d+)\s*\(([+-]\d+)\)\s+(\d+)\s*\(([+-]\d+)\)",
        text,
    )
    if scores_match:
        abilities = ["STR", "DEX", "CON", "INT", "WIS", "CHA"]
        info["abilities"] = {
            abilities[i]: {
                "score": int(scores_match.group(2 * i + 1)),
                "mod": scores_match.group(2 * i + 2),
            }
            for i in range(6)
        }

    return info


def ingest_campaign_pdf(src_root: Path, data_out: Path) -> Dict[str, Any]:
    data_out.mkdir(parents=True, exist_ok=True)
    cs_pdf = src_root / "CampaignSetting" / "HumblewoodCampaignSetting-V1.04.pdf"
    doc = pymupdf.open(cs_pdf)
    total_pages = len(doc)

    # Extract all page texts (1-indexed)
    pages_text: Dict[int, str] = {}
    for i in range(total_pages):
        pages_text[i + 1] = clean_text(doc[i].get_text("text"))

    toc = doc.get_toc()
    # Filter to real book entries (skip the root playtest/filename wrappers at level 1)
    entries = []
    for idx, (level, title, page) in enumerate(toc):
        if level == 1:
            continue
        entries.append(
            {
                "index": len(entries),
                "level": level,
                "title": title.strip(),
                "start_page": page,
            }
        )

    # Compute end_page for each entry based on the next entry at same or higher level
    for i, entry in enumerate(entries):
        end_page = total_pages
        for j in range(i + 1, len(entries)):
            if entries[j]["level"] <= entry["level"]:
                end_page = max(entry["start_page"], entries[j]["start_page"] - 1)
                break
        entry["end_page"] = end_page

    # Build sections with text
    sections: List[Dict[str, Any]] = []
    current_chapter = ""
    for entry in entries:
        if entry["level"] == 2:
            current_chapter = entry["title"]
        chunk_pages = [
            pages_text[p]
            for p in range(entry["start_page"], entry["end_page"] + 1)
            if pages_text.get(p)
        ]
        sections.append(
            {
                "id": f"sec_{entry['index']:03d}",
                "chapter": current_chapter,
                "level": entry["level"],
                "title": entry["title"],
                "start_page": entry["start_page"],
                "end_page": entry["end_page"],
                "text": "\n\n".join(chunk_pages),
            }
        )

    with open(data_out / "toc.json", "w", encoding="utf-8") as fp:
        json.dump(entries, fp, indent=2)

    with open(data_out / "sections.json", "w", encoding="utf-8") as fp:
        json.dump(sections, fp, indent=2)

    # Categorize key domain datasets
    race_names = {
        "Corvum", "Gallus", "Luma", "Raptor", "Strig",
        "Cervan", "Hedge", "Jerbeen", "Mapach", "Vulpin",
    }
    races = [
        s for s in sections
        if s["chapter"] == "Welcome to the Wood" and s["title"] in race_names
    ]

    locations = [
        s for s in sections
        if s["chapter"] == "Traversing the Wood" and s["level"] == 3
    ]

    adventure_parts = [
        s for s in sections
        if s["chapter"] == "Adventure in the Wood" and s["level"] == 3
    ]

    bestiary = [
        parse_stat_block(s["text"], s["title"])
        for s in sections
        if s["chapter"] == "Appendix A: Bestiary" and s["level"] == 3
    ]

    npcs = [
        parse_stat_block(s["text"], s["title"])
        for s in sections
        if s["chapter"] == "Appendix B: Nonplayer Characters" and s["level"] == 3
    ]

    spells_section = [
        s for s in sections if s["title"] == "Spell Descriptions"
    ]

    magic_items_section = [
        s for s in sections if s["title"] == "Appendix D: New Magic Items"
    ]

    random_encounters_section = [
        s for s in sections if s["title"] == "Appendix E: Random Encounters"
    ]

    # Also extract Reference Cards PDF
    rc_pdf = src_root / "ReferenceCards" / "tdomHumblewood-ReferenceCardsPNP-V1.02.pdf"
    rc_pages = []
    if rc_pdf.exists():
        rc_doc = pymupdf.open(rc_pdf)
        for i, page in enumerate(rc_doc, start=1):
            txt = clean_text(page.get_text("text"))
            if txt:
                rc_pages.append({"page": i, "text": txt})
        rc_doc.close()

    datasets = {
        "races.json": races,
        "locations.json": locations,
        "adventure_parts.json": adventure_parts,
        "bestiary.json": bestiary,
        "npcs.json": npcs,
        "spells.json": spells_section,
        "magic_items.json": magic_items_section,
        "random_encounters.json": random_encounters_section,
        "reference_cards.json": rc_pages,
    }
    for fname, payload in datasets.items():
        with open(data_out / fname, "w", encoding="utf-8") as fp:
            json.dump(payload, fp, indent=2)

    doc.close()
    return {
        "total_pages": total_pages,
        "sections": len(sections),
        "races": len(races),
        "locations": len(locations),
        "adventure_parts": len(adventure_parts),
        "bestiary": len(bestiary),
        "npcs": len(npcs),
        "reference_card_pages": len(rc_pages),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest Humblewood archive.")
    parser.add_argument(
        "--source",
        default="/tmp/humblewood/extracted/HumblewoodMaster-V1.04",
        help="Path to extracted HumblewoodMaster-V1.04 folder",
    )
    parser.add_argument(
        "--repo",
        default=str(Path(__file__).resolve().parent.parent),
        help="Path to CFAM repo root",
    )
    args = parser.parse_args()

    src_root = Path(args.source)
    repo_root = Path(args.repo)

    visual_manifest = ingest_visual_assets(src_root, repo_root / "ui" / "public")
    pdf_summary = ingest_campaign_pdf(src_root, repo_root / "data" / "humblewood")

    summary = {
        "visuals": {k: len(v) for k, v in visual_manifest.items()},
        "pdf": pdf_summary,
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
