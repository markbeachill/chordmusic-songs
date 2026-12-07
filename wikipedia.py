#!/usr/bin/env python3
"""Find each song's Wikipedia article and record it in wikipedia.json.

  python wikipedia.py find            look up songs not yet recorded (safe to re-run)
  python wikipedia.py find --redo     look everything up again (keeps manual entries)
  python wikipedia.py report          counts, plus the uncertain songs

Only a clear match is written to wikipedia.json ("matched"). Anything doubtful goes to
wikipedia-review.json for a person to settle: put the right URL in wikipedia.json by hand
with "manual": true and the script will never touch it. A song with no article at all is
recorded as "none" so it is not searched again.

The page shows a link only. Wikipedia text is CC BY-SA, so the songbook does not copy it.
"""
import json, re, sys, time, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
API = 'https://en.wikipedia.org/w/api.php'
AGENT = 'ChordMusicSongbook-wikipedia-lookup/1.0 (public-domain songbook script)'
SONG_WORDS = r'(song|hymn|carol|ballad|folk song|march|waltz|spiritual|nursery rhyme|lullaby|anthem|shanty|chanty|tune|melody|ditty|round|air|rag|polka|lyric)'
NOT_SONG = r'^(?:[^.]{0,120}?)\b(film|movie|album|band|novel|television|tv series|opera|play|musical|company|village|town|river|person|footballer|painter|poet|singer)\b'


def norm(text):
    text = re.sub(r'\(.*?\)', ' ', text or '')
    text = text.lower().replace('&', 'and')
    text = re.sub(r"[^a-z0-9 ]", ' ', text.replace("'", ''))
    text = re.sub(r'^(the|a|an) ', '', ' '.join(text.split()))
    return text


def surname(name):
    parts = re.split(r'[,;&]| and ', name or '')
    return [p.split()[-1].lower() for p in parts if p.split()]


def judge(titles, by, page):
    """Return ('matched'|'review'|'no', reason) for one candidate Wikipedia page."""
    if page.get('disambig'):
        return 'no', 'disambiguation page'
    want = {norm(t) for t in titles}
    got = norm(page['title'])
    extract = page.get('extract', '')
    first = re.split(r'(?<=[a-z\)])\.\s', extract, maxsplit=1)[0].lower()
    title_ok = got in want
    song_ok = bool(re.search(r'\b' + SONG_WORDS + r'\b', first))
    other = re.search(NOT_SONG, first) and not re.search(r'\b(song|hymn|carol|ballad)\b', first[:first.find(' is ') + 1 or 0])
    names = [n for n in surname(by) if len(n) > 2 and n not in ('traditional', 'anonymous', 'unknown')]
    by_ok = any(n in extract.lower() for n in names)
    trad = bool(re.search(r'traditional|folk|anonymous|unknown|public domain', (by or '').lower())) or 'traditional' in first or 'folk' in first
    if not title_ok:
        return 'no', 'title differs'
    if song_ok and not other and (by_ok or trad or '(' in page['title']):
        return 'matched', 'title and lead sentence fit'
    if song_ok and not other:
        return 'review', 'title fits but the writer is not named in the lead'
    return 'review', 'title fits but the lead does not read as a song'


def fetch(params):
    url = API + '?' + urllib.parse.urlencode({**params, 'format': 'json', 'formatversion': '2'})
    request = urllib.request.Request(url, headers={'User-Agent': AGENT})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)
        except Exception:
            time.sleep(2 * (attempt + 1))
    raise SystemExit('Wikipedia did not answer: ' + url)


def pages_for(titles):
    data = fetch({'action': 'query', 'titles': '|'.join(titles), 'redirects': 1, 'prop': 'extracts|pageprops',
                  'ppprop': 'disambiguation', 'exintro': 1, 'explaintext': 1, 'exsentences': 3, 'exlimit': 'max'})
    out = []
    for page in data.get('query', {}).get('pages', []):
        if page.get('missing'):
            continue
        out.append({'title': page['title'], 'extract': page.get('extract', ''),
                    'disambig': 'disambiguation' in (page.get('pageprops') or {})})
    return out


