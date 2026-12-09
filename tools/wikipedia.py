#!/usr/bin/env python3
"""Find each song's Wikipedia article and record it in data/wikipedia.json.

Run from the songbook folder: python tools/wikipedia.py find

  python tools/wikipedia.py find            look up songs not yet recorded (safe to re-run)
  python tools/wikipedia.py find --redo     look everything up again (keeps manual entries)
  python tools/wikipedia.py find --minutes 10   stop after about 10 minutes (progress is kept)
  python tools/wikipedia.py extracts        fetch the opening lines of each matched article (missing ones;
                                      --redo fetches them all again)
  python tools/wikipedia.py report          counts, plus the uncertain songs

Progress is saved after every 10 songs. Only one run at a time: a second run finds
.wikipedia.lock and stops (a lock older than 3 hours is treated as left over and ignored).

Only a clear match is written to wikipedia.json ("matched"). Anything doubtful goes to
wikipedia-review.json for a person to settle: put the right URL in wikipedia.json by hand
with "manual": true and the script will never touch it. A song with no article at all is
recorded as "none" so it is not searched again.

Each matched song also keeps "extract": the article's first sentence or two (about 300
characters at most), which the song page shows above the link. Wikipedia text is CC BY-SA 4.0:
the page names the article, links to it and to the licence, and says the extract is not part
of the public-domain songbook.
"""
import json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent  # the songbook folder (this script is in tools/)
DATA = ROOT / "data"
API = 'https://en.wikipedia.org/w/api.php'
AGENT = 'ChordMusicSongbook-wikipedia-lookup/1.0 (public-domain songbook script)'
SONG_WORDS = r'(songs?|hymn|carol|ballad|march|waltz|spiritual|nursery rhyme|lullaby|anthem|shanty|chanty|tune|melody|ditty|round|air|rag|polka|lyric|foxtrot|poem|composition|standard|piece)'
NOT_SONG = r'(film|movie|album|band|novel|television|tv series|opera|operetta|play|musical|company|village|town|city|river|person|footballer|painter|poet|singer|dance|hero|officer|disc jockey|producer|list)'


VERSION = 3  # songs recorded by an older version without a match are looked up again
STATS = {'requests': 0, 'waits': 0, 'waited': 0}


class NoAnswer(Exception):
    pass


def norm(text):
    text = re.sub(r'\(.*?\)', ' ', text or '')
    text = text.lower().replace('&', 'and')
    text = re.sub(r"[^a-z0-9 ]", ' ', text.replace("'", ''))
    text = re.sub(r'^(the|a|an) ', '', ' '.join(text.split()))
    return text


def surname(name):
    parts = re.split(r'[,;&/]| and ', name or '')
    return [p.split()[-1].lower() for p in parts if p.split()]


def judge(titles, by, page):
    """Return ('matched'|'review'|'no', reason) for one candidate Wikipedia page."""
    if page.get('disambig'):
        return 'no', 'disambiguation page'
    want = {norm(v) for t in titles for v in [t] + variants(t)}
    got = norm(page['title'])
    extract = page.get('extract', '')
    first = re.split(r'(?<=[a-z\)])\.\s', extract, maxsplit=1)[0].lower()
    said = re.search(r'\b(?:is|was|are|were)\b(.*)', first)
    what = said.group(1) if said else first  # what the lead says the page is about, not its title
    direct = got in want
    title_ok = direct or norm(page.get('asked', '')) in want  # a redirect from the song's own title counts
    song = re.search(r'\b' + SONG_WORDS + r'\b', what)
    other = re.search(r'\b' + NOT_SONG + r'\b', what)
    song_ok = bool(song) and not (other and other.start() < song.start())
    names = [n for n in surname(by) if len(n) > 2 and n not in ('traditional', 'anonymous', 'unknown', 'spiritual')]
    by_ok = any(n in extract.lower() for n in names)
    trad = bool(re.search(r'traditional|folk|anonymous|unknown|public domain|spiritual', (by or '').lower())) or 'traditional' in first or 'folk' in first
    if not title_ok:
        return 'no', 'title differs'
    modern = re.search(r'\b(19[3-9]\d|20\d\d)\b', what[:60])  # "is a 1967 song": another song of that name
    long_title = len(got.split()) >= 2
    if song_ok and (by_ok or trad or ('(' in page['title'] and long_title and not modern)):
        return 'matched', 'title and lead sentence fit'
    if song_ok and direct and long_title and not modern:
        return 'matched', 'same title and the lead reads as a song'
    if song_ok:
        return 'review', 'title fits but the writer is not named in the lead'
    return 'review', 'title fits but the lead does not read as a song'

