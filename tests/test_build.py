"""Unit tests for the version stamping in tools/build.py."""

import unittest

import helpers  # noqa: F401  (puts tools/ on the path)

import build


class ReleaseVersion(unittest.TestCase):
    def test_parses_release_tags(self):
        self.assertEqual(build.parse_version("v0.7.1"), (0, 7, 1))
        self.assertEqual(build.parse_version("v0.7"), (0, 7, 0))
        self.assertEqual(build.parse_version("12.34.5"), (12, 34, 5))

    def test_refuses_versions_the_revision_cannot_hold(self):
        for tag in ("v1", "v0.7.10", "v0.100", "v0.7.1-beta", "latest", ""):
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                build.parse_version(tag)

    def test_the_font_reports_the_version(self):
        import ufo2ft
        font = ufo2ft.compileOTF(build.load_ufos("v0.7.1")[0])
        self.assertEqual(font["name"].getDebugName(5), "Version 0.7.1")
        self.assertTrue(font["name"].getDebugName(3).startswith("0.7.1;"))
        self.assertAlmostEqual(font["head"].fontRevision, 0.071, places=3)

    def test_later_releases_sort_higher(self):
        def revision(tag):
            info = build.load_ufos(tag)[0].info
            return info.versionMajor + info.versionMinor / 1000
        tags = ["v0.7.0", "v0.7.1", "v0.8", "v0.10.0", "v0.99.9", "v1.0.0"]
        self.assertEqual(sorted(tags, key=revision), tags)


if __name__ == "__main__":
    unittest.main()
