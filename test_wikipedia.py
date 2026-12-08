import unittest
from wikipedia import judge, norm, url_of, base_songs

class Judge(unittest.TestCase):
    def page(self, title, extract, disambig=False):
        return {'title': title, 'extract': extract, 'disambig': disambig}

    def test_song_matches(self):
        p = self.page('Clementine (song)', '"Oh My Darling, Clementine" is a traditional American western folk ballad.')
        self.assertEqual(judge(['Clementine'], 'Percy Montrose', p)[0], 'matched')

    def test_film_with_same_title_is_not_matched(self):
        p = self.page('Clementine', 'Clementine is a 2019 American drama film directed by Lara Gallagher.')
        self.assertNotEqual(judge(['Clementine'], 'Percy Montrose', p)[0], 'matched')

    def test_disambiguation_refused(self):
        self.assertEqual(judge(['Aura Lee'], '', self.page('Aura Lee', 'Aura Lee may refer to:', True))[0], 'no')

    def test_other_title_refused(self):
        self.assertEqual(judge(['Aura Lee'], '', self.page('Lee', 'Lee is a song.'))[0], 'no')

    def test_writer_missing_goes_to_review(self):
        p = self.page('Moonlight (song)', 'Moonlight is a song recorded by a pop singer.')
        self.assertEqual(judge(['Moonlight'], 'Hoagy Carmichael', p)[0], 'review')

    def test_helpers(self):
        self.assertEqual(norm('The Streets of Laredo (cowboy)'), 'streets of laredo')
        self.assertEqual(url_of("Home on the Range"), 'https://en.wikipedia.org/wiki/Home_on_the_Range')
        self.assertTrue(base_songs())

if __name__ == '__main__':
    unittest.main()

class Batch(unittest.TestCase):
    def test_candidates_and_decide(self):
        import wikipedia as w
        self.assertEqual(w.candidates_for(['A', 'B'])[-2:], ['B (song)', 'B'])
        page = {'title': 'Clementine (song)', 'extract': 'It is a traditional folk ballad.', 'disambig': False}
        self.assertEqual(w.decide(['Clementine'], 'Percy Montrose', [None, page])[0], 'matched')
        self.assertEqual(w.decide(['Clementine'], 'x', [None])[0], 'none')