def fetch(params):
    url = API + '?' + urllib.parse.urlencode({**params, 'format': 'json', 'formatversion': '2', 'maxlag': 5})
    request = urllib.request.Request(url, headers={'User-Agent': AGENT, 'Accept-Encoding': 'identity'})
    for attempt in range(8):
        STATS['requests'] += 1
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                data = json.load(response)
            if 'error' in data and data['error'].get('code') == 'maxlag':
                time.sleep(5)
                continue
            return data
        except urllib.error.HTTPError as err:
            wait = err.headers.get('Retry-After') if err.headers else None
            wait = min(int(wait), 120) if wait and wait.isdigit() else 5 * (attempt + 1)
            STATS['waits'] += 1
            STATS['waited'] += wait
            print('  Wikipedia answered %s, waiting %ss' % (err.code, wait), file=sys.stderr, flush=True)
            time.sleep(wait)
        except Exception:
            time.sleep(3 * (attempt + 1))
    raise NoAnswer(url)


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


SMALL = {'a', 'an', 'the', 'and', 'but', 'or', 'for', 'nor', 'of', 'in', 'on', 'at', 'to', 'by', 'with', 'from', 'as', 'into'}


def variants(title, the=True):
    """Spellings Wikipedia may file a songbook title under. The UVA titles capitalise every word
    (and the letter after an apostrophe), put "The" at the end and add a second name in brackets."""
    t = ' '.join(title.replace('\u2019', "'").replace('\u2018', "'").split())
    t = re.sub(r"(\w)'([A-Z])\b", lambda m: m.group(1) + "'" + m.group(2).lower(), t)  # Won'T -> Won't
    t = re.sub(r"(\w)'(Ll|Ve|Re)\b", lambda m: m.group(1) + "'" + m.group(2).lower(), t)
    moved = re.match(r'^(.*), (The|A|An)$', t)
    if moved:
        t = moved.group(2) + ' ' + moved.group(1)
    inner = re.search(r'\(([^)]*)\)', t)
    main = ' '.join(re.sub(r'\([^)]*\)', ' ', t).split())
    out = [wiki_case(main)]
    if inner and not re.search(r'\d|part|round', inner.group(1), re.I):
        out.append(wiki_case(inner.group(1)))
    out.append(main)
    if the and not re.match(r'(?i)(the|a|an) ', main):
        out.append('The ' + wiki_case(main))
    seen = []
    for x in out:
        if x and x not in seen:
            seen.append(x)
    return seen


def wiki_case(text):
    words = text.split(' ')
    last = len(words) - 1
    return ' '.join(w if i in (0, last) or w.lower() not in SMALL else w.lower() for i, w in enumerate(words))


def candidates_for(titles):
    out = []
    for i, title in enumerate(titles[:2]):
        for j, v in enumerate(variants(title, the=i == 0)):
            first = i == 0 and j == 0
            for suffix in ((' (song)', ' (hymn)', ' (folk song)', ' (nursery rhyme)', ' (carol)', ' (ballad)', '') if first else (' (song)', '')):
                if v + suffix not in out:
                    out.append(v + suffix)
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
        found = fetch({'action': 'query', 'list': 'search', 'srsearch': '"%s" song' % variants(song['titles'][0])[0], 'srlimit': 3})
        names = [hit['title'] for hit in found.get('query', {}).get('search', [])]
        time.sleep(0.5)
        if not names:
            continue
        extra = decide(song['titles'], song['by'], list(pages_for(names).values()))
        if extra[0] == 'matched' or (extra[0] == 'review' and results[sid][0] == 'none'):
            results[sid] = extra
    return results


EXTRACT_LIMIT = 300


def short_extract(text, limit=EXTRACT_LIMIT):
    """The opening sentence or two of an article lead, plain text, at most about `limit` characters.
    Pronunciation and date brackets at the start of the lead are kept as Wikipedia gives them."""
    text = re.sub(r'\s+', ' ', (text or '').replace('\u200b', '')).strip()
    if not text:
        return ''
    # A full stop, ! or ? then a space and a capital or quote; not after an initial or a short
    # abbreviation (St. Louis, c. 1850, Wm. A. Pond, Op. 49, No. 4, iii. 452)
    abbrev = re.compile(r'\b(?:[A-Za-z]|St|Mr|Mrs|Dr|No|Op|Wm|Jr|Sr|vs|iii|ii|iv)\.$')
    ends = [m.end() for m in re.finditer(r'[.!?]["”’)]?(?=\s+["“‘(A-Z]|$)', text)
            if not abbrev.search(text[:m.start() + 1])]
    if not ends:
        ends = [len(text)]
    fit = [end for end in ends[:2] if end <= limit]
    if fit:
        return text[:fit[-1]].strip()
    cut = text[:limit].rsplit(' ', 1)[0].rstrip(',;:—–- ')
    return cut + '…'


