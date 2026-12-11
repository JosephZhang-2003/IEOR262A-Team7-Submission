"""Check that every saved case survives the readable table split."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import patch

import make_part2_appendix as appendix
import make_report


class ReadableTableTests(TestCase):
    def test_all_saved_rows_appear_in_the_matching_appendix_section(self):
        rows = [make_report.make_row(case, track)
                for case in make_report.load() for track in ("base", "modular")]
        self.assertEqual(len(rows), 36)
        with TemporaryDirectory() as directory:
            temp = Path(directory)
            (temp / "source").mkdir()
            with patch.object(appendix, "ROOT", temp):
                appendix.generate(63)
            text = (temp / "source/Part2_Appendix.tex").read_text()
        sections = text.split(r"\newpage")
        self.assertEqual(len(sections), 4)
        for index, (family, track) in enumerate((("S", "base"), ("S", "modular"),
                                                  ("L", "base"), ("L", "modular"))):
            cases = [r for r in rows if r["family"] == family and r["track"] == track]
            self.assertEqual(len(cases), 9)
            for row in cases:
                self.assertIn(appendix.line(row), sections[index])
                self.assertIn(appendix.line(row, starts=True), sections[index])
        self.assertEqual(text.count(r"$^\dagger$"), 6)  # 2 IP entries + 4 legends

    def test_seed_701_summaries_use_the_saved_values(self):
        rows = [make_report.make_row(case, track)
                for case in make_report.load() for track in ("base", "modular")]
        for family in ("S", "L"):
            selected = [r for r in rows if r["family"] == family and r["seed"] == 701]
            self.assertEqual(len(selected), 6)
            for row in selected:
                label = ("CFL" if row["track"] == "base" else "C") + f'/{row["ratio"]}'
                self.assertTrue(make_report.representative_line(row).startswith(label + " & "))
                self.assertIn(make_report.fmt(row["hull"]), make_report.representative_line(row))
                self.assertIn(make_report.fmt(row["cover"]), make_report.representative_line(row, True))


if __name__ == "__main__":
    main()
