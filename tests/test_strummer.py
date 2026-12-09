import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import strummer


CHART = """--START MUSIC--
{time: 3/4}
[F:1]My [Dm:1]coun[Gm:1]try [C:1.5]'tis [Dm:0.5]of [C/E:1]thee, [F/C:1]Sweet [Dm:1]land [Gm:1]of
[F/C:1.5]li[C#dim:0.5]ber[Dm:1]ty, [Gm:1]Of [F/C:1]thee [C7:1]I [F:3]sing.
--END MUSIC--
"""


class StrummerTests(unittest.TestCase):
    def test_chords_are_simplified_for_strumming(self):
        self.assertEqual(strummer.simplify_chord("F/C", True)[0], "F")
        self.assertEqual(strummer.simplify_chord("Gm7", True)[0], "Gm")
        self.assertEqual(strummer.simplify_chord("C9", True)[0], "C7")
        self.assertEqual(strummer.simplify_chord("Cmaj7", True)[0], "C")
        self.assertEqual(strummer.simplify_chord("Em7b5", True)[0], "C7")
        self.assertEqual(strummer.simplify_chord("C#dim", False)[0], "C#dim")

    def test_one_chord_a_bar_and_the_cadence_kept(self):
        _, lines, before, after = strummer.simplify(CHART)
        self.assertEqual(lines, ["[F]My country [C]'tis of thee, [F]Sweet land of",
                                 "[F]liberty, [C7]Of thee I [F]sing."])
        self.assertLess(len(after), len(before))

    def test_a_later_verse_follows_verse_one(self):
        laid, exact = strummer.lay_verse(["[F]My country [C]'tis of thee, [F]Sweet land of",
                                          "[F]liberty, [C7]Of thee I [F]sing."],
                                         "My native country, thee, Land of the noble free, Thy name I love;")
        self.assertTrue(exact)
        self.assertEqual(laid, ["[F]My native [C]country, thee, [F]Land of the",
                                "[F]noble free, [C7]Thy name I [F]love;"])

    def test_words_before_a_lines_first_chord_stay_under_the_last_chord(self):
        chart = """--START MUSIC--
{time: 3/4}
[N.C.:3]Down in the [G:9]valley, valley so
[D7:9]low. Hang your head [D7:9]over,
hear the wind [G:9]blow.
--END MUSIC--
"""
        self.assertEqual(strummer.simplify(chart)[1][2], "hear the wind [Gx3]blow.")

    def test_an_opening_rest_longer_than_a_bar_holds_a_pickup(self):
        chart = """--START MUSIC--
{time: 3/4}
[N.C.:4]On top of old [F:12]Smoky, All covered with
[C:12]snow.
--END MUSIC--
"""
        self.assertEqual(strummer.simplify(chart)[1][0], "[N.C.:4]On top of old {3/4}[Fx4]Smoky, All covered with")

    def test_a_chord_longer_than_a_bar_is_written_as_bars_then_beats(self):
        chart = """--START MUSIC--
{time: 4/4}
[G:12]I was going down the [G:2]heavy [D7:2]load,
[G:16]cracked my whip.
--END MUSIC--
"""
        line = strummer.simplify(chart)[1][0]
        self.assertNotRegex(line, r":1[3-9]\]")
        self.assertTrue(line.startswith("[Gx3][G:2]"), line)

    def test_a_reviewed_draft_is_kept(self):
        with TemporaryDirectory() as temp:
            songs = Path(temp)
            (songs / "america").mkdir()
            (songs / "america" / "chart.txt").write_text(CHART, encoding="utf-8")
            meta = {"title": "America", "by": "Smith", "credit": "UVA", "arrangement": "Converted",
                    "links": [{"label": "UVA", "url": "https://doi.org/10.18130/V3/C4RD06"}],
                    "settings": {"song": {"licence": "public-domain"}}, "arrangementLabel": "UVA Anthology",
                    "conversionNotes": ["No usable opening tempo."]}
            (songs / "america" / "song.json").write_text(json.dumps(meta), encoding="utf-8")
            with patch.object(strummer, "SONGS", songs), patch.object(strummer, "VERSES", songs / "none"):
                row = strummer.draft("america")
                made = json.loads((songs / "america-strummer" / "song.json").read_text(encoding="utf-8"))
                chart = (songs / "america-strummer" / "chart.txt").read_text(encoding="utf-8")
                self.assertEqual((made["songId"], made["arrangementLabel"], made["main"]), ("america", "Strummer", True))
                self.assertNotIn("conversionNotes", made)
                self.assertIn("{tempo: 100}", chart)
                self.assertIn("{D-DUDU}", chart)
                self.assertEqual(row["verses"], 0)
                (songs / "america-strummer" / "chart.txt").write_text("reviewed", encoding="utf-8")
                self.assertIsNone(strummer.draft("america"))
                self.assertEqual((songs / "america-strummer" / "chart.txt").read_text(encoding="utf-8"), "reviewed")
                self.assertEqual(strummer.candidates(), [])
            meta["songId"] = "america-starter"
            (songs / "america" / "song.json").write_text(json.dumps(meta), encoding="utf-8")
            with patch.object(strummer, "SONGS", songs), self.assertRaises(ValueError):
                strummer.draft("america", force=True)


if __name__ == "__main__":
    unittest.main()