def extracts_for(titles):
    """{article title: first lines} for up to 20 article titles in one request."""
    data = fetch({'action': 'query', 'titles': '|'.join(titles), 'prop': 'extracts', 'exintro': 1,
                  'explaintext': 1, 'exsentences': 3, 'exlimit': 'max', 'redirects': 1})
    query = data.get('query', {})
    moved = {x['from']: x['to'] for x in query.get('normalized', []) + query.get('redirects', [])}
    found = {page['title']: page.get('extract', '') for page in query.get('pages', []) if not page.get('missing')}
    out = {}
    for title in titles:
        final = title
        while final in moved:
            final = moved[final]
        out[title] = short_extract(found.get(final, ''))
    return out


def fill_extracts(store, redo=False, minutes=None, save_all=lambda: None):
    """Add an extract to each matched song that has none (all of them with redo). Returns songs left."""
    todo = sorted(sid for sid, v in store.items() if v['status'] == 'matched' and (redo or not v.get('extract')))
    started = time.time()
    for i in range(0, len(todo), 20):
        if minutes is not None and time.time() - started > minutes * 60:
            return len(todo) - i
        chunk = todo[i:i + 20]
        found = extracts_for([store[sid]['title'] for sid in chunk])
        for sid in chunk:
            if found.get(store[sid]['title']):
                store[sid]['extract'] = found[store[sid]['title']]
        save_all()
        time.sleep(0.5)
    return 0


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
    store_file, review_file = DATA / 'wikipedia.json', DATA / 'wikipedia-review.json'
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
    minutes = float(argv[argv.index('--minutes') + 1]) if '--minutes' in argv else None
    if command == 'extracts':
        try:
            left = fill_extracts(store, redo, minutes, lambda: save(store_file, store, review_file, review))
        except NoAnswer:
            print('Wikipedia stopped answering; progress kept, try again later.', file=sys.stderr)
            return 2
        have = sum(1 for v in store.values() if v.get('extract'))
        print('%d matched songs have an extract; %d left.' % (have, left))
        return 1 if left else 0
    stale = lambda sid: store[sid].get('v', 1) < VERSION and store[sid]['status'] != 'matched'
    todo = {sid: s for sid, s in base_songs().items() if redo or sid not in store or stale(sid)}
    todo = {sid: song for sid, song in todo.items() if not store.get(sid, {}).get('manual')}
    lock = ROOT / '.wikipedia.lock'
    if lock.exists() and time.time() - lock.stat().st_mtime < 3 * 3600:
        print('Another run is going (.wikipedia.lock); stopping.')
        return 3
    lock.write_text(str(os.getpid()), encoding='utf-8')
    started, done, code = time.time(), 0, 0
    try:
        ids = sorted(todo)
        for i in range(0, len(ids), 10):
            if minutes is not None and time.time() - started > minutes * 60:
                break
            chunk = {sid: todo[sid] for sid in ids[i:i + 10]}
            try:
                results = lookup_many(chunk)
            except NoAnswer:
                print('Wikipedia stopped answering; progress kept, try again later.', file=sys.stderr)
                code = 2
                break
            for sid, (status, page, reason) in results.items():
                record(store, review, sid, chunk[sid], status, page, reason)
            done += len(chunk)
            save(store_file, store, review_file, review)
    finally:
        lock.unlink(missing_ok=True)
    left = len(todo) - done
    print('This run: %d songs in %ds, %d requests, %d waits (%ds); %d songs left.'
          % (done, time.time() - started, STATS['requests'], STATS['waits'], STATS['waited'], left))
    main(['', 'report'])
    return code if code else (1 if left else 0)


def record(store, review, sid, song, status, page, reason):
    if status == 'matched':
        store[sid] = {'status': 'matched', 'title': page['title'], 'url': url_of(page['title']), 'v': VERSION}
        if short_extract(page.get('extract')):
            store[sid]['extract'] = short_extract(page.get('extract'))
        review.pop(sid, None)
    elif status == 'review':
        store[sid] = {'status': 'review', 'v': VERSION}
        review[sid] = {'title': page['title'], 'url': url_of(page['title']), 'reason': reason, 'song': song['titles'][0]}
    else:
        store[sid] = {'status': 'none', 'v': VERSION}
        review.pop(sid, None)
    print(sid, store[sid]['status'], flush=True)


def save(store_file, store, review_file, review):
    store_file.write_text(json.dumps(store, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    review_file.write_text(json.dumps(review, indent=2, sort_keys=True) + '\n', encoding='utf-8')

if __name__ == '__main__':
    sys.exit(main(sys.argv))
