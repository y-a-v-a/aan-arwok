#!/usr/bin/env python3
"""Read and write the kerning table inside kawara2.glyphs.

The .glyphs file is a NeXTSTEP-style plist. This module edits only the
top-level `kerning = {...};` block as text, so the rest of the file stays
byte-for-byte identical (nice for git diffs).

Kerning is keyed by glyph name, or by kerning group for glyphs that have
one: `@MMK_L_A` is every glyph whose right side kerns like A's, `@MMK_R_A`
every glyph whose left side does. A capital and its accented forms share
their groups, so they share their kerning.

CLI:
    python3 tools/kawara_kerning.py export [-o www/kerning.js]
    python3 tools/kawara_kerning.py apply kerning.json
    python3 tools/kawara_kerning.py gaps [-o KERNING_CHECK.md]
"""

import argparse
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
GLYPHS_FILE = REPO / "kawara2.glyphs"

UPPER = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ")

# letters with accents: built from components, kerned through their base letter
ACCENTED = {
    "Aacute": "Á", "Adieresis": "Ä", "Eacute": "É",
    "Ucircumflex": "Û", "Ubreve": "Ŭ",
}

# character shown in the workbench for each glyph name (lowercase text is
# set with the capitals: each one carries both codepoints)
GLYPH_TO_CHAR = {
    **{c: c for c in sorted(UPPER)},
    **ACCENTED,
    "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4",
    "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9",
    "comma": ",", "period": ".", "quotesingle": "'", "hyphen": "-",
    "colon": ":", "semicolon": ";",
    "exclam": "!", "question": "?",
    "figuredash": "‒", "endash": "–", "emdash": "—",
    "horizontalbar": "―",
    "space": " ",
}

# a glyph name as it appears unquoted in the .glyphs plist (a.alt, uni00A0,
# @MMK_L_A group keys, ...)
NAME = r"[A-Za-z0-9._@-]+"

LEFT_GROUP, RIGHT_GROUP = "@MMK_L_", "@MMK_R_"