def lookup(titles, by):
    seen, best = set(), None
    candidates = []
    for title in titles[:2]:
        for suffix in (' (song)', ' (hymn)', ' (folk song)', ' (nursery rhyme)', ' (carol)', ' (ballad)', ''):
            candidates.append(title + suffix)
    pages = []
    for i in range(0, len(candidates), 10):
        pages += pages_for(candidates[i:i + 10])
    found = fetch({'action': 'query', 'list': 'search', 'srsearch': '"%s" song' % titles[0], 'srlimit': 3})
    names = [hit['title'] for hit in found.get('query', {}).get('search', [])]
    if names:
        pages += pages_for(names)
    for page in pages:
        if page['title'] in seen:
            continue
        seen.add(page['title'])
        verdict, reason = judge(titles, by, page)
        if verdict == 'matched':
            return 'matched', page, reason
        if verdict == 'review' and best is None:
            best = ('review', page, reason)
    return best or ('none', None, 'no article with that title')


def url_of(title):
    return 'https://en.wikipedia.org/wiki/' + urllib.parse.quote(title.replace(' ', '_'), safe="_(),'!")


def base_songs():
    songs = {}
    for folder in sorted((ROOT / 'songs').iterdir()):
        meta_file = folder / 'song.json'
        if not meta_file.exists():
            continue
        meta = json.loads(meta_file.read_text(encoding='utf-8'))
        sid = meta.get('songId') or folder.name
        entry = songs.setdefault(sid, {'titles': [], 'by': meta.get('by', '')})
        for t in [meta.get('title')] + list(meta.get('alternateTitles') or []):
            if t and t not in entry['titles']:
                entry['titles'].append(t)
        if not meta.get('songId'):
            entry['by'] = meta.get('by', entry['by'])
    return songs


def main(argv):
    command = argv[1] if len(argv) > 1 else 'find'
    store_file, review_file = ROOT / 'wikipedia.json', ROOT / 'wikipedia-review.json'
    store = json.loads(store_file.read_text(encoding='utf-8')) if store_file.exists() else {}
    review = json.loads(review_file.read_text(encoding='utf-8')) if review_file.exists() else {}
    if command == 'report':
        kinds = {}
        for v in store.values():
            kinds[v['status']] = kinds.get(v['status'], 0) + 1
        print(len(store), 'songs recorded:', kinds, '| to review:', len(review))
        for sid, v in sorted(review.items()):
            print(' ', sid, '->', v['title'], '(' + v['reason'] + ')')
        return
    redo = '--redo' in argv
    todo = {sid: s for sid, s in base_songs().items()
            if redo or sid not in store} if command == 'find' else {}
    for n, (sid, song) in enumerate(todo.items(), 1):
        if store.get(sid, {}).get('manual'):
            continue
        status, page, reason = lookup(song['titles'], song['by'])
        if status == 'matched':
            store[sid] = {'status': 'matched', 'title': page['title'], 'url': url_of(page['title'])}
            review.pop(sid, None)
        elif status == 'review':
            store[sid] = {'status': 'review'}
            review[sid] = {'title': page['title'], 'url': url_of(page['title']), 'reason': reason, 'song': song['titles'][0]}
        else:
            store[sid] = {'status': 'none'}
        print('%d/%d' % (n, len(todo)), sid, store[sid]['status'], flush=True)
        if n % 10 == 0:
            store_file.write_text(json.dumps(store, indent=2, sort_keys=True) + '\n', encoding='utf-8')
            review_file.write_text(json.dumps(review, indent=2, sort_keys=True) + '\n', encoding='utf-8')
        time.sleep(0.3)
    store_file.write_text(json.dumps(store, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    review_file.write_text(json.dumps(review, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    main(['', 'report'])


if __name__ == '__main__':
    main(sys.argv)
