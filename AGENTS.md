# Notes for coding agents

## Releases and version numbers

Releases are made by hand: GitHub → Actions → "Release font" → enter a version.
The workflow runs the tests, builds the OTF, TTF and WOFF2, creates the tag and
publishes the release. Don't create tags or releases another way, and don't start
one unless asked.

- Versions are semver with a `v` prefix: `v0.7.1` (`v0.8` means `v0.8.0`).
- **Patch goes up to 9 and minor up to 99.** After `v0.7.9` comes `v0.8.0`.
  `tools/build.py` refuses anything larger, such as `v0.7.10`, and so stops the
  release before it is tagged.
- Reason: the font's numeric revision (`head.fontRevision`) has three decimals, two
  for minor and one for patch. 0.7.1 is stored as 0.071, 0.10.0 as 0.100, so later
  releases sort higher. The readable name is the full "Version 0.7.1".
- The version comes from the release input (`tools/build.py --version v0.7.1`), not
  from `kawara2.glyphs`. Don't bump `versionMajor`/`versionMinor` there. A plain
  `make build`, and so the OTF in this repo, reports "Version 1.000".
- Fonts released up to and including v0.7.0 also report 1.000, so software that
  compares versions sees them as newer than any later 0.x release.
