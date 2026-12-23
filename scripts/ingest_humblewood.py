"""Ingest HumblewoodMaster-V1.04 archive into structured data and UI visual assets."""

import argparse
import json
import re
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional

import pymupdf

SMALL_WORDS = {"of", "the", "and", "in", "on", "to", "for", "a", "an", "ex"}

LOCATION_HEADINGS = [
    ("alderheart", "Alderheart", r"^ALDERHEART$"),
    ("ashbarrow", "Ashbarrow", r"^ASHBARROW$"),
    ("the_avium", "The Avium", r"^THE AVIUM$"),
    ("brackenmill", "Brackenmill", r"^BRACKENMILL$"),
    ("the_crest", "The Crest", r"^THE CREST$"),
    ("marshview", "Marshview", r"^MARSHVIEW$"),
    ("meadowfen", "Meadowfen", r"^MEADOWFEN$"),
    ("mokk_fields", "Mokk Fields", r"^MOKK FIELDS$"),
    ("saltars_port", "Saltar's Port", r"^SALTAR[’']S PORT$"),
    ("scorched_grove", "Scorched Grove", r"^SCORCHED GROVE$"),
    ("talongrip_coast", "Talongrip Coast", r"^TALONGRIP COAST$"),
    ("winnowing_reach", "Winnowing Reach", r"^WINNOWING REACH$"),
]

MAGIC_ITEM_HEADINGS = [
    ("blade_of_the_wood", "Blade of the Wood", r"^BLADE OF THE WOOD$"),
    ("the_borealus", "The Borealus", r"^THE BOREALUS$"),
    ("feathered_helm", "Feathered Helm", r"^FEATHERED HELM$"),
    ("necronomicon_ex_corvis", "Necronomicon Ex Corvis", r"^NECRONOMICON EX CORVIS$"),
    ("nest_charm", "Nest Charm", r"^NEST CHARM$"),
    ("red_feather_bow", "Red-Feather Bow", r"^RED-FEATHER BOW$"),
    ("wing_crest_shield", "Wing Crest Shield", r"^WING CREST SHIELD$"),
]


