#!/usr/bin/env python3
"""Compile kawara2.glyphs to OnKawara-Regular.otf (repo root + www/)
and refresh www/kerning.js for the kerning workbench.

Usage:
    python3 tools/build.py                 # build the OTF (+ www copy, kerning.js)
    python3 tools/build.py --ttf PATH      # also emit a TrueType-outline .ttf
    python3 tools/build.py --version v0.7.1  # stamp a release version into the font
"""

import re
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import kawara_glyphs
import kawara_kerning

GLYPHS_FILE = kawara_kerning.GLYPHS_FILE
OTF_ROOT = REPO / "OnKawara-Regular.otf"
OTF_WWW = REPO / "www" / "OnKawara-Regular.otf"


def parse_version(tag):
    """Split a release tag (v0.7 or v0.7.1) into (major, minor, patch).

    The font's numeric revision has three decimals: two for the minor version
    and one for the patch. Anything larger would sort wrongly, so it is refused."""
    m = re.fullmatch(r"v?(\d+)\.(\d{1,2})(?:\.(\d))?", tag)
    if not m:
        raise ValueError(f"bad version {tag!r}: want v1.2 or v1.2.3, minor <= 99, patch <= 9")
    return int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)


def load_ufos(version=None):
    """Load kawara2.glyphs and return its UFOs, patching the string-typed
    metrics that old Glyphs Mini files sometimes carry. With a version, the
    font reports that instead of the one in the source."""
    import glyphsLib

    with open(GLYPHS_FILE, encoding="utf-8") as fp:
        font = glyphsLib.load(fp)
    master = font.masters[0]
    for attr in ("ascender", "capHeight", "descender", "xHeight"):
        setattr(master, attr, int(getattr(master, attr)))
    # honour `export = 0` (the accent parts, which exist only as components)
    ufos = glyphsLib.to_ufos(font, write_skipexportglyphs=True)
    if version:
        major, minor, patch = parse_version(version)
        for ufo in ufos:
            ufo.info.versionMajor = major
            ufo.info.versionMinor = minor * 10 + patch   # 0.7.1 -> 0.071
            ufo.info.openTypeNameVersion = f"Version {major}.{minor}.{patch}"
    return ufos


def build(ttf_path=None, version=None):
    import ufo2ft

    otf = ufo2ft.compileOTF(load_ufos(version)[0], removeOverlaps=True)
    otf.save(OTF_ROOT)
    shutil.copyfile(OTF_ROOT, OTF_WWW)

    gpos_pairs = 0
    if "GPOS" in otf:
        for lookup in otf["GPOS"].table.LookupList.Lookup:
            for st in lookup.SubTable:
                if hasattr(st, "PairSet") and st.PairSet:
                    gpos_pairs += sum(len(ps.PairValueRecord) for ps in st.PairSet)
                elif hasattr(st, "Class1Record"):
                    gpos_pairs += sum(len(c1.Class2Record) for c1 in st.Class1Record)
    print(f"built {OTF_ROOT.name}: {otf['maxp'].numGlyphs} glyphs, "
          f"{gpos_pairs} GPOS kern records -> ./ and www/")

    if ttf_path:
        # compile from a fresh UFO so OTF overlap removal can't affect it
        ttf = ufo2ft.compileTTF(load_ufos(version)[0], removeOverlaps=True)
        ttf.save(ttf_path)
        print(f"built {Path(ttf_path).name}: {ttf['maxp'].numGlyphs} glyphs (TrueType outlines)")

    kawara_kerning.export_js(REPO / "www" / "kerning.js")
    kawara_glyphs.export_js(REPO / "www" / "glyphdata.js")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Build OnKawara-Regular from kawara2.glyphs")
    parser.add_argument("--ttf", metavar="PATH", help="also write a TrueType-outline .ttf to PATH")
    parser.add_argument("--version", metavar="TAG",
                        help="release version to store in the font, e.g. v0.7.1")
    args = parser.parse_args()
    if args.version:
        try:
            parse_version(args.version)
        except ValueError as e:
            parser.error(str(e))
    build(ttf_path=args.ttf, version=args.version)
