// Shared by kern.html and glyphed.html: find glyphs and kerning pairs the way
// the font does. Kerning lives under a glyph's name or under its kerning group:
// "@MMK_L_A" is everything whose right side kerns like A's, "@MMK_R_A"
// everything whose left side does.
window.KawaraGroups = {
  // text -> glyph name; lowercase is set with the capitals
  charMap(glyphToChar) {
    const map = {};
    for (const [g, c] of Object.entries(glyphToChar)) map[c] = map[c.toLowerCase()] = g;
    return map;
  },
  // the [left, right] keys that can hold a pair, most specific first
  keys(groups, l, r) {
    const lg = (groups[l] || {}).right, rg = (groups[r] || {}).left;
    const ls = lg ? [l, "@MMK_L_" + lg] : [l], rs = rg ? [r, "@MMK_R_" + rg] : [r];
    return ls.flatMap(a => rs.map(b => [a, b]));
  },
  // the key a pair is stored under now, or the one a new value belongs under
  find(kern, groups, l, r) {
    const keys = this.keys(groups, l, r);
    return keys.find(([a, b]) => kern[a] && kern[a][b] !== undefined) || keys[keys.length - 1];
  },
  // the glyph a key stands for
  glyph: key => key.replace(/^@MMK_[LR]_/, ""),
};
