import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import import_songs as batch


class BatchTests(unittest.TestCase):
    def test_discovery_resumes_even_if_catalogue_order_changes(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            html = root / "index.html"
            options = SimpleNamespace(output=root / "out", source=["plink"], uva_dir=None,
                                      index_html=html, approved=None, limit=2, timeout=5, retry=False, retry_chords=False)
            first = '<a href="/songs/alpha">Alpha</a><a href="/songs/gamma">Gamma</a>'
            html.write_text(first + '<a href="/songs/beta">Beta</a>', encoding="utf-8")
            with redirect_stdout(io.StringIO()):
                self.assertEqual(batch.run(options), 0)
                html.write_text('<a href="/songs/aardvark">Aardvark</a>' + first
                                + '<a href="/songs/beta/?query=decorative">Beta</a>'
                                + '<a href="https://other.example/songs/invalid">Other</a>', encoding="utf-8")
                self.assertEqual(batch.run(options), 0)
            saved = json.loads((options.output / "progress.json").read_text(encoding="utf-8"))
            self.assertEqual(list(saved["entries"]), ["plink:link:alpha", "plink:link:beta",
                                                       "plink:link:aardvark", "plink:link:gamma"])
            self.assertTrue(all(item["status"] == "reference" for item in saved["entries"].values()))

    def test_chordhop_403_fallback_resumes_and_records_links_only(self):
        with TemporaryDirectory() as temp:
            options = SimpleNamespace(output=Path(temp), source=["chordhop"], uva_dir=None,
                                      index_html=None, approved=None, limit=10, timeout=5, retry=False, retry_chords=False)
            denied = HTTPError(batch.INDEXES["chordhop"], 403, "Forbidden", None, None)
            with patch.object(batch, "fetch", side_effect=denied), redirect_stdout(io.StringIO()) as log:
                self.assertEqual(batch.run(options), 0)
                self.assertEqual(batch.run(options), 0)
            self.assertIn("Using saved public links", log.getvalue())
            saved = json.loads((options.output / "progress.json").read_text(encoding="utf-8"))
            self.assertEqual(len(saved["entries"]), 20)
            self.assertTrue(all(item["status"] == "reference" for item in saved["entries"].values()))
            self.assertFalse((options.output / "candidates").exists())

    def test_default_batch_is_50_then_restart_keeps_prior_report_and_drafts(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            index = root / "index.html"
            output = root / "out"
            index.write_text("".join(f'<a href="/songs/song-{i:02d}">Song</a>' for i in range(60)), encoding="utf-8")
            argv = ["import_songs.py", "--source", "plink", "--index-html", str(index), "--output", str(output)]
            with patch("sys.argv", argv), redirect_stdout(io.StringIO()):
                self.assertEqual(batch.main(), 0)
                progress = output / "progress.json"
                self.assertEqual(len(json.loads(progress.read_text(encoding="utf-8"))["entries"]), 50)
                self.assertEqual(batch.main(), 0)
                self.assertEqual(len(json.loads(progress.read_text(encoding="utf-8"))["entries"]), 60)
            drafts = output / "candidates" / "uva" / "some-song"
            drafts.mkdir(parents=True)
            (drafts / "chart.txt").write_text("Existing draft", encoding="utf-8")
            with patch("sys.argv", ["import_songs.py", "--output", str(output), "--restart"]), redirect_stdout(io.StringIO()):
                self.assertEqual(batch.main(), 0)
            self.assertFalse(progress.exists())
            archived, = (output / "archive").iterdir()
            self.assertTrue((archived / "translation-issues.json").exists())
            self.assertEqual((archived / drafts.relative_to(output) / "chart.txt").read_text(encoding="utf-8"), "Existing draft")
            with patch("sys.argv", argv), redirect_stdout(io.StringIO()):
                self.assertEqual(batch.main(), 0)
            entries = json.loads(progress.read_text(encoding="utf-8"))["entries"]
            self.assertEqual(len(entries), 50)
            self.assertIn("plink:link:song-00", entries)

    def test_report_includes_warnings_and_the_original_issue(self):
        with TemporaryDirectory() as temp:
            output = Path(temp)
            source = {"title": "Example", "source": "uva", "url": batch.DATASET, "file": "score.xml"}
            report = batch.write_issue_report(output, {
                "one": {"candidate": source, "status": "review", "message": "Unsupported MusicXML chord in bar 5."},
                "two": {"candidate": source, "status": "draft", "warnings": ["No usable opening tempo."]},
            }).read_text(encoding="utf-8")
            data = json.loads(report)
            failed, = data["failures"]
            warning, = data["warnings"]
            self.assertEqual(failed["file"], "score.xml")
            self.assertIn("bar 5", failed["message"])
            self.assertEqual(warning["messages"], ["No usable opening tempo."])
            self.assertEqual(warning["url"], batch.DATASET)
            self.assertEqual(data["summary"], {"candidates": 2, "warnings": 1, "failures": 1, "excluded": 0})

    def test_python_reads_minor_major_sevenths_and_reports_score_jumps(self):
        score = '<score-partwise><part><measure number="5">{}</measure></part></score-partwise>'
        lyric = '<note><lyric><text>Ready</text></lyric></note>'
        details = batch.musicxml_details(score.format(lyric))
        self.assertEqual(details["kind_aliases"]["major-minor"], "mmaj7")
        with self.assertRaisesRegex(batch.NoSungWords, "no sung words"):
            batch.musicxml_details(score.format(""))
        with self.assertRaisesRegex(ValueError, "dacapo=yes in bar 5"):
            batch.musicxml_details(score.format(lyric + '<direction><sound dacapo="yes"/></direction>'))

    def test_python_unrolls_shared_endings_and_closes_the_last_bracket(self):
        from xml.etree import ElementTree
        score = """<score-partwise><part>
          <measure number="1"><barline><repeat direction="forward"/></barline><note><lyric><text>Go</text></lyric></note></measure>
          <measure number="2"><barline><ending number="1,2" type="start"/></barline>
             <barline><ending number="1,2" type="stop"/><repeat direction="backward"/></barline></measure>
          <measure number="3"><barline location="left"><ending number="3" type="start"/></barline></measure>
        </part></score-partwise>"""
        details = batch.musicxml_details(score)
        parsed = ElementTree.fromstring(details["text"])
        self.assertEqual([m.get("number") for m in parsed.findall(".//measure")], ["1", "2", "1", "2", "1", "3"])
        self.assertFalse(parsed.findall(".//ending"))
        self.assertFalse(parsed.findall(".//repeat"))
        self.assertTrue(any("pass three" in warning for warning in details["warnings"]))

    def test_python_preserves_suspended_ninth_notes_and_bass(self):
        from xml.etree import ElementTree
        score = """<score-partwise><part><measure number="3"><harmony>
            <root><root-step>C</root-step></root><kind>dominant-ninth</kind>
            <degree><degree-value>4</degree-value><degree-alter>0</degree-alter><degree-type>add</degree-type></degree>
            <degree><degree-value>3</degree-value><degree-alter>0</degree-alter><degree-type>subtract</degree-type></degree>
          </harmony><note><lyric><text>Go</text></lyric></note></measure></part></score-partwise>"""
        details = batch.musicxml_details(score)
        parsed = ElementTree.fromstring(details["text"])
        self.assertEqual(parsed.findtext(".//root-step"), "G")
        self.assertEqual(parsed.findtext(".//kind"), "minor-seventh")
        self.assertEqual(parsed.findtext(".//bass-step"), "C")
        self.assertIn("C9sus4 uses Gm7/C", details["warnings"][0])

    def test_chart_requires_redistribution_basis(self):
        with TemporaryDirectory() as temp:
            manifest = Path(temp) / "approved.json"
            item = {"id": "practice", "source": "chordhop", "title": "Practice",
                    "url": "https://example.org/songs/practice", "licence": "missing",
                    "rights_url": "https://example.org/permission", "credit": "Example author",
                    "file": "practice.cho"}
            manifest.write_text(json.dumps([item]), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "redistribution"):
                batch.approved_inputs("chordhop", manifest)
            item["licence"] = "permission"
            manifest.write_text(json.dumps([item]), encoding="utf-8")
            candidate, = batch.approved_inputs("chordhop", manifest)
            self.assertEqual(candidate.key, "chordhop:file:practice")

    def test_staging_keeps_source_links_and_separate_formats(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            candidate = batch.Candidate("uva", "EXAMPLE", "Example", batch.DATASET,
                                        file=str(root / "example.xml"), licence="cc0",
                                        credit=batch.ANTHOLOGY, rights_url=batch.DATASET)
            chart = "--START MUSIC--\n[C:2]Hello [G:2]friend\n--END MUSIC--\n"
            converted = {"title": "Example", "text": chart, "chordpro": "[C]Hello\n",
                         "beats": 4, "warnings": ["Check the opening tempo."]}
            with patch.object(batch, "convert", return_value=converted):
                result = batch.stage(candidate, root, 10)
            folder = Path(result["folder"])
            portable = (folder / "chart.chordpro").read_text(encoding="utf-8")
            self.assertIn(batch.DATASET, portable)
            self.assertIn("Redistribution basis: cc0", portable)
            self.assertEqual((folder / "chart.txt").read_text(encoding="utf-8"), chart)
            self.assertEqual(result["beats"], 4)

    def test_plain_plink_with_one_chord_per_bar(self):
        song = batch.plink_to_chordpro("| C | G |\n*Hello *friend\n", "Example")
        self.assertIn("[C]Hello [G]friend", song)
        with self.assertRaisesRegex(ValueError, "multiple chords"):
            batch.plink_to_chordpro("| C G | Am |\n*Hello *friend\n", "Example")


if __name__ == "__main__":
    unittest.main()
