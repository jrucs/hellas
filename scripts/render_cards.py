#!/usr/bin/env python3
"""
Batch-render Hellas JRUCS Tarot card artworks (2K, 9:16 full-bleed Vase-Wrap)
using the Gemini API CLI (`gemini-api`).

Usage:
  python3 scripts/render_cards.py                     # render all 150 cards (skips existing)
  python3 scripts/render_cards.py --deck logos        # render one deck (logos|thymos|pathos)
  python3 scripts/render_cards.py --limit 5           # render first 5 unrendered cards
  python3 scripts/render_cards.py --workers 4 --force # re-render existing cards
"""

import argparse
import concurrent.futures
import glob
import os
import re
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
GEMINI_BIN = os.environ.get("GEMINI_API_BIN", "/Users/ben/.local/bin/gemini-api")

REFS = {
    "Logos": [
        REPO / "sources/art/10-douris-symposion-kylix-c480bc.jpg",
        REPO / "sources/art/11-douris-athenian-school-kylix-c485bc.jpg",
    ],
    "Thymos": [
        REPO / "sources/art/03-exekias-achilles-ajax-dice-c540bc.jpg",
        REPO / "sources/art/02-chigi-vase-hoplite-phalanx-c650bc.jpg",
    ],
    "Pathos": [
        REPO / "sources/art/10-douris-symposion-kylix-c480bc.jpg",
    ],
}


def parse_card_yaml(path: Path) -> dict:
    text = path.read_text(encoding="utf-8")

    def get_scalar(key: str) -> str:
        m = re.search(rf"^  {key}:\s*(.+)$", text, re.M)
        if not m:
            return ""
        v = m.group(1).strip()
        if v.startswith('"') and v.endswith('"'):
            v = v[1:-1].replace('\\"', '"').replace("\\\\", "\\")
        return v

    def get_list(key: str) -> list[str]:
        m = re.search(rf"^  {key}:\n((?:    - .+\n?)+)", text, re.M)
        if not m:
            return []
        items = []
        for line in m.group(1).splitlines():
            v = line.strip()[2:].strip()
            if v.startswith('"') and v.endswith('"'):
                v = v[1:-1].replace('\\"', '"').replace("\\\\", "\\")
            items.append(v)
        return items

    return {
        "id": get_scalar("id"),
        "name": get_scalar("name"),
        "element": get_scalar("element"),
        "type": get_scalar("type"),
        "cost": get_scalar("cost"),
        "combat": get_scalar("combat"),
        "text": get_list("text"),
        "prompt": get_list("prompt"),
    }


def build_prompt(card: dict) -> str:
    name = card["name"]
    element = card["element"]
    ctype = card["type"]
    cost = card["cost"]
    combat = card["combat"]
    text_lines = card["text"]

    scene = ""
    for p in card["prompt"]:
        if p.startswith("Miniature scene:"):
            scene = p.replace("Miniature scene:", "").strip()
            break

    if len(text_lines) >= 2:
        rules_line, flavor_line = text_lines[0], text_lines[1]
    else:
        rules_line, flavor_line = "", text_lines[0] if text_lines else ""

    type_footer = f"{ctype} — {combat}" if ctype == "Creature" and combat else ctype
    cost_footer = "Bottom left: leave blank (no cost for a Realm)." if not cost else f"Bottom left cost: {cost}."
    text_block = f"Rules text: {rules_line} Italicized quote below: {flavor_line}" if rules_line else f"Italicized quote: {flavor_line}"

    common_edge = (
        "CRITICAL FULL-BLEED VASE-WRAP EDGE: The ceramic surface MUST fill 100% of the 9:16 vertical image "
        "from edge to edge, corner to corner — ZERO studio tabletop background, ZERO drop shadow, ZERO 3D tablet bevel, "
        "ZERO rounded slab edges, and ZERO vertical side borders. Open weathered ceramic runs completely off the left "
        "and right edges. Frame ONLY with three hand-painted horizontal Greek pottery friezes: a horizontal lotus-bud & "
        "palmette band along the very top edge, a horizontal Greek key meander band dividing the central scene from the "
        "lower text zone, and a narrow horizontal ray band along the very bottom edge. "
        "Use the attached museum pottery images ONLY for authentic ceramic texture, glaze brushwork, and archaic Greek "
        "profile proportions — do NOT copy unrelated figures, animals, objects, or floating background Greek letters/dipinti from the references. "
        "Keep the outer perimeter 100% flat full-bleed with NO chipped card edge border or dark vignette. "
        "Use archaic Greek capitals ONLY for the card title at upper left; render the lower rules text and italicized flavor quote in clean, crisp, highly legible mixed-case classical serif lettering. "
        "Spell every word accurately and legibly."
    )

    if element == "Logos":
        return (
            f"Create a vertical 9:16 full-bleed Tarot trading card in authentic c. 480 BC Attic Red-Figure Greek pottery style "
            f"(Douris / Berlin Painter). {common_edge} "
            f"Surface: streaky hand-brushed obsidian-black Attic ceramic glaze with subtle kiln sheen, tiny scuffs, and warm "
            f"reddish-brown misfired edges where glaze thins; horizontal friezes painted in warm terracotta-on-black. "
            f"Figures reserved in warm Attic orange-red terracotta clay with fine black relief-line brushwork and dilute honey-brown "
            f"drapery folds; authentic archaic/early-classical Greek profile anatomy, ZERO modern comic shading. "
            f"Upper left title below the top frieze in bold hand-brushed archaic Greek terracotta-ivory capitals: {name.upper()}. "
            f"Central tall scene: {scene} "
            f"Lower text zone on the open weathered black glaze in crisp weathered terracotta-ivory lettering: {text_block} "
            f"{cost_footer} Bottom right: {type_footer}."
        )
    elif element == "Thymos":
        return (
            f"Create a vertical 9:16 full-bleed Tarot trading card in authentic c. 540–650 BC Archaic Black-Figure Greek pottery style "
            f"(Exekias / Chigi Vase). {common_edge} "
            f"Surface: mottled fired Attic terracotta-ochre clay with kiln-firing variations, tiny mineral specks, and subtle glaze wear; "
            f"horizontal friezes painted in black-on-terracotta. "
            f"Bold jet-black silhouette figures with finely incised clay-colored interior armor and drapery lines plus muted Spartan "
            f"crimson-red (miltos) accents; authentic archaic Greek profile anatomy, ZERO modern comic shading. "
            f"Upper left title below the top frieze in bold hand-brushed archaic Greek dark iron-oxide capitals: {name.upper()}. "
            f"Central tall scene: {scene} "
            f"Lower text zone on the open mottled terracotta clay in crisp dark iron-oxide lettering: {text_block} "
            f"{cost_footer} Bottom right: {type_footer}."
        )
    else:  # Pathos
        return (
            f"Create a vertical 9:16 full-bleed Tarot trading card in authentic c. 450 BC Attic White-Ground Lekythos Greek pottery style "
            f"(Achilles Painter). {common_edge} "
            f"Surface: weathered chalk-white / warm bone-ivory kaolin ceramic slip with hairline pottery craquelure, subtle warm clay "
            f"showing through tiny scuffs, and mottled mineral patina; horizontal friezes painted in charcoal-and-ochre. "
            f"Delicate slightly uneven charcoal-black and golden-ochre contour brushwork with flat matte mineral washes of wine-crimson "
            f"and muted laurel-olive; authentic 5th-century BC Greek profile anatomy, ZERO modern comic shading. "
            f"Upper left title below the top frieze in bold hand-brushed archaic Greek charcoal-and-ochre capitals: {name.upper()}. "
            f"Central tall scene: {scene} "
            f"Lower text zone on the open weathered bone-ivory slip in crisp dark charcoal lettering: {text_block} "
            f"{cost_footer} Bottom right: {type_footer}."
        )


