import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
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


class Variants(unittest.TestCase):
    def test_uva_titles(self):
        import wikipedia as w
        self.assertEqual(w.variants('First Noel, The'), ['The First Noel'])
        self.assertIn("Bill Bailey, Won't You Please Come Home", w.variants('Bill Bailey, Won\u2019T You Please Come Home'))
        self.assertIn("My Country, 'Tis of Thee", w.variants('America (My Country, \u2019Tis Of Thee)'))
        self.assertIn('The Band Played On', w.variants('Band Played On'))
        self.assertEqual(w.variants('Balm In Gilead')[0], 'Balm in Gilead')
        self.assertNotIn('4-Part Round', ' '.join(w.variants('Row, Row, Row Your Boat (4-Part Round)')))

    def test_older_unmatched_entries_are_redone(self):
        import wikipedia as w
        self.assertEqual(w.VERSION, 3)


class Leads(unittest.TestCase):
    def page(self, title, extract):
        return {'title': title, 'extract': extract, 'disambig': False}

    def test_title_words_do_not_count_against_a_song(self):
        p = self.page('Deep River (song)', '"Deep River" is an African-American spiritual. It was sung widely.')
        self.assertEqual(judge(['Deep River'], 'Spiritual', p)[0], 'matched')

    def test_same_long_title_matches_without_writer(self):
        p = self.page('Annie Laurie', '"Annie Laurie" is an old Scottish song based on a poem.')
        self.assertEqual(judge(['Annie Laurie'], 'Lady John Scott', p)[0], 'matched')

    def test_one_word_title_without_writer_is_reviewed(self):
        p = self.page('Avalon', '"Avalon" is a popular song.')
        self.assertEqual(judge(['Avalon'], 'Al Jolson', p)[0], 'review')

    def test_person_page_via_redirect_is_not_a_match(self):
        p = dict(self.page('Edmund L. Gruber', 'Edmund Louis Gruber was an American army officer who wrote a song.'), asked='Caissons Go Rolling Along')
        self.assertEqual(judge(['Caissons Go Rolling Along'], 'Edmund L. Gruber', p)[0], 'review')

    def test_list_page_is_not_a_match(self):
        p = dict(self.page('List of school songs', 'This is a list of school songs.'), asked='Alma Mater')
        self.assertNotEqual(judge(['Alma Mater'], 'Thompson', p)[0], 'matched')

    def test_writers_split_on_slash(self):
        p = self.page('The Band Played On', '"The Band Played On" is a song written by John F. Palmer.')
        self.assertEqual(judge(['Band Played On'], 'Ward/Palmer', p)[0], 'matched')

    def test_modern_song_of_same_name_is_reviewed(self):
        p = self.page('Do It Again (The Beach Boys song)', '"Do It Again" is a 1968 song by the Beach Boys.')
        self.assertEqual(judge(['Do It Again'], 'Gershwin/DeSylva', p)[0], 'review')


class Extract(unittest.TestCase):
    def test_short_extract(self):
        import wikipedia as w
        lead = ('"Oh My Darling, Clementine" is a traditional American western folk ballad usually credited to '
                'Percy Montrose (1884). It is sometimes credited to Barker Bradford. The song is believed to be older.')
        self.assertEqual(w.short_extract(lead), lead.rsplit(' The song', 1)[0])
        self.assertEqual(w.short_extract('Meet Me in St. Louis, Louis is a song from 1904. It was written by Kerry Mills.'),
                         'Meet Me in St. Louis, Louis is a song from 1904. It was written by Kerry Mills.')
        long = w.short_extract('word ' * 100)
        self.assertTrue(long.endswith('…') and len(long) <= 301)
        self.assertEqual(w.short_extract(''), '')
