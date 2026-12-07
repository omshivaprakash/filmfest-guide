"""One record per film per festival edition, shared by the world-editions, big-five and india extractors.

The same screening can arrive twice: once from Wikidata (id q<film>-q<fest>-<year>) and once from a Wikipedia
table (wp-…), or as two Wikipedia rows under the original and the English title. Rows of one edition that point to
the same Wikidata film are merged into the richest of them, keeping every award, section and source.

    python3 tools/extractors/films_dedupe.py           # merge duplicates in the film shards in place
    python3 tools/extractors/films_dedupe.py --check   # self-test only
"""
import json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
UNLISTED = 'Format unlisted'


def enrich_films():
    """Film id -> enrich record (Wikidata id, runtime, genres, poster), or {} before the enrich extractor has run."""
    try:
        return json.load(open(os.path.join(ROOT, 'data', 'enrich', 'films.json')))['films']
    except (OSError, ValueError, KeyError):
        return {}


def merge_duplicates(films, extras):
    """films: list of film records; extras: enrich records by film id. Returns the list without duplicates, order kept."""
    groups = {}
    for film in films:
        qid = film.get('wikidata') or extras.get(film['id'], {}).get('wikidata')
        groups.setdefault((film['festival'], film['year'], qid) if qid else film['id'], []).append(film)
    out = []
    for key, group in groups.items():
        if len(group) == 1:
            out.append(group[0])
            continue
        # Richest first: enrich facts (poster, runtime), then filled fields; a Wikidata-scheme id wins a tie.
        filled = lambda f: sum(bool(f.get(k)) for k in ('credits', 'section', 'country', 'language', 'summary')) + (f['format'] != UNLISTED)
        keep, *rest = sorted(group, key=lambda f: (-len(extras.get(f['id'], {})), -filled(f), not f['id'].startswith('q'), len(f['id']), f['id']))
        sections = [keep['section']] if keep.get('section') else []
        for other in rest:
            for award in other['awards']:
                if not any(a[0] == award[0] and a[2:] == award[2:] for a in keep['awards']):
                    keep['awards'].append(award)
            keep['sources'] += [s for s in other['sources'] if s not in keep['sources']]
            if other.get('section') and other['section'] not in sections:
                sections.append(other['section'])
            if not keep['credits']:
                keep['credits'] = other['credits']
            if keep['format'] == UNLISTED:
                keep['format'] = other['format']
            for field in ('country', 'language', 'summary', 'checked'):
                if other.get(field) and not keep.get(field):
                    keep[field] = other[field]
        if sections:
            keep['section'] = ', '.join(sections)
        keep['wikidata'] = key[2]
        keep['awards'].sort(key=lambda a: a[0].startswith('Nominated'))  # wins before nominations, otherwise as found
        out.append(keep)
    return out


def check():
    wp = {'id': 'wp-q1-2010-brother', 'title': 'Brother', 'festival': 'Q1', 'year': 2010, 'format': UNLISTED, 'credits': [['Director', 'D']],
          'awards': [], 'sources': ['a'], 'section': 'Competition'}
    wd = {'id': 'q7-q1-2010', 'title': 'Hermano', 'festival': 'Q1', 'year': 2010, 'format': 'Feature', 'credits': [['Director', 'D']],
          'awards': [['Golden George', 'b']], 'sources': ['b'], 'wikidata': 'Q7'}
    other = {'id': 'wp-q1-2010-other', 'title': 'Other', 'festival': 'Q1', 'year': 2010, 'format': UNLISTED, 'credits': [], 'awards': [], 'sources': []}
    out = merge_duplicates([wp, wd, other], {'wp-q1-2010-brother': {'wikidata': 'Q7'}})
    assert [f['id'] for f in out] == ['wp-q1-2010-brother', 'wp-q1-2010-other'], out  # the enriched row keeps its poster id
    assert out[0]['awards'] == [['Golden George', 'b']] and out[0]['sources'] == ['a', 'b'] and out[0]['wikidata'] == 'Q7' and out[0]['format'] == 'Feature'
    a = dict(wp, id='wp-q1-2010-a', section='Love', awards=[], sources=[])
    b = dict(wp, id='wp-q1-2010-b', section='Archive', awards=[], sources=[])
    assert merge_duplicates([a, b], {a['id']: {'wikidata': 'Q9'}, b['id']: {'wikidata': 'Q9'}})[0]['section'] == 'Love, Archive'
    assert len(merge_duplicates([a, dict(b, year=2011)], {a['id']: {'wikidata': 'Q9'}, b['id']: {'wikidata': 'Q9'}})) == 2  # other edition
    print('films_dedupe self-check passed')


def main():
    extras = enrich_films()
    for path in json.load(open(os.path.join(ROOT, 'data', 'shards.json'))):
        full = os.path.join(ROOT, path)
        shard = json.load(open(full))
        before = len(shard['films'])
        shard['films'] = merge_duplicates(shard['films'], extras)
        if len(shard['films']) == before:
            continue
        with open(full, 'w') as f:  # same layout each extractor writes
            if 'india' in path:
                f.write(json.dumps(shard, ensure_ascii=False, indent=1) + '\n')
            else:
                json.dump(shard, f, ensure_ascii=False, separators=(',', ':'))
                f.write('\n')
        print(f'{path}: {before} -> {len(shard["films"])} films')


if __name__ == '__main__':
    check()
    if '--check' not in sys.argv:
        main()