def clean_text(text: str) -> str:
    text = text.replace("\x03", " ").replace("\xad", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # Collapse excessive spaces/tabs within lines while preserving newlines
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    # Collapse excessive blank lines while keeping paragraph breaks
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def slugify(value: str) -> str:
    value = value.lower().replace("’", "").replace("'", "")
    value = re.sub(r"[^a-z0-9]+", "_", value)
    return value.strip("_")


def smart_title(value: str) -> str:
    words = value.strip().split()
    out: List[str] = []
    for i, w in enumerate(words):
        lw = w.lower()
        if i > 0 and lw in SMALL_WORDS:
            out.append(lw)
        elif "-" in w:
            out.append("-".join(p.capitalize() for p in w.split("-")))
        else:
            out.append(w.capitalize())
    return " ".join(out)


def split_camel_case(name: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", " ", name).strip()


DISPLAY_OVERRIDES: Dict[str, str] = {
    "ElizasEmporium": "Eliza's Emporium",
    "SusansHut": "Susan's Hut",
    "GlobeofTwilight": "Globe of Twilight",
    "InvoketheAmaranthine": "Invoke the Amaranthine",
    "VeilofDusk": "Veil of Dusk",
}


def format_display_name(stem: str) -> str:
    if stem in DISPLAY_OVERRIDES:
        return DISPLAY_OVERRIDES[stem]
    return split_camel_case(stem.replace("-Map", "").replace("-", " "))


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


def ingest_visual_assets(
    src_root: Path, ui_public: Path, skip_render: bool = False
) -> Dict[str, Any]:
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
        if skip_render and (maps_out / f"{name}.png").exists():
            files = [f"{name}.png"]
        else:
            files = render_pdf_pages(pdf_path, maps_out, name, dpi=180, single_name=name)
        display = format_display_name(name)
        for f in files:
            manifest["maps"].append(
                {
                    "id": slugify(display),
                    "name": display,
                    "file": f"/humblewood/maps/{f}",
                }
            )

    # 2. Digital Battlemaps
    for pdf_path in sorted((src_root / "Maps" / "Battlemaps").glob("*.pdf")):
        name = pdf_path.stem
        if skip_render and (battlemaps_out / f"{name}.png").exists():
            files = [f"{name}.png"]
        else:
            files = render_pdf_pages(
                pdf_path, battlemaps_out, name, dpi=180, single_name=name
            )
        display = format_display_name(name)
        for f in files:
            manifest["battlemaps"].append(
                {
                    "id": slugify(display),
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
    seen_gifs = set()
    for gif_dir in gif_src_candidates:
        if gif_dir.exists():
            for gif_path in sorted(gif_dir.glob("*.gif")):
                if gif_path.name in seen_gifs:
                    continue
                seen_gifs.add(gif_path.name)
                dest = gifs_out / gif_path.name
                if not (skip_render and dest.exists()):
                    shutil.copy2(gif_path, dest)
                display = format_display_name(gif_path.stem)
                manifest["gifs"].append(
                    {
                        "id": gif_path.stem.lower(),
                        "name": display,
                        "file": f"/humblewood/gifs/{gif_path.name}",
                    }
                )
    if not manifest["gifs"] and gifs_out.exists():
        for gif_path in sorted(gifs_out.glob("*.gif")):
            display = format_display_name(gif_path.stem)
            manifest["gifs"].append(
                {
                    "id": gif_path.stem.lower(),
                    "name": display,
                    "file": f"/humblewood/gifs/{gif_path.name}",
                }
            )

    # 4. Standees
    standee_pdf = src_root / "Standees" / "Standee-PNP.pdf"
    if skip_render and standees_out.exists() and list(standees_out.glob("standee_p*.png")):
        files = sorted(p.name for p in standees_out.glob("standee_p*.png"))
    elif standee_pdf.exists():
        files = render_pdf_pages(standee_pdf, standees_out, "standee", dpi=150)
    else:
        files = []
    for i, f in enumerate(files, start=1):
        manifest["standees"].append(
            {
                "page": i,
                "file": f"/humblewood/standees/{f}",
            }
        )

    hw_ui.mkdir(parents=True, exist_ok=True)
    with open(hw_ui / "manifest.json", "w", encoding="utf-8") as fp:
        json.dump(manifest, fp, indent=2)

    return manifest


def parse_cr_value(cr_str: str) -> Optional[float]:
    token = cr_str.strip().split()[0]
    if "/" in token:
        parts = token.split("/", 1)
        try:
            return float(parts[0]) / float(parts[1])
        except (ValueError, ZeroDivisionError):
            return None
    try:
        return float(token)
    except ValueError:
        return None


def parse_stat_block(text: str, name: str, size_type_alignment: str) -> Dict[str, Any]:
    """Extract structured 5e stat block fields from cleaned monster/NPC text."""
    info: Dict[str, Any] = {
        "name": name,
        "slug": slugify(name),
        "size_type_alignment": size_type_alignment.strip(),
        "raw_text": text.strip(),
    }

    ac_match = re.search(r"Armor Class\s+([^\n]+)", text)
    if ac_match:
        ac_raw = ac_match.group(1).strip()
        info["armor_class"] = ac_raw
        ac_num = re.search(r"(\d+)", ac_raw)
        if ac_num:
            info["ac_value"] = int(ac_num.group(1))

    hp_match = re.search(r"Hit Points\s+([^\n]+)", text)
    if hp_match:
        hp_raw = hp_match.group(1).strip()
        info["hit_points"] = hp_raw
        hp_num = re.search(r"(\d+)", hp_raw)
        if hp_num:
            info["hp_average"] = int(hp_num.group(1))
        hp_dice = re.search(r"\(([^)]+)\)", hp_raw)
        if hp_dice:
            info["hp_dice"] = hp_dice.group(1).strip()

    speed_match = re.search(r"Speed\s+([^\n]+)", text)
    if speed_match:
        info["speed"] = speed_match.group(1).strip()

    cr_match = re.search(r"Challenge\s+([^\n]+)", text)
    if cr_match:
        cr_raw = cr_match.group(1).strip()
        info["challenge"] = cr_raw
        cr_val = parse_cr_value(cr_raw)
        if cr_val is not None:
            info["cr_value"] = cr_val
        xp_match = re.search(r"\(([\d,]+)\s*XP\)", cr_raw, re.I)
        if xp_match:
            info["xp"] = int(xp_match.group(1).replace(",", ""))

    scores_match = re.search(
        r"(\d+)\s*\(([+-]?\d+)\)\s+(\d+)\s*\(([+-]?\d+)\)\s+(\d+)\s*\(([+-]?\d+)\)\s+"
        r"(\d+)\s*\(([+-]?\d+)\)\s+(\d+)\s*\(([+-]?\d+)\)\s+(\d+)\s*\(([+-]?\d+)\)",
        text,
    )
    if scores_match:
        abilities = ["STR", "DEX", "CON", "INT", "WIS", "CHA"]
        info["abilities"] = {
            abilities[i]: {
                "score": int(scores_match.group(2 * i + 1)),
                "mod": (
                    scores_match.group(2 * i + 2)
                    if scores_match.group(2 * i + 2).startswith(("+", "-"))
                    else f"+{scores_match.group(2 * i + 2)}"
                ),
            }
            for i in range(6)
        }

    return info


STAT_BLOCK_PATTERN = re.compile(
    r"([^\n]+)\n((?:Tiny|Small|Medium|Large|Huge|Gargantuan)\s+"
    r"(?:humanoid|beast|monstrosity|elemental|undead|fiend|ooze|plant|fey|construct|swarm)[^\n]*)",
    re.I,
)


def extract_stat_blocks(
    pages_text: Dict[int, str], start_page: int, end_page: int
) -> List[Dict[str, Any]]:
    combined = "\n".join(pages_text.get(p, "") for p in range(start_page, end_page + 1))
    matches = list(STAT_BLOCK_PATTERN.finditer(combined))
    blocks: List[Dict[str, Any]] = []
    for i, m in enumerate(matches):
        raw_name = m.group(1).strip()
        size_type = m.group(2).strip()
        name = smart_title(raw_name)
        chunk_start = m.start()
        chunk_end = matches[i + 1].start() if i + 1 < len(matches) else len(combined)
        chunk = combined[chunk_start:chunk_end].strip()
        blocks.append(parse_stat_block(chunk, name, size_type))
    return blocks


def extract_by_line_headings(
    pages_text: Dict[int, str],
    start_page: int,
    end_page: int,
    headings: List[tuple[str, str, str]],
) -> List[Dict[str, Any]]:
    combined = "\n".join(pages_text.get(p, "") for p in range(start_page, end_page + 1))
    found: List[tuple[int, int, str, str]] = []
    for slug, title, pat in headings:
        m = re.search(pat, combined, re.MULTILINE)
        if m:
            found.append((m.start(), m.end(), slug, title))
    found.sort(key=lambda x: x[0])

    results: List[Dict[str, Any]] = []
    for i, (h_start, h_end, slug, title) in enumerate(found):
        end_pos = found[i + 1][0] if i + 1 < len(found) else len(combined)
        body = combined[h_end:end_pos].strip()
        results.append({"id": slug, "title": title, "text": body})
    return results


def extract_spells(
    pages_text: Dict[int, str],
    start_page: int,
    end_page: int,
    gif_manifest: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    combined = "\n".join(pages_text.get(p, "") for p in range(start_page, end_page + 1))
    pat = re.compile(
        r"^([A-Z][A-Z' \-]+)\n((?:\d+(?:st|nd|rd|th)-level|[A-Za-z]+ cantrip)[^\n]*)",
        re.MULTILINE,
    )
    matches = list(pat.finditer(combined))
    # Map normalized alphanumeric name -> gif path
    gif_by_key = {
        re.sub(r"[^a-z0-9]", "", g["name"].lower()): g["file"] for g in gif_manifest
    }

    spells: List[Dict[str, Any]] = []
    for i, m in enumerate(matches):
        name = smart_title(m.group(1))
        level_school = m.group(2).strip()
        chunk_end = matches[i + 1].start() if i + 1 < len(matches) else len(combined)
        body = combined[m.end() : chunk_end].strip()

        def grab_field(label: str) -> Optional[str]:
            fm = re.search(rf"{label}:\s*([^\n]+)", body, re.I)
            return fm.group(1).strip() if fm else None

        casting_time = grab_field("Casting Time")
        spell_range = grab_field("Range")
        components = grab_field("Components")
        duration = grab_field("Duration")

        # Description starts after Duration line
        dur_match = re.search(r"Duration:\s*[^\n]+\n(.+)", body, re.I | re.S)
        description = dur_match.group(1).strip() if dur_match else body
        # Stop description if Spell Lists / trailing chapter header sneaks into last spell
        description = re.split(r"\n(?:51|52|53|54|55)\s*\n(?:Religion in the Wood|Chapter)", description)[0].strip()

        key = re.sub(r"[^a-z0-9]", "", name.lower())
        spells.append(
            {
                "name": name,
                "slug": slugify(name),
                "level_school": level_school,
                "casting_time": casting_time,
                "range": spell_range,
                "components": components,
                "duration": duration,
                "description": description,
                "gif": gif_by_key.get(key),
            }
        )
    return spells


def extract_magic_items(
    pages_text: Dict[int, str], start_page: int, end_page: int
) -> List[Dict[str, Any]]:
    raw_items = extract_by_line_headings(
        pages_text, start_page, end_page, MAGIC_ITEM_HEADINGS
    )
    items: List[Dict[str, Any]] = []
    for entry in raw_items:
        lines = [l.strip() for l in entry["text"].splitlines() if l.strip()]
        type_rarity = lines[0] if lines else ""
        description = "\n".join(lines[1:]).strip() if len(lines) > 1 else ""
        items.append(
            {
                "name": entry["title"],
                "slug": entry["id"],
                "type_rarity": type_rarity,
                "description": description,
            }
        )
    return items


def ingest_campaign_pdf(
    src_root: Path, data_out: Path, gif_manifest: List[Dict[str, Any]]
) -> Dict[str, Any]:
    data_out.mkdir(parents=True, exist_ok=True)
    cs_pdf = src_root / "CampaignSetting" / "HumblewoodCampaignSetting-V1.04.pdf"
    doc = pymupdf.open(cs_pdf)
    total_pages = len(doc)

    # Extract all page texts (1-indexed), cleaned of PDF control characters
    pages_text: Dict[int, str] = {}
    for i in range(total_pages):
        pages_text[i + 1] = clean_text(doc[i].get_text("text"))

    toc = doc.get_toc()
    entries = []
    for level, title, page in toc:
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

    for i, entry in enumerate(entries):
        end_page = total_pages
        for j in range(i + 1, len(entries)):
            if entries[j]["level"] <= entry["level"]:
                end_page = max(entry["start_page"], entries[j]["start_page"] - 1)
                break
        entry["end_page"] = end_page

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

    race_names = {
        "Corvum", "Gallus", "Luma", "Raptor", "Strig",
        "Cervan", "Hedge", "Jerbeen", "Mapach", "Vulpin",
    }
    races = [
        s for s in sections
        if s["chapter"] == "Welcome to the Wood" and s["title"] in race_names
    ]

    locations = extract_by_line_headings(pages_text, 78, 85, LOCATION_HEADINGS)

    adventure_parts = [
        s for s in sections
        if s["chapter"] == "Adventure in the Wood" and s["level"] == 3
    ]

    bestiary = extract_stat_blocks(pages_text, 179, 191)
    npcs = extract_stat_blocks(pages_text, 192, 211)
    spells = extract_spells(pages_text, 51, 55, gif_manifest)
    magic_items = extract_magic_items(pages_text, 215, 216)

    random_encounters_section = [
        s for s in sections if s["title"] == "Appendix E: Random Encounters"
    ]

    # Reference Cards PDF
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
        "spells.json": spells,
        "magic_items.json": magic_items,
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
        "spells": len(spells),
        "magic_items": len(magic_items),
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
    parser.add_argument(
        "--skip-visuals",
        action="store_true",
        help="Reuse existing rendered images/GIFs and only refresh manifest.json",
    )
    args = parser.parse_args()

    src_root = Path(args.source)
    repo_root = Path(args.repo)

    visual_manifest = ingest_visual_assets(
        src_root, repo_root / "ui" / "public", skip_render=args.skip_visuals
    )
    pdf_summary = ingest_campaign_pdf(
        src_root, repo_root / "data" / "humblewood", visual_manifest["gifs"]
    )

    summary = {
        "visuals": {k: len(v) for k, v in visual_manifest.items()},
        "pdf": pdf_summary,
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
