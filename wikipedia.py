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
import json, re, sys, time, urllib.error, urllib.parse, urllib.request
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
    title_ok = got in want or norm(page.get('asked', '')) in want  # a redirect from the song's own title counts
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
    url = API + '?' + urllib.parse.urlencode({**params, 'format': 'json', 'formatversion': '2', 'maxlag': 5})
    request = urllib.request.Request(url, headers={'User-Agent': AGENT, 'Accept-Encoding': 'identity'})
    for attempt in range(8):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                data = json.load(response)
            if 'error' in data and data['error'].get('code') == 'maxlag':
                time.sleep(5)
                continue
            return data
        except urllib.error.HTTPError as err:
            wait = err.headers.get('Retry-After') if err.headers else None
            time.sleep(min(int(wait), 120) if wait and wait.isdigit() else 5 * (attempt + 1))
        except Exception:
            time.sleep(3 * (attempt + 1))
    raise SystemExit('Wikipedia did not answer: ' + url)


def pages_for(titles):
    """Resolve up to 20 titles in one request: {title asked: page or None}."""
    data = fetch({'action': 'query', 'titles': '|'.join(titles), 'redirects': 1, 'prop': 'extracts|pageprops',
                  'ppprop': 'disambiguation', 'exintro': 1, 'explaintext': 1, 'exsentences': 3, 'exlimit': 'max'})
    query = data.get('query', {})
    moved = {x['from']: x['to'] for x in query.get('normalized', [])}
    redirected = {x['from']: x['to'] for x in query.get('redirects', [])}
    found = {}
    for page in query.get('pages', []):
        if not page.get('missing'):
            found[page['title']] = {'title': page['title'], 'extract': page.get('extract', ''),
                                    'disambig': 'disambiguation' in (page.get('pageprops') or {})}
    out = {}
    for title in titles:
        final = moved.get(title, title)
        final = redirected.get(final, final)
        out[title] = dict(found[final], asked=title) if final in found else None
    return out


def candidates_for(titles):
    out = []
    for i, title in enumerate(titles[:2]):
        for suffix in ((' (song)', ' (hymn)', ' (folk song)', ' (nursery rhyme)', ' (carol)', ' (ballad)', '') if i == 0 else (' (song)', '')):
            out.append(title + suffix)
    return out


def decide(titles, by, pages):
    seen, best = set(), None
    for page in pages:
        if not page or page['title'] in seen:
            continue
        seen.add(page['title'])
        verdict, reason = judge(titles, by, page)
        if verdict == 'matched':
            return 'matched', page, reason
        if verdict == 'review' and best is None:
            best = ('review', page, reason)
    return best or ('none', None, 'no article with that title')


def lookup_many(songs):
    """songs: {id: {'titles', 'by'}} -> {id: (status, page, reason)}. About 20 titles a request;
    a search only for songs whose guessed titles found nothing."""
    wanted = sorted({c for song in songs.values() for c in candidates_for(song['titles'])})
    resolved = {}
    for i in range(0, len(wanted), 20):
        resolved.update(pages_for(wanted[i:i + 20]))
        time.sleep(0.5)
    results, retry = {}, {}
    for sid, song in songs.items():
        results[sid] = decide(song['titles'], song['by'], [resolved.get(c) for c in candidates_for(song['titles'])])
        if results[sid][0] != 'matched':
            retry[sid] = song
    for sid, song in retry.items():
        found = fetch({'action': 'query', 'list': 'search', 'srsearch': '"%s" song' % song['titles'][0], 'srlimit': 3})
        names = [hit['title'] for hit in found.get('query', {}).get('search', [])]
        time.sleep(0.5)
        if not names:
            continue
        extra = decide(song['titles'], song['by'], list(pages_for(names).values()))
        if extra[0] == 'matched' or (extra[0] == 'review' and results[sid][0] == 'none'):
            results[sid] = extra
    return results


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
    todo = {sid: song for sid, song in todo.items() if not store.get(sid, {}).get('manual')}
    for sid, (status, page, reason) in lookup_many(todo).items():
        song = todo[sid]
        if status == 'matched':
            store[sid] = {'status': 'matched', 'title': page['title'], 'url': url_of(page['title'])}
            review.pop(sid, None)
        elif status == 'review':
            store[sid] = {'status': 'review'}
            review[sid] = {'title': page['title'], 'url': url_of(page['title']), 'reason': reason, 'song': song['titles'][0]}
        else:
            store[sid] = {'status': 'none'}
            review.pop(sid, None)
        print(sid, store[sid]['status'], flush=True)
    store_file.write_text(json.dumps(store, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    review_file.write_text(json.dumps(review, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    main(['', 'report'])


if __name__ == '__main__':
    main(sys.argv)
