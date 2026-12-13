"""Offline tests for tools/kurious_facts.py. Run: python -m unittest discover tools"""
import json
import sys
import tempfile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kurious_facts as k  # noqa: E402

# The same cases are checked against the app's services/factLinks.js; keep them in step.
SLUG_CASES = [
    ("Flying Buttresses Don't Hold Up Walls—They Hold Them Down", 'flying-buttresses-dont-hold-up-walls-they-hold-them-down'),
    ('The Sahara Was Green Just 5,000 Years Ago', 'the-sahara-was-green-just-5-000-years-ago'),
    ('Why Pokémon Names Change in Café Menus', 'why-pokemon-names-change-in-cafe-menus'),
    ('The Game Your Grandparents Played Has Been Mathematically Perfected', 'the-game-your-grandparents-played-has-been-mathematically'),
    ('???', ''),
]

TOPIC = {
    'id': 'F0A479E9-1a97-4481-bb50-a5f9db87e795', 'date': '2026-11-13', 'tier': 'architecture',
    'headline': 'Flying Buttresses Hold Walls Down', 'hook': 'They push against the building, not gravity.',
    'image_url': 'https://upload.wikimedia.org/wikipedia/en/thumb/a/ab/Fair.jpg/330px-Fair.jpg',
    'blocks': [
        {'type': 'p', 'text': 'First paragraph.'}, {'type': 'p', 'text': 'Second <paragraph>.'},
        {'type': 'h', 'text': 'The problem'}, {'type': 'p', 'text': 'SECRET body text.'},
        {'type': 'img', 'url': 'https://thumb.wikimedia.org/wikipedia/commons/thumb/2/28/Notre_Dame_de_Chartres.jpg/960px-Notre_Dame_de_Chartres.jpg',
         'caption': 'Chartres Cathedral (via Wikipedia)'},
        {'type': 'h', 'text': 'Thrust'}, {'type': 'p', 'text': 'More SECRET text.'},
    ],
}


class Links(unittest.TestCase):
    def test_slugs(self):
        for headline, want in SLUG_CASES:
            self.assertEqual(k.slugify(headline), want, headline)

    def test_fact_slug_ends_in_the_id(self):
        self.assertEqual(k.fact_slug(TOPIC), 'flying-buttresses-hold-walls-down-f0a479e9')
        self.assertEqual(k.fact_slug(dict(TOPIC, headline='???')), 'f0a479e9')

    def test_chicago_today(self):
        self.assertEqual(k.chicago_today(datetime(2026, 11, 14, 5, 59, tzinfo=timezone.utc)), date(2026, 11, 13))
        self.assertEqual(k.chicago_today(datetime(2026, 11, 14, 6, 0, tzinfo=timezone.utc)), date(2026, 11, 14))
        self.assertEqual(k.chicago_today(datetime(2026, 7, 4, 4, 59, tzinfo=timezone.utc)), date(2026, 7, 3))
        self.assertEqual(k.chicago_today(datetime(2026, 7, 4, 5, 0, tzinfo=timezone.utc)), date(2026, 7, 4))