def find_kerning_block(text):
    """Return (start, end) offsets of the top-level kerning block,
    from 'kerning = {' up to and including its closing '};\n'."""
    m = re.search(r"^kerning = \{$", text, re.M)
    if not m:
        raise ValueError("no `kerning = {` block found")
    depth = 0
    i = m.start()
    while i < len(text):
        c = text[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                # consume the trailing ';' and newline
                j = i + 1
                while j < len(text) and text[j] in ";\n":
                    j += 1
                return m.start(), j
        i += 1
    raise ValueError("unbalanced braces in kerning block")


def read_kerning(path=None):
    """Parse the kerning block. Returns (master_id, {left: {right: int}})."""
    text = Path(path or GLYPHS_FILE).read_text()
    start, end = find_kerning_block(text)
    block = text[start:end]
    master_m = re.search(r'^"([0-9A-F-]+)" = \{$', block, re.M)
    if not master_m:
        raise ValueError("no master id found in kerning block")
    master_id = master_m.group(1)

    kerning = {}
    left = None
    for line in block[master_m.end():].splitlines():
        line = line.strip()
        pair_m = re.match(rf'^"?({NAME})"? = \{{$', line)
        val_m = re.match(rf'^"?({NAME})"? = "?(-?\d+)"?;$', line)
        if pair_m:
            left = pair_m.group(1)
            kerning[left] = {}
        elif val_m and left is not None:
            kerning[left][val_m.group(1)] = int(val_m.group(2))
        elif line == "};":
            left = None
    return master_id, kerning


def _key(name):
    """A kerning key as the plist writes it: group keys are quoted."""
    return f'"{name}"' if name.startswith("@") else name


def serialize_kerning(master_id, kerning):
    """Emit the kerning block in Glyphs' plist conventions (negative numbers
    and group keys quoted, keys sorted for stable diffs)."""
    out = ["kerning = {", f'"{master_id}" = {{']
    for left in sorted(k for k, v in kerning.items() if v):
        out.append(f"{_key(left)} = {{")
        for right in sorted(kerning[left]):
            v = int(kerning[left][right])
            val = f'"{v}"' if v < 0 else str(v)
            out.append(f"{_key(right)} = {val};")
        out.append("};")
    out.append("};")
    out.append("};")
    return "\n".join(out) + "\n"


def write_kerning(kerning, path=None):
    """Replace the kerning block in the .glyphs file, leaving all other
    bytes untouched. Returns the number of pairs written."""
    path = Path(path or GLYPHS_FILE)
    master_id, _ = read_kerning(path)
    text = path.read_text()
    start, end = find_kerning_block(text)
    clean = {l: {r: int(v) for r, v in rs.items()} for l, rs in kerning.items() if rs}
    path.write_text(text[:start] + serialize_kerning(master_id, clean) + text[end:])
    return sum(len(rs) for rs in clean.values())


def glyph_widths(path=None):
    """Glyph advance widths from the source, for the workbench."""
    import glyphsLib
    # GSFont(path) leaves the file open; load() from our own handle doesn't
    with open(path or GLYPHS_FILE, encoding="utf-8") as fp:
        font = glyphsLib.load(fp)
    return {g.name: int(g.layers[0].width) for g in font.glyphs}


def read_groups(path=None):
    """Kerning groups per glyph: {name: {"left": group, "right": group}}.

    As in Glyphs, "left" names the glyph's own left side, which matters when
    it is the right-hand glyph of a pair (and the other way round)."""
    text = Path(path or GLYPHS_FILE).read_text()
    groups, name = {}, None
    for m in re.finditer(rf'^(glyphname|leftKerningGroup|rightKerningGroup) = "?({NAME})"?;$',
                         text, re.M):
        if m.group(1) == "glyphname":
            name = m.group(2)
        else:
            groups.setdefault(name, {})[m.group(1)[:-len("KerningGroup")]] = m.group(2)
    return groups


def pair_keys(left, right, groups):
    """The kerning keys that can hold a glyph pair, most specific first."""
    lg, rg = groups.get(left, {}).get("right"), groups.get(right, {}).get("left")
    lefts = [left] + ([LEFT_GROUP + lg] if lg else [])
    rights = [right] + ([RIGHT_GROUP + rg] if rg else [])
    return [(l, r) for l in lefts for r in rights]


def pair_value(kerning, left, right, groups):
    """The kerning of a glyph pair, or None if the pair was never set."""
    for l, r in pair_keys(left, right, groups):
        if r in kerning.get(l, {}):
            return kerning[l][r]
    return None


def unknown_glyphs(kerning):
    """Names in a {left: {right: value}} table that match no glyph or group."""
    glyphs, groups = set(glyph_widths()), read_groups().values()
    lefts = glyphs | {LEFT_GROUP + g["right"] for g in groups if "right" in g}
    rights = glyphs | {RIGHT_GROUP + g["left"] for g in groups if "left" in g}
    return sorted((set(kerning) - lefts)
                  | ({r for rs in kerning.values() for r in rs} - rights))


def export_js(out_path):
    master_id, kerning = read_kerning()
    data = {
        "familyName": "On Kawara",
        "upm": 1000,
        "masterId": master_id,
        "glyphToChar": GLYPH_TO_CHAR,
        "widths": glyph_widths(),
        "groups": read_groups(),
        "kerning": kerning,
    }
    out_path.write_text(
        "// generated by tools/kawara_kerning.py export — do not edit by hand\n"
        "window.KAWARA = " + json.dumps(data, indent=1, sort_keys=True) + ";\n"
    )
    pairs = sum(len(v) for v in kerning.values())
    print(f"exported {pairs} pairs -> {out_path}")


def apply_json(json_path):
    raw = json.loads(Path(json_path).read_text())
    kerning = raw.get("kerning", raw)  # accept wrapped or flat
    bad = unknown_glyphs(kerning)
    if bad:
        sys.exit(f"unknown glyph names in {json_path}: {bad}")
    _, before = read_kerning()
    n = write_kerning(kerning)
    added = sum(1 for l in kerning for r in kerning[l] if r not in before.get(l, {}))
    removed = sum(1 for l in before for r in before[l] if r not in kerning.get(l, {}))
    changed = sum(1 for l in kerning for r in kerning[l]
                  if r in before.get(l, {}) and before[l][r] != int(kerning[l][r]))
    print(f"wrote {n} pairs to {GLYPHS_FILE.name} "
          f"(+{added} new, ~{changed} changed, -{removed} removed)")
    print("run `make build` to bake them into the OTF")


DIGITS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
# every other glyph the workbench can show, minus the accented letters (same
# kerning groups as their base) and space (reported separately)
PUNCT = [g for g in GLYPH_TO_CHAR
         if g not in UPPER and g not in ACCENTED and g not in DIGITS and g != "space"]
CANON = sorted(UPPER) + DIGITS + PUNCT


def _base(key):
    """The glyph a kerning key stands for: groups are named after theirs."""
    return key[len(LEFT_GROUP):] if key.startswith((LEFT_GROUP, RIGHT_GROUP)) else key


def gaps(out_path):
    """List glyph pairs that carry no kerning, for visual checking.

    Accented letters are left out: they share the kerning of their base letter.
    `space` is reported separately — kerning against it is rarely meaningful.
    """
    _, kerning = read_kerning()
    groups = read_groups()

    missing, explicit_zero, kerned = {}, [], 0
    for left in CANON:
        gaps_for_left = []
        for right in CANON:
            value = pair_value(kerning, left, right, groups)
            if value is None:
                gaps_for_left.append(right)
            elif value == 0:
                explicit_zero.append((left, right))
            else:
                kerned += 1
        if gaps_for_left:
            missing[left] = gaps_for_left

    total = len(CANON) ** 2
    n_missing = sum(len(v) for v in missing.values())
    pairs = {(_base(l), _base(r)) for l, rs in kerning.items() for r in rs}
    space_pairs = sorted(p for p in pairs if "space" in p)
    lefts, rights = set(kerning), {r for rs in kerning.values() for r in rs}
    never_kerned = [g for g in CANON
                    if not any(l in lefts for l, _ in pair_keys(g, g, groups))
                    and not any(r in rights for _, r in pair_keys(g, g, groups))]

    def show(g):
        return GLYPH_TO_CHAR.get(g, g)

    out = [
        "# Kerning check — pairs with no kerning",
        "",
        "Generated by `python3 tools/kawara_kerning.py gaps` — do not edit by hand.",
        "",
        "A pair listed below is spaced by the glyphs' margins alone: often correct, but",
        "worth a look. Paste a row into the kerning workbench (`make kern`) to check it.",
        "",
        f"- universe: {len(CANON)} glyphs squared = **{total}** ordered pairs",
        f"- kerned (non-zero): **{kerned}**",
        f"- explicitly set to 0: **{len(explicit_zero)}**",
        f"- no kerning pair at all: **{n_missing}**",
        "",
        "## Explicitly set to 0",
        "",
        "These were given a value of exactly 0, so they were considered and settled.",
        "",
    ]
    out += ["".join(f"`{show(l)}{show(r)}` " for l, r in explicit_zero).strip(), ""]

    out += [
        "## No kerning pair defined",
        "",
        "Grouped by left-hand glyph.",
        "",
    ]
    for left in CANON:
        if left not in missing:
            continue
        combos = " ".join(f"{show(left)}{show(r)}" for r in missing[left])
        out += [f"### {show(left)}  ({len(missing[left])})", "", "```", combos, "```", ""]

    out += ["## Notes", ""]
    for g in never_kerned:
        out.append(f"- `{g}` appears in no kerning pair at all — it is unkerned against every glyph.")
    out += [
        f"- `space` is excluded from the grid above; it currently has {len(space_pairs)} "
        "kerning pairs (␣ = space): "
        + ", ".join(
            "`" + "".join("␣" if g == "space" else show(g) for g in (l, r)) + "`"
            for l, r in space_pairs
        )
        + ".",
        "",
    ]

    Path(out_path).write_text("\n".join(out))
    print(f"{n_missing} unkerned pairs ({len(explicit_zero)} explicit zeros) -> {out_path}")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_exp = sub.add_parser("export", help="write kerning data to www/kerning.js")
    p_exp.add_argument("-o", "--out", default=str(REPO / "www" / "kerning.js"))
    p_app = sub.add_parser("apply", help="apply a kerning JSON (workbench export) to the .glyphs source")
    p_app.add_argument("json_file")
    p_gap = sub.add_parser("gaps", help="list pairs with no kerning to KERNING_CHECK.md")
    p_gap.add_argument("-o", "--out", default=str(REPO / "KERNING_CHECK.md"))
    args = ap.parse_args()
    if args.cmd == "export":
        export_js(Path(args.out))
    elif args.cmd == "apply":
        apply_json(args.json_file)
    elif args.cmd == "gaps":
        gaps(args.out)


if __name__ == "__main__":
    main()