def render_one(yaml_path: Path, model: str, force: bool = False) -> tuple[str, str, str]:
    rel_jpg = str(yaml_path.relative_to(REPO)).replace(".yaml", ".jpg")
    out_jpg = REPO / rel_jpg

    if not force and out_jpg.exists() and out_jpg.stat().st_size > 50_000:
        return ("SKIP", rel_jpg, "already exists")

    card = parse_card_yaml(yaml_path)
    prompt = build_prompt(card)

    cmd = [
        GEMINI_BIN, "image",
        "-m", model,
        "--image-size", "2K",
        "--aspect-ratio", "9:16",
        "--output-mime-type", "image/jpeg",
    ]
    for ref in REFS.get(card["element"], []):
        if ref.exists():
            cmd += ["-i", str(ref)]
    cmd += ["--out", str(out_jpg), prompt]

    last_err = ""
    for attempt in range(1, 4):
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
            if proc.returncode == 0 and out_jpg.exists() and out_jpg.stat().st_size > 50_000:
                return ("OK", rel_jpg, f"{out_jpg.stat().st_size // 1024} KB")
            last_err = (proc.stderr or proc.stdout).strip()[:200]
        except Exception as e:
            last_err = str(e)
        time.sleep(attempt * 3)
    return ("FAIL", rel_jpg, last_err)


def main():
    parser = argparse.ArgumentParser(description="Batch-render Hellas JRUCS cards")
    parser.add_argument("--deck", choices=["logos", "thymos", "pathos", "all"], default="all")
    parser.add_argument("--model", default="gemini-nano-banana-2.1")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--limit", type=int, default=0, help="Max cards to render (0 = all)")
    parser.add_argument("--force", action="store_true", help="Overwrite existing JPGs")
    args = parser.parse_args()

    decks = ["logos", "thymos", "pathos"] if args.deck == "all" else [args.deck]
    yamls = []
    for d in decks:
        yamls.extend(sorted(Path(p) for p in glob.glob(str(REPO / d / "*" / "*.yaml"))))

    if args.limit > 0:
        if not args.force:
            yamls = [y for y in yamls if not Path(str(y).replace(".yaml", ".jpg")).exists()]
        yamls = yamls[:args.limit]

    print(f"Found {len(yamls)} card YAML files. Starting {args.workers}-worker 2K render ({args.model})...", flush=True)
    ok_cnt = skip_cnt = fail_cnt = 0
    failed = []
    t0 = time.time()

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(render_one, y, args.model, args.force): y for y in yamls}
        for i, fut in enumerate(concurrent.futures.as_completed(futs), start=1):
            status, rel, info = fut.result()
            if status == "OK":
                ok_cnt += 1
            elif status == "SKIP":
                skip_cnt += 1
            else:
                fail_cnt += 1
                failed.append((rel, info))
            print(f"[{i:03d}/{len(yamls)}] {status:4s} {rel} ({info})", flush=True)

    elapsed = int(time.time() - t0)
    print(f"\nDONE in {elapsed}s — OK: {ok_cnt}, SKIP: {skip_cnt}, FAIL: {fail_cnt}", flush=True)
    if failed:
        print("Failed cards:", flush=True)
        for rel, err in failed:
            print(f"  - {rel}: {err}", flush=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
