import hashlib
import unittest
from unittest.mock import patch
from nexus import library_media_subtitles as s

SOURCE = (b"\xef\xbb\xbf1\r\n00:00:01,200 --> 00:00:03,000\r\nHello, world!\r\n\r\n"
          b"2\r\n00:00:03,000 --> 00:00:05,750\r\nA new day.\r\n")


class SubtitleTests(unittest.TestCase):
    def test_roundtrip_and_exact_times(self):
        cues = s.parse_srt(SOURCE)
        self.assertEqual([(c.index,c.start_ms,c.end_ms) for c in cues],
                         [(1,1200,3000),(2,3000,5750)])
        self.assertEqual(s.parse_srt(s.render_srt(cues)),cues)
        self.assertEqual(cues[0].text,"Hello, world!")

    def test_derivative_claim_hash_and_timing(self):
        result = s.derive_ptbr(SOURCE, (s.Translation(1,"Olá, mundo!"),
                                       s.Translation(2,"Um novo dia.")),
                               source_language_claim="en")
        self.assertEqual(result.source_sha256,hashlib.sha256(SOURCE).hexdigest())
        self.assertEqual(result.output_sha256,hashlib.sha256(result.output).hexdigest())
        self.assertEqual(result.target_language,"pt-BR")
        self.assertEqual(result.source_language_claim,"en")
        self.assertEqual(result.cue_count,2)
        self.assertTrue(result.review_required)
        translated = s.parse_srt(result.output)
        self.assertEqual([(c.index,c.start_ms,c.end_ms) for c in translated],
                         [(c.index,c.start_ms,c.end_ms) for c in s.parse_srt(SOURCE)])
        self.assertEqual(translated[0].text,"Olá, mundo!")
        self.assertEqual(result.review_flags,())

    def test_coverage_and_identity(self):
        for proposals in ((),(s.Translation(1,"a"),),[s.Translation(1,"a"),s.Translation(2,"b")],
                          (s.Translation(2,"a"),s.Translation(1,"b")),
                          (s.Translation(1,"a"),s.Translation(1,"b")),
                          (s.Translation(1,"a"),"b")):
            with self.subTest(proposals=proposals), self.assertRaises(ValueError):
                s.derive_ptbr(SOURCE,proposals,source_language_claim="en")

    def test_flags_not_approval(self):
        result=s.derive_ptbr(SOURCE,(s.Translation(1,"Hello, world!"),
                                    s.Translation(2,"á"*70)),source_language_claim="en")
        self.assertEqual({(f.index,f.reason) for f in result.review_flags},
                         {(1,"unchanged_text"),(2,"long_line"),(2,"reading_speed")})
        self.assertTrue(result.review_required)

    def test_bad_structure_encoding_and_bounds(self):
        cases=(b"",b"\xff",b"1\n00:00:00,001 --> 00:00:00,000\nx",
               SOURCE.replace(b"00:00:03,000 -->",b"00:00:02,999 -->"),
               SOURCE.replace(b"00:00:05,750",b"00:60:05,750"),
               SOURCE.replace(b"00:00:05,750",b"24:00:00,000"),
               SOURCE.replace(b"00:00:05,750",b"00:03:05,750"),
               SOURCE.replace(b"2\r\n00:",b"3\r\n00:"),
               SOURCE.replace(b" --> ",b" -> "),
               SOURCE.replace(b"Hello, world!",b""),
               SOURCE.replace(b"Hello, world!",b"x"*513),
               SOURCE.replace(b"Hello, world!",b"a\r\nb\r\nc\r\nd\r\ne"),
               SOURCE.replace(b"Hello, world!",b"a\rb"),
               b"x"*(s.MAX_BYTES+1))
        for n,case in enumerate(cases):
            with self.subTest(case=n), self.assertRaises(ValueError):
                s.parse_srt(case)
        self.assertRaises(ValueError,s.parse_srt,bytearray(SOURCE))
        with patch.object(s,"MAX_CUES",1):
            self.assertRaises(ValueError,s.parse_srt,SOURCE)

    def test_plain_text_profile(self):
        for text in ("", " ", "a\n\nb", "<b>a</b>", "{\\pos(10,10)}",
                     "a\x00", "a\u202e", "a\u2028b", "a\ud800"):
            with self.subTest(text=repr(text)), self.assertRaises(ValueError):
                s.Translation(1,text)

    def test_invalid_claim_and_typed_indices(self):
        for lang in ("", "EN", "en\n", "en-US-extra", None, "x"*100):
            with self.subTest(lang=lang), self.assertRaises(ValueError):
                s.derive_ptbr(SOURCE,(s.Translation(1,"a"),s.Translation(2,"b")),
                               source_language_claim=lang)
        with self.assertRaises(ValueError):
            s.Cue(True,0,1000,"x")
        with self.assertRaises(ValueError):
            s.Translation(True,"x")

    def test_output_budget_and_invalid_order(self):
        cues=s.parse_srt(SOURCE)
        with patch.object(s,"MAX_BYTES",20):
            self.assertRaises(ValueError,s.render_srt,cues)
        self.assertRaises(ValueError,s.render_srt,cues[::-1])
        self.assertRaises(ValueError,s.render_srt,list(cues))


if __name__ == "__main__":
    unittest.main()
