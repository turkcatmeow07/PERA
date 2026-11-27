import unittest

from pera.core import intervals as iv


class IntervalTests(unittest.TestCase):
    def test_normalize_merges_overlap_and_adjacent(self):
        self.assertEqual(iv.normalize([(10, 20), (0, 5), (5, 8), (15, 30)]), [(0, 8), (10, 30)])

    def test_normalize_drops_empty_and_reversed(self):
        self.assertEqual(iv.normalize([(5, 5), (9, 3)]), [])

    def test_touching_intervals_do_not_intersect(self):
        self.assertEqual(iv.intersect([(0, 10)], [(10, 20)]), [])

    def test_intersect(self):
        self.assertEqual(iv.intersect([(0, 10), (20, 30)], [(5, 25)]), [(5, 10), (20, 25)])

    def test_subtract_splits(self):
        self.assertEqual(iv.subtract([(0, 100)], [(10, 20), (50, 60)]), [(0, 10), (20, 50), (60, 100)])

    def test_subtract_cover_larger(self):
        self.assertEqual(iv.subtract([(10, 20)], [(0, 100)]), [])

    def test_total_no_double_count(self):
        self.assertEqual(iv.total([(0, 10), (5, 15)]), 15)

    def test_tagged_subtract_keeps_tag(self):
        rows = [(0, 100, "active", "x.exe")]
        self.assertEqual(iv.subtract_tagged(rows, [(40, 60)]),
                         [(0, 40, "active", "x.exe"), (60, 100, "active", "x.exe")])

    def test_trim_overlaps_keeps_first(self):
        rows = [(0, 10, "a"), (5, 15, "b")]
        self.assertEqual(iv.trim_overlaps(rows), [(0, 10, "a"), (10, 15, "b")])

    def test_clip_tagged(self):
        self.assertEqual(iv.clip_tagged([(0, 100, "a")], 10, 20), [(10, 20, "a")])


if __name__ == "__main__":
    unittest.main()