class Pages(unittest.TestCase):
    def setUp(self):
        self.saved = k.commons_credit
        k.commons_credit = lambda title: 'Jane Doe, CC BY 3.0'

    def tearDown(self):
        k.commons_credit = self.saved

    def test_entry_keeps_only_the_opening_and_skips_fair_use_photos(self):
        e = k.entry_for(TOPIC)
        self.assertEqual(e['opening'], ['First paragraph.', 'Second <paragraph>.'])
        self.assertEqual(e['rest'], ['The problem', 'Thrust'])
        self.assertIn('/commons/', e['image'])                       # the en.wikipedia fair-use cover is skipped
        self.assertFalse(e['cover'])                                  # so the photo is one from further in
        self.assertEqual(e['caption'], 'Chartres Cathedral')
        self.assertEqual(e['credit_url'], 'https://commons.wikimedia.org/wiki/File:Notre_Dame_de_Chartres.jpg')
        self.assertNotIn('SECRET', json.dumps(e))

    def test_today_shows_no_opening_and_later_days_do(self):
        e = k.entry_for(TOPIC)
        on_the_day = k.fact_page(e, [e], date(2026, 11, 13))
        later = k.fact_page(e, [e], date(2026, 11, 14))
        self.assertNotIn('First paragraph.', on_the_day)
        self.assertIn('Today&rsquo;s full story is in Kurious', on_the_day)
        self.assertIn('First paragraph.', later)
        self.assertIn('Second &lt;paragraph&gt;.', later)               # escaped
        self.assertIn('<li>Thrust</li>', later)
        for page in (on_the_day, later):
            self.assertIn('True or false?', page)
            self.assertIn('app-id=6766752682', page)
            self.assertIn('ct=web', page)
            self.assertNotIn('SECRET', page)

    def test_article_is_shown_in_full_only_with_its_sections(self):
        topic = dict(TOPIC, blocks=TOPIC['blocks'] + [
            {'type': 'quote', 'text': 'A <quote>', 'by': 'Someone'}, {'type': 'fact', 'text': 'A fact'},
            {'type': 'list', 'items': ['One', None, 'Two']}])
        e = k.entry_for(topic)
        page = k.fact_page(e, [e], date(2026, 12, 13), [e], k.article_sections(topic))
        for want in ('First paragraph.', '<h2>The problem</h2>', 'SECRET body text.', '<h2>Thrust</h2>', 'A &lt;quote&gt;',
                     '<cite>Someone</cite>', 'Worth knowing', '<li>One</li><li>Two</li>', 's 7 facts in Kurious'):
            self.assertIn(want, page)
        self.assertNotIn('Read the rest in Kurious', page)

    def test_older_articles_without_blocks(self):
        topic = {'layer_1_title': 'Start', 'layer_1_body': 'One.\n\nTwo.', 'layer_2_title': 'Next', 'layer_2_body': 'Three.'}
        sections = k.article_sections(topic)
        self.assertEqual([t for t, _ in sections], ['Start', 'Next'])
        html = k.article_html(sections)
        self.assertEqual(html, '<div class="body"><p>One.</p><p>Two.</p><h2>Next</h2><p>Three.</p></div>')

    def test_search_title_and_link_preview(self):
        e = k.entry_for(TOPIC)
        page = k.fact_page(e, [e], date(2026, 11, 14), [e])
        self.assertIn('<title>Flying Buttresses Hold Walls Down \u2013 Architecture fact | Kurious</title>', page)
        self.assertIn('name="description" content="Fun architecture fact: They push against', page)
        # a challenge's preview asks, so it must not call the hook a fact
        self.assertIn('property="og:title" content="True or false?"', page)
        self.assertIn('property="og:description" content="They push against', page)
        self.assertIn('href="/kurious/facts/architecture/"', page)
        self.assertIn('s 7 facts in Kurious', page)

    def test_related_skips_the_same_subject_and_prefers_older(self):
        facts = [{'id': i, 'subject': s} for i, s in enumerate(['new', 'zeus', 'me', 'zeus', 'me', 'hera', '', ''])]
        self.assertEqual([o['id'] for o in k.related(facts[2], facts)], [3, 5, 6])
        self.assertEqual([o['id'] for o in k.related(facts[7], facts)], [6, 5, 4])
        self.assertEqual([o['id'] for o in k.related(facts[6], facts)], [7, 5, 4])

    def test_the_same_story_points_to_the_newest_whole_article(self):
        def fact(i, day, subject):
            return {'id': i, 'slug': i, 'date': day, 'subject': subject}
        facts = [fact('teaser', '2026-12-12', 'zeus'), fact('newest', '2026-11-01', 'zeus'), fact('own', '2026-10-30', ''),
                 fact('old', '2026-10-01', 'z\u00e9us'), fact('4e20bc2d-1', '2026-09-30', 'zeus'),
                 fact('also-own', '2026-09-29', ''), fact('oldest', '2026-09-01', 'Zeus')]
        full = {f['date']: '2026-12-13' for f in facts[1:]}
        self.assertEqual(k.main_pages(facts, full), {
            'teaser': 'teaser', 'newest': 'newest', 'own': 'own', 'old': 'newest', '4e20bc2d-1': '4e20bc2d-1',
            'also-own': 'also-own', 'oldest': 'newest'})
        full['2026-12-12'] = '2027-01-11'                                   # the newest one opens up and takes over
        self.assertEqual([k.main_pages(facts, full)[i] for i in ('teaser', 'newest', 'old', 'own')],
                         ['teaser', 'teaser', 'teaser', 'own'])
        self.assertTrue(all(len(i) == 8 and i == i.lower() for i in k.STORIES))

    def test_a_corrected_page_says_so_once_and_keeps_its_article(self):
        old = k.entry_for(dict(TOPIC, id='670e7446-1'))
        new = dict(old, id='355ba7c9-1', slug='newer-355ba7c9', headline='Not <Boiled>')
        page = k.fact_page(old, [old], date(2026, 12, 13), [old], k.article_sections(TOPIC))
        note = k.correction(old, {'355ba7c9': new})
        fixed = k.with_correction(k.with_correction(page, note), note)      # every run sets it again
        self.assertEqual(fixed.count('class="fix"'), 1)
        self.assertIn('Hold Walls Down</h1>\n<aside class="fix">', fixed)
        self.assertIn('href="/kurious/facts/newer-355ba7c9">Not &lt;Boiled&gt;</a>', fixed)
        self.assertIn('SECRET body text.', fixed)
        self.assertEqual(k.with_correction(fixed, ''), page)                # and taking it out leaves the page as it was
        self.assertEqual(k.correction(new, {}), '')
        self.assertIn('never boiled sand', k.correction(old, {}))
        self.assertIn(".querySelector('.fix')", k.SCRIPT)

    def test_a_changed_headline_moves_the_page_and_fixes_the_links_to_it(self):
        fixed = dict(TOPIC, id='670e7446-1', date='2026-08-12', headline='Walls & <Old>', blocks=None, layer_1_title='One',
                     layer_1_body='Original text.', layer_2_title='Two', layer_2_body='More.')
        same_day = dict(TOPIC, id='aaaaaaaa-1', date='2026-08-12', tier='history', headline='Same day')
        older = dict(TOPIC, id='bbbbbbbb-1', date='2026-08-01', headline='Same category', debug_image_query='other')
        newer = dict(TOPIC, id='355ba7c9-1', date='2026-12-01', headline='The newer one')
        db = [fixed, same_day, older, newer]
        fetch = lambda d: [x for x in db if x['date'] == d.isoformat()]
        quiet = dict(fetch=fetch, log=lambda *_: None)
        with tempfile.TemporaryDirectory() as tmp:
            facts, today = Path(tmp) / 'kurious' / 'facts', date(2026, 12, 13)
            k.run(tmp, today, **quiet)
            was = {f.name: f.read_text(encoding='utf-8') for f in facts.glob('*.html')}
            self.assertIn('walls-old-670e7446">Walls &amp; &lt;Old&gt;</a>', was['same-category-bbbbbbbb.html'])
            # the backend now has the new headline, and the correction as the first section
            fixed.update(headline='Walls "New"', layer_1_title='Correction', layer_1_body='For the app.',
                         layer_2_title='One', layer_2_body='Original text.', layer_3_title='Two', layer_3_body='More.')
            k.run(tmp, today, **quiet)                                  # not seen until that day is fetched again
            self.assertEqual(was, {f.name: f.read_text(encoding='utf-8') for f in facts.glob('*.html')})
            k.run(tmp, today, refetch=['2026-08-12'], **quiet)
            page = (facts / 'walls-new-670e7446.html').read_text(encoding='utf-8')
            self.assertIn('<h1>Walls &quot;New&quot;</h1>\n<aside class="fix">', page)
            self.assertIn('Original text.', page)
            self.assertNotIn('For the app.', page)
            moved = (facts / 'walls-old-670e7446.html').read_text(encoding='utf-8')
            self.assertIn('url=/kurious/facts/walls-new-670e7446"', moved)
            self.assertIn('<link rel="canonical" href="https://galapptic.com/kurious/facts/walls-new-670e7446">', moved)
            self.assertNotIn('&lt;Old&gt;', moved)
            for f in facts.rglob('*.html'):
                if f.name != 'walls-old-670e7446.html':
                    self.assertNotIn('walls-old-670e7446', f.read_text(encoding='utf-8'), f.name)
            for name in ('same-day-aaaaaaaa.html', 'same-category-bbbbbbbb.html'):
                self.assertIn('Walls &quot;New&quot;</a>', (facts / name).read_text(encoding='utf-8'))
            self.assertNotIn('walls-old', (facts / 'sitemap.xml').read_text(encoding='utf-8') +
                             (facts / 'index.json').read_text(encoding='utf-8'))

    def test_story_names(self):
        self.assertEqual(k.story_of({'id': 'x', 'subject': 'Graph theory K\u00f6nigsberg'}), 'seven bridges of konigsberg')
        self.assertEqual(k.story_of({'id': 'x', 'subject': ''}), '')
        self.assertEqual(k.story_of({'id': '1E110F9E-1', 'subject': 'koji'}), 'aspergillus oryzae')
        names = [*k.STORIES.values(), *k.SAME_SUBJECT, *k.SAME_SUBJECT.values()]
        self.assertTrue(all(n.isascii() and n == n.lower().strip() for n in names))   # or they never match
        self.assertFalse(set(k.SAME_SUBJECT) & {*k.SAME_SUBJECT.values(), *k.STORIES.values()})

    def test_an_older_page_is_pointed_at_the_newer_one_once_that_is_whole(self):
        again = dict(TOPIC, id='bbbbbbbb-0000', date='2026-11-20', headline='Buttresses Again', debug_image_query='Buttress')
        days = {'2026-11-13': [dict(TOPIC, debug_image_query='Buttress')], '2026-11-20': [again]}
        asked = []

        def fetch(d):
            asked.append(d.isoformat())
            return days.get(d.isoformat(), [])

        saved = k.FIRST_DAY
        k.FIRST_DAY = date(2026, 11, 13)
        try:
            with tempfile.TemporaryDirectory() as root:
                facts = Path(root) / 'kurious' / 'facts'
                old, new = 'flying-buttresses-hold-walls-down-f0a479e9', 'buttresses-again-bbbbbbbb'

                def run(day):
                    asked.clear()
                    k.run(root, day, fetch=fetch, log=lambda *_: None)
                    return ((facts / f'{old}.html').read_text(encoding='utf-8'),
                            (facts / 'sitemap.xml').read_text(encoding='utf-8'))

                page, listed = run(date(2026, 12, 14))                      # only the older one is whole
                self.assertIn(f'rel="canonical" href="{k.SITE}{k.FACTS_PATH}/{old}"', page)
                self.assertIn(old, listed)
                page, listed = run(date(2026, 12, 20))                      # both are: the older page isn't fetched again
                self.assertNotIn('2026-11-13', asked)
                self.assertIn(f'rel="canonical" href="{k.SITE}{k.FACTS_PATH}/{new}"', page)
                self.assertIn(f'property="og:url" content="{k.SITE}{k.FACTS_PATH}/{old}"', page)
                self.assertIn('SECRET', page)
                self.assertNotIn(old, listed)
                self.assertIn(new, listed)
                self.assertIn(old, (facts / 'architecture' / 'index.html').read_text(encoding='utf-8'))
        finally:
            k.FIRST_DAY = saved

    def test_every_category_has_a_page_of_its_own(self):
        self.assertEqual(set(k.HUBS), set(k.LABELS))
        self.assertEqual(len({slug for slug, _, _ in k.HUBS.values()}), len(k.HUBS))
        for slug, _, _ in k.HUBS.values():
            self.assertEqual(slug, k.slugify(slug))

    def test_whole_article_after_30_days_and_never_lost(self):
        days = {'2026-11-13': [TOPIC]}
        asked, down = [], set()

        def fetch(d):
            asked.append(d.isoformat())
            if d.isoformat() in down:
                raise RuntimeError('backend is down')
            return days.get(d.isoformat(), [])

        saved = k.FIRST_DAY
        k.FIRST_DAY = date(2026, 11, 13)
        try:
            with tempfile.TemporaryDirectory() as root:
                facts = Path(root) / 'kurious' / 'facts'
                page = facts / 'flying-buttresses-hold-walls-down-f0a479e9.html'

                def run(day, **how):
                    asked.clear()
                    k.run(root, day, fetch=fetch, log=lambda *_: None, **how)
                    for kept in ('_state.json', 'index.json'):
                        self.assertNotIn('SECRET', (facts / kept).read_text(encoding='utf-8'))
                    return page.read_text(encoding='utf-8')

                self.assertNotIn('SECRET', run(date(2026, 12, 12)))         # 29 days
                down.add('2026-11-13')
                self.assertNotIn('SECRET', run(date(2026, 12, 13)))         # 30 days, but it couldn't be fetched
                down.clear()
                self.assertIn('SECRET', run(date(2026, 12, 14)))            # so the next day tries again
                self.assertIn('<lastmod>2026-12-14</lastmod>', (facts / 'sitemap.xml').read_text(encoding='utf-8'))
                self.assertIn('SECRET', run(date(2026, 12, 15)))
                self.assertNotIn('2026-11-13', asked)                       # done: not asked for again
                self.assertIn('SECRET', run(date(2026, 12, 15), rebuild_all=True))
                self.assertIn('2026-11-13', asked)
                down.add('2026-11-13')
                self.assertIn('SECRET', run(date(2026, 12, 16), rebuild_all=True))
                down.clear()
                days['2026-11-13'] = []                                     # an empty answer doesn't delete its pages
                self.assertIn('SECRET', run(date(2026, 12, 16), rebuild_all=True))
                hub = (facts / 'architecture' / 'index.html').read_text(encoding='utf-8')
                self.assertIn('<h1>Fun architecture facts</h1>', hub)
                self.assertIn('flying-buttresses-hold-walls-down-f0a479e9', hub)
                self.assertNotIn('SECRET', hub)
                sitemap = (facts / 'sitemap.xml').read_text(encoding='utf-8')
                self.assertIn('/kurious/facts/architecture/</loc>', sitemap)
                # more than 2 weeks old: on its category's page, not the front page
                front = (facts / 'index.html').read_text(encoding='utf-8')
                self.assertNotIn('flying-buttresses', front)
                self.assertIn('href="/kurious/facts/architecture/"', front)
        finally:
            k.FIRST_DAY = saved

    def test_run_writes_pages_and_never_a_future_day(self):
        future = dict(TOPIC, id='aaaaaaaa-0000', date='2026-11-15', headline='Tomorrow')
        days = {'2026-11-13': [TOPIC], '2026-11-14': [], '2026-11-15': [future]}
        asked = []

        def fetch(d):
            asked.append(d.isoformat())
            return days.get(d.isoformat(), [])

        saved = k.FIRST_DAY
        k.FIRST_DAY = date(2026, 11, 12)
        try:
            with tempfile.TemporaryDirectory() as root:
                k.run(root, date(2026, 11, 14), fetch=fetch, log=lambda *_: None)
                facts = Path(root) / 'kurious' / 'facts'
                self.assertTrue((facts / 'flying-buttresses-hold-walls-down-f0a479e9.html').exists())
                index = json.loads((facts / 'index.json').read_text(encoding='utf-8'))
                self.assertEqual([f['slug'] for f in index['facts']], ['flying-buttresses-hold-walls-down-f0a479e9'])
                self.assertNotIn('opening', index['facts'][0])
                self.assertIn('flying-buttresses-hold-walls-down-f0a479e9', (facts / 'sitemap.xml').read_text())
                # the next run only asks for days it hasn't seen, plus yesterday and today
                asked.clear()
                k.run(root, date(2026, 11, 14), fetch=fetch, log=lambda *_: None)
                self.assertEqual(asked, ['2026-11-13', '2026-11-14'])
        finally:
            k.FIRST_DAY = saved
        self.assertNotIn('2026-11-15', asked)


if __name__ == '__main__':
    unittest.main()
