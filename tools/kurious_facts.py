#!/usr/bin/env python3
"""Kurious fact pages for galapptic.com/kurious/facts/, run daily by .github/workflows/kurious-facts.yml.

Each of the app's facts gets a page at /kurious/facts/<slug> (the file <slug>.html; GitHub Pages serves it without
the .html). <slug> is the headline as lowercase ASCII words joined by hyphens, at most 60 characters and cut at a word,
then a hyphen and the first 8 characters of the topic id. The app builds the same links for its "Challenge a friend"
cards (services/factLinks.js in the kurious repo), so change both together. If they ever disagree, 404.html finds the
page by the id at the end of the link.

What a page shows (the owner's choices, 2026-11-14 and 2026-12-13): recent days' articles are what Kurious Explorer
sells, so the web shows only their opening; older ones are there in full, so people can find them with a search.
- On the fact's own day: the headline, the hook and the main photo, then the app button.
- From the next day on: the article's first section too, then the titles of the other sections and "Read the rest in
  Kurious".
- From FULL_AFTER_DAYS (30) days on: the whole article, every section.
Every page ends with "Get tomorrow's 7 facts in Kurious", and links to its category's page and to 3 other facts in that
category. No ads (owner, 2026-12-12).
- With ?challenge=1 (the app's challenge cards), the page first asks "True or false?" about the hook, and the app
  button's campaign is ct=challenge. With ?ref=pinterest it is ct=pinterest. Otherwise it is ct=web.

The same story told again (owner, 2026-12-13): every page stays up, but the older ones name the newest one that shows
its whole article as the main page (rel=canonical), and only main pages are in the sitemap, so they don't compete with
each other on Google. "The same story" is the same subject, or one SAME_SUBJECT says is the same, except for the
facts in STORIES. Link previews keep
each page's own address (og:url), or a challenge card would show another fact's headline.

Other pages: /kurious/facts/<category>/ for each category in HUBS (every fact in it, newest first), and
/kurious/facts/ (the categories, and the latest 2 weeks).

An article under 30 days old is never written to this public repo beyond its opening, and index.json and _state.json
never hold a full article: the text comes from the backend on the day a page gets it. A day after today
(America/Chicago) is never published, though the backend serves future days.

Usage: python tools/kurious_facts.py [--rebuild-all] [--refetch YYYY-MM-DD ...] [--today YYYY-MM-DD] [--root DIR]
Stdlib only.
"""
import argparse
import html
import json
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

BACKEND = 'https://web-production-fe98b.up.railway.app'
SITE = 'https://galapptic.com'
FACTS_PATH = '/kurious/facts'
APP_ID = '6766752682'
PROVIDER = '128866802'
FIRST_DAY = date(2026, 7, 15)     # the app's first topics are from late July 2026
UA = 'GalappticSite/1.0 (kurious fact pages; https://galapptic.com)'
SLUG_WORDS_MAX = 60
FULL_AFTER_DAYS = 30              # the whole article is on the web from this many days after the fact's own day
LATEST_DAYS = 14                  # what /kurious/facts/ lists by day
RELATED = 3                       # other facts in the same category linked from each page

LABELS = {
    'biology': 'Biology', 'physics': 'Physics', 'history': 'History', 'food': 'Food & Cuisine',
    'technology': 'Technology', 'mathematics': 'Mathematics', 'psychology': 'Psychology', 'astronomy': 'Astronomy',
    'artsculture': 'Arts & Culture', 'chemistry': 'Chemistry', 'earthspace': 'Earth & Space',
    'sports': 'Sports & Athletics', 'language': 'Language', 'medicine': 'Medicine', 'philosophy': 'Philosophy',
    'geography': 'Geography', 'mythology': 'Mythology & Folklore', 'law': 'Law & Justice', 'economics': 'Economics',
    'sociology': 'Sociology', 'anthropology': 'Anthropology', 'paleontology': 'Dinosaurs & Fossils',
    'ocean': 'Oceans', 'music': 'Music', 'literature': 'Books & Literature', 'architecture': 'Architecture',
    'film': 'Film & TV', 'inventions': 'Inventions', 'exploration': 'Explorers & Expeditions',
    'business': 'Business & Brands', 'games': 'Games & Puzzles',
}

# A fact's subject is the backend's image search, so one story can have several. These always mean the same story
# (written without accents). Broader ones ("arrow", "robert nozick") aren't here: their facts are in STORIES.
SAME_SUBJECT = {
    'koji': 'aspergillus oryzae',
    'bioluminescent bay': 'dinoflagellate', 'bioluminescent dinoflagellate': 'dinoflagellate',
    'dinoflagellate bioluminescence': 'dinoflagellate', 'bioluminescence plankton': 'dinoflagellate',
    'tonal language': 'tone (linguistics)', 'tone language': 'tone (linguistics)',
    'fiber optic cable': 'fiber optics', 'optical fiber': 'fiber optics',
    'cowrie': 'cowrie shell',
    'semper augustus': 'tulip mania',
    'gallium metal': 'gallium',
    'caesium metal': 'cesium',
    'fullerene': 'buckminsterfullerene',
    'liquid helium': 'superfluid helium',
    'penicillin mold': 'penicillin',
    'lobotomy': 'transorbital lobotomy',
    'trepanation skull': 'trepanation',
    'fever immune response': 'fever',
    'stalactite stalagmite': 'stalactite',
    'graph theory konigsberg': 'seven bridges of konigsberg',
    'gideon wainwright supreme court': 'gideon v. wainwright',
    'zimbabwean dollar hyperinflation': 'zimbabwean dollar',
    'spotlight effect psychology': 'spotlight effect',
    'sapa (condiment)': 'defrutum',
}

# Facts whose subject doesn't say which story they tell: the first 8 characters of the id -> the story's name.
# Checked by hand on 2026-12-13, all pairs of facts that read alike. If a new fact repeats a subject with a story of its
# own, add it to the first part; otherwise its page takes over from the older ones on Google.
STORIES = {
    # share a subject with others, but tell a different story
    '8b3364e2': 'neanderthal burials',
    'c53c53f0': 'prime numbers in atoms',
    '82a741b1': 'ukiyo-e in paris',
    'b93d732a': 'ailsa craig curling stones',
    '3d3af892': 'reading the rosetta stone', 'be009f5b': 'reading the rosetta stone',
    '9bb27e39': 'anansi and death', '0dbbb513': 'anansi and death', 'b3635867': 'anansi and death',
    'cae3bdf6': 'anansi in america',
    '18517bc9': 'printing press propaganda',
    '98108460': 'stained glass chemistry',
    'e9a26aed': 'life in the atacama',
    '5bc812d4': 'silk smuggling',
    '79eca53f': 'pulsar',
    'c40ce700': "stradivari's secret",
    'fb33f324': 'life at hydrothermal vents',
    'ca5f9483': 'garum', '0f824f66': 'aged fish sauce',
    '8a54c659': 'the trolley dilemma',
    'f9ffceeb': 'dolphin sonar',
    'b8650403': 'tardigrades and radiation',
    '4e20bc2d': "zeno's arrow",
    '7ffd0349': 'fiber optic speed',
    'a2cc1e56': 'flux pinning',
    # tell the same story as others under a different subject, or under none
    'a4832e01': 'endurance (ship, 1912)',
    '91050d97': 'sloth moth',
    '5a82a9a7': 'dinosaurs on their nests', 'b096ac58': 'dinosaurs on their nests',
    '1e0db0d4': 'aspergillus oryzae',
    '363be0dc': 'quantum tunneling',
    '584becf1': 'vanilla pollination', 'c5e65406': 'vanilla pollination', '38dccea6': 'vanilla pollination',
    '42ccf1ca': 'jury nullification',
    'ce7f6afe': 'first juries', '13ec884b': 'first juries',
    '94728c1c': 'tulip mania',
    '8e9d480d': 'nintendo cards', '1b4123cd': 'nintendo cards',
    '2d15b353': 'vampire finches', '8b542e44': 'vampire finches',
    '8915ceb1': 'gallium',
    '914d0c15': 'penicillin',
    'a3e4926c': 'piraha people', '29180b70': 'piraha people',
    '06006b9d': 'record grooves', '96bd0e7b': 'record grooves',
    '8a6c6c48': 'record needle', 'e1b9b719': 'record needle',
    '3a5c5dd9': 'dancing plague',
    '584137fc': 'de beers',
    '4f6728e1': 'fiber optics',
    '08b2a4ab': 'diamonds are carbon', '6d1e0536': 'diamonds are carbon',
    'e9c7ab5e': 'tardigrade', '31b2cce5': 'tardigrade',
    'a9c3cb33': 'umami',
    'e9ee8023': 'dead sea',
    '4eebcff4': 'egyptian animal mummies', '7307837f': 'egyptian animal mummies',
    '56efdee3': 'glowing mushrooms', 'f2ccd8b9': 'glowing mushrooms',
    'af0456ab': 'libet experiment', 'b1f7547d': 'libet experiment', '0e419838': 'libet experiment',
    'bd1c230a': 'experience machine', '1a2b3e20': 'experience machine', '86267407': 'experience machine',
    '7060a6a3': 'bystander effect', 'eb212fe3': 'bystander effect',
    '4ec3ab8e': 'dinoflagellate', 'c4421444': 'dinoflagellate',
    'af64014d': 'antikythera mechanism',
    'da1496f2': 'old faithful geyser',
    '94e0b069': 'neanderthal burials',
    '34c7331e': 'badminton shuttlecock',
    '0c941da3': 'ukiyo-e',
    '92390f85': 'knowledge argument',
    '7f22eb55': 'cowrie shell', 'bd96e8ba': 'cowrie shell',
    '9b05546f': 'social rejection', '0c3677e8': 'social rejection', '57400b9c': 'social rejection',
    '964ed3bd': 'anansi in america',
    '044a928c': 'fibonacci in nature', '7a0a645b': 'fibonacci in nature', '85c2d55d': 'fibonacci in nature',
    'cf542140': 'magna carta',
    '510a2a4f': 'copying voices', '8908837f': 'copying voices',
    'c950b069': 'white phosphorus',
    '9fc31b1d': 'hawking radiation',
    '8aec5a67': 'old sunlight', '962d06c7': 'old sunlight',
    '77fff52d': "archer's paradox", '07020cef': "archer's paradox", 'fc9c004c': "archer's paradox",
    'e32b2003': 'hitting the wall', 'feead3dc': 'hitting the wall',
    'f75d6157': 'printing press propaganda',
    'b48c892e': 'zimbabwean dollar', '359789db': 'zimbabwean dollar',
    '458ace17': 'neutron star',
    '3d894502': 'archerfish',
    'fae0b4fc': '1973 oil embargo', 'd1516e75': '1973 oil embargo',
    'c0c4cfdf': 'roman concrete',
    '98595e37': 'yam system', '12882841': 'yam system',
    'fd630df8': 'axolotl',
    '5bb93a66': 'periscope',
    '906664e5': 'twisting in midair', '899384a0': 'twisting in midair',
    '34bb0461': 'chinese room',
    '8534fd6a': 'japanese joinery', 'd2420720': 'japanese joinery',
    '2f892c34': 'brine pool',
    'ba67496b': 'ship of theseus',
    'e65c851e': 'library of alexandria',
    'dd376315': 'hagfish',
    'ad99bef6': 'focal-plane shutter',
    '7ab684bf': 'prime number',
    '7be6a554': 'losing money hurts', 'e95e935b': 'losing money hurts',
    '974502b3': 'diamond-water paradox', 'b199edd6': 'diamond-water paradox',
    'c1776570': 'multitasking', 'c3a9ec88': 'multitasking',
    'f64da17d': 'paper folding',
    '1483959e': 'rapid eye movement sleep',
    '72798205': 'spiral staircase',
    '15ed58fc': 'thumb ring',
    'd1871a41': 'pedestrian lanes', '29bea23a': 'pedestrian lanes',
    'f22efb5d': 'great fire of london',
    '98584f31': 'riftia pachyptila',
    '670e7446': 'murder hole',
    'c6868210': 'elevator manners', 'f99bc6d0': 'elevator manners',
    '09e104b9': 'honey',
    'e443e38e': 'yakhchal',
    'ab40d41e': 'watch hairspring', '18db7008': 'watch hairspring',
    '5d979be4': 'problem of other minds',
    'e1e459b1': 'perceptual asynchrony',
    'e14c0b6a': 'stained glass',
}

# Old facts a newer one corrects (owner, 2026-12-13): the first 8 characters of the id -> (the newer one's, what it
# corrects). The note is at the top of the old page, and a challenge link to it doesn't ask "True or false?". Say only
# what the newer article says.
CORRECTIONS = {
    '670e7446': ('355ba7c9',
        "Castle defenders never boiled sand. Sand doesn't even melt below about 3,100\u00b0F (1,700\u00b0C). What they could do "
        'was heat it until it was scorching hot. This article first ran as "Medieval castles rained boiling sand '
        'through murder holes on invaders".'),
    '72798205': ('58192ac2',
        'The story that castle stairs turn clockwise to trap right-handed attackers is mostly a myth. It traces back to a '
        '1902 book, and a study of many castles found that stairs turning the other way were common. This article first ran as "Medieval spiral staircases twisted clockwise to trap '
        'right-handed attackers".'),
    'e4b15e81': ('5015cb9f',
        'There is almost no evidence that Roman soldiers were paid in salt. No surviving Roman text describes it, and they '
        'were paid in coin. The word "salary" does come from the Latin word for salt. This article first ran as "Ancient '
        'Roman Soldiers Got Paid in Salt".'),
    'ef30b76b': ('55fc6b23',
        "Window glass doesn't flow the way this article says. By one calculation, old cathedral glass would need far longer "
        'than the age of the universe to sag noticeably. This article first ran as "Glass flows so slowly mountains '
        'crumble faster".'),
}

# Each category's own page: (its address under /kurious/facts/, the word people search with: "Fun <word> facts",
# what's in it). The intros name only things the facts themselves say.
HUBS = {
    'biology': ('biology', 'biology',
        'Animals and living things do stranger things than most fiction: spiders that dance to survive, glass '
        'frogs you can see straight through, and fish dads that get pregnant.'),
    'physics': ('physics', 'physics',
        'The rules of the universe are odd up close. Here is why nuclear reactors glow blue, why a spinning top '
        'refuses to fall over, and how trillions of particles pass through you without a trace.'),
    'history': ('history', 'history',
        'The stories behind the dates: a fortress built without mortar, ice kept frozen through a desert summer, '
        'and legends that fall apart once you check them.'),
    'food': ('food', 'food',
        'Where dinner really comes from: the three-year wait behind vanilla, the first latkes (made of cheese), '
        'and the syrup Rome cooked in lead.'),
    'technology': ('technology', 'technology',
        'How everyday machines work and where they came from, from the brakes in your car and the hard drive in a '
        'computer to the silk loom that taught machines to follow instructions.'),
    'mathematics': ('math', 'math',
        'Numbers that outgrow the universe, puzzles that fooled professional mathematicians, and proofs that '
        'sound impossible.'),
    'psychology': ('psychology', 'psychology',
        "Your brain hides a lot from you. It deletes your blinks, paints over a hole in your vision, and won't "
        'let go of unfinished business.'),
    'astronomy': ('astronomy', 'astronomy',
        'Planets that drift without a star, dead stars that keep near-perfect time, and methane rain on Titan: '
        'facts from the rest of the universe.'),
    'artsculture': ('arts-culture', 'art and culture',
        'The tricks and stories behind the art: paint made with eggs, 230 feet of embroidered history, and wooden '
        'temples that survive earthquakes by swaying.'),
    'chemistry': ('chemistry', 'chemistry',
        'A metal that bursts into flames in water, an acid that eats glass, and the tiny, nearly perfect cubes in '
        'your salt shaker: what the world is made of, and how it behaves.'),
    'earthspace': ('earth-space', 'Earth and space',
        'The planet under your feet is busy: rivers of lava in hidden tunnels, a lake that freezes clear enough '
        'to see through, and an Antarctic waterfall that runs red.'),
    'sports': ('sports', 'sports',
        'Why marathoners hit a wall at mile 20, how high jumpers clear a bar their bodies never quite cross, and '
        'what all those dimples do for a golf ball.'),
    'language': ('language', 'language',
        'Where words come from and what languages can do: how "quarantine" was born in Venice, why "robot" began '
        'as a Czech word, and how children invented a grammar adults could not.'),
    'medicine': ('medicine', 'medical',
        'How the body works, and how doctors slowly learned to fix it, from surgeons who raced the clock to the '
        'doctor who was mocked for telling them to wash their hands.'),
    'philosophy': ('philosophy', 'philosophy',
        "Old puzzles that still don't have an easy answer: the ship that became two ships, the machine that "
        'promises lifelong bliss, and whether you can prove anyone else has a mind.'),
    'geography': ('geography', 'geography',
        'Strange places and stranger borders: a town where your front door decides your country, a gas crater '
        'that has burned for decades, and an island whose trees look like they came from another planet.'),
    'mythology': ('mythology', 'mythology',
        "Gods, monsters and folklore from around the world: Loki's chains, the seal wives who could never find "
        'their way home, and the sun goddess who sulked in a cave.'),
    'law': ('law', 'law',
        'The cases and odd rules that decided how we live: the thief who picked an empty pocket, the 1710 law '
        'that gave writers their own words, and a 1677 one that still decides which deals count.'),
    'economics': ('economics', 'economics',
        'Money gets weird. A tulip bulb once cost more than an Amsterdam house, oil prices once went negative, '
        'and on the island of Yap the money stays put while its owners change.'),
    'sociology': ('sociology', 'sociology',
        'What people do in groups without noticing: the silent choreography in every elevator, the lanes crowds '
        'form on their own, and why queue jumping makes us furious.'),
    'anthropology': ('anthropology', 'anthropology',
        'How people have lived, from temples older than Stonehenge to an Amazon people who count without numbers '
        'and the millions of animals Egypt mummified for its gods.'),
    'paleontology': ('dinosaurs', 'dinosaur and fossil',
        'What bones, eggs and feathers give away about life long before us: the colors of dinosaurs, parents that '
        'sat on their nests, and sea dragons that gave birth in the open ocean.'),
    'ocean': ('ocean', 'ocean',
        'Most of the ocean is dark, deep and full of surprises, like a fish with a see-through head, giant worms '
        'that live without a stomach, and a squid that turns itself inside out.'),
    'music': ('music', 'music',
        'Instruments, sound and the people behind them, including one you play without touching and a violin that '
        'grew a trumpet horn.'),
    'literature': ('literature', 'literature',
        'The stories behind the books: a 50-word bet that became a Dr. Seuss classic, and the volcano, storm and '
        'dare that gave us Frankenstein.'),
    'architecture': ('architecture', 'architecture',
        'How buildings stand up and what they hide: a crooked Parthenon that looks straight, a Roman dome that is '
        'still hard to beat, and cathedral walls held down by flying buttresses.'),
    'film': ('film-tv', 'movie and TV',
        'Movie tricks from before computers, and the risks behind famous films: actors shrunk by the camera, an '
        '18-inch puppet that became a giant monster, and the cartoon that nearly sank Disney.'),
    'inventions': ('inventions', 'invention',
        "How ordinary things were invented, often by accident: the glue that wouldn't stick, the safety pin that "
        'came out of a debt, and the dog walk that led to Velcro.'),
    'exploration': ('exploration', 'exploration',
        'Journeys into the unknown: six men on nine balsa logs, a submarine that crossed the top of the world, '
        'and a crew that lost its ship in Antarctic ice and still came home.'),
    'business': ('business', 'business',
        'How famous brands really started. Nintendo sold playing cards, Nike resold Japanese sneakers, and Mr. '
        "Peanut began as a schoolboy's $5 doodle."),
    'games': ('games', 'game and puzzle',
        'Board games and puzzles, old and new: a 4,500-year-old game with its rules on a clay tablet, matchboxes '
        'that learned to win, and why perfect tic-tac-toe always ends in a draw.'),
}


# ── links ────────────────────────────────────────────────────────────────────

def slugify(text, limit=SLUG_WORDS_MAX):
    """Same steps as slugify() in the app's services/factLinks.js."""
    t = unicodedata.normalize('NFKD', text or '')
    t = re.sub('[̀-ͯ]', '', t).lower()
    t = re.sub("['’]", '', t)
    t = re.sub('[^a-z0-9]+', '-', t).strip('-')
    if len(t) > limit:
        t = t[:limit]
        cut = t.rfind('-')
        if cut > 0:
            t = t[:cut]
    return t


def fact_slug(topic):
    words = slugify(topic.get('headline', ''))
    short = str(topic['id'])[:8].lower()
    return f'{words}-{short}' if words else short


def hub_of(category):
    """(address, word, intro) of a category's page; one the app adds later gets a plain one until it's in HUBS."""
    if category in HUBS:
        return HUBS[category]
    label = LABELS.get(category, (category or 'other').title())
    return slugify(category) or 'other', label.lower(), f'Surprising, true {label.lower()} facts from Kurious.'


def hub_path(category):
    return f'{FACTS_PATH}/{hub_of(category)[0]}/'


def upper_first(words):
    return words[:1].upper() + words[1:]


def store_link(ct):
    return f'https://apps.apple.com/app/apple-store/id{APP_ID}?pt={PROVIDER}&ct={ct}&mt=8'


# ── dates ────────────────────────────────────────────────────────────────────

def _nth_sunday(year, month, n):
    d = date(year, month, 1)
    d += timedelta(days=(6 - d.weekday()) % 7)
    return d + timedelta(weeks=n - 1)


def chicago_today(now=None):
    """Today in America/Chicago (US daylight saving rules; zoneinfo isn't always there on Windows)."""
    now = now or datetime.now(timezone.utc)
    y = now.year
    dst_start = datetime(y, 3, _nth_sunday(y, 3, 2).day, 8, tzinfo=timezone.utc)    # 2am CST
    dst_end = datetime(y, 11, _nth_sunday(y, 11, 1).day, 7, tzinfo=timezone.utc)    # 2am CDT
    offset = -5 if dst_start <= now < dst_end else -6
    return (now + timedelta(hours=offset)).date()


def nice_date(d):
    return f'{d:%B} {d.day}, {d.year}'


# ── fetching ─────────────────────────────────────────────────────────────────

def get_json(url, tries=3):
    last = None
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'application/json'})
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.loads(r.read().decode('utf-8'))
        except Exception as e:      # noqa: BLE001 (network: retry, then give up on this one)
            last = e
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f'{url}: {last}')


def day_topics(d):
    return get_json(f'{BACKEND}/topics/by-date/{d.isoformat()}').get('topics') or []


def commons_file(url):
    """'File:Name.jpg' for a Wikimedia Commons image URL (full size or thumbnail), else None. English Wikipedia's own
    uploads (/wikipedia/en/) are fair-use images and are never shown here."""
    m = re.search(r'/wikipedia/commons/(?:thumb/)?[0-9a-f]/[0-9a-f]{2}/([^/?#]+)', url or '')
    return 'File:' + urllib.parse.unquote(m.group(1)) if m else None


def strip_tags(s):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', '', s or ''))).strip()


def commons_credit(file_title):
    """'Author, Licence' for a Commons file, or '' if it can't be read."""
    try:
        q = urllib.parse.urlencode({'action': 'query', 'titles': file_title, 'prop': 'imageinfo',
                                    'iiprop': 'extmetadata', 'format': 'json', 'formatversion': 2})
        page = get_json(f'https://commons.wikimedia.org/w/api.php?{q}', tries=2)['query']['pages'][0]
        meta = page['imageinfo'][0]['extmetadata']
        artist = strip_tags(meta.get('Artist', {}).get('value', ''))
        artist = re.sub(r'^(?:photo(?:graph)?(?:\s+by)?|by)\s*:?\s+', '', artist, flags=re.I)[:80]
        licence = strip_tags(meta.get('LicenseShortName', {}).get('value', ''))[:40]
        return ', '.join(p for p in (artist, licence) if p)
    except Exception:               # noqa: BLE001 (the plain Commons link still credits it)
        return ''


# ── one fact ─────────────────────────────────────────────────────────────────

def main_photo(topic):
    """(url, caption) of the first Commons photo in the topic, or (None, None)."""
    options = [(topic.get('image_url'), None)]
    options += [(b.get('url'), b.get('caption')) for b in (topic.get('blocks') or []) if b.get('type') == 'img']
    for k in range(1, 6):
        options.append((topic.get(f'layer_{k}_image'), topic.get(f'layer_{k}_image_caption')))
    for url, caption in options:
        if url and commons_file(url):
            return url, re.sub(r'\s*\(via Wikipedia\)\s*$', '', caption or '').strip() or None
    return None, None


def opening_and_rest(topic):
    """(paragraphs of the first section, titles of the other sections)."""
    blocks = topic.get('blocks') or []
    if blocks:
        opening, rest, in_first = [], [], True
        for b in blocks:
            if b.get('type') == 'h':
                in_first = False
                if (b.get('text') or '').strip():
                    rest.append(b['text'].strip())
            elif in_first and b.get('type') == 'p' and (b.get('text') or '').strip():
                opening.append(b['text'].strip())
        return opening, rest
    n = int(topic.get('num_layers') or 5)
    opening = [p.strip() for p in (topic.get('layer_1_body') or '').split('\n') if p.strip()]
    rest = [topic.get(f'layer_{k}_title').strip() for k in range(2, n + 1) if (topic.get(f'layer_{k}_title') or '').strip()]
    return opening, rest


def article_sections(topic):
    """The whole article, like topicSections() in the app's constants/categories.js: [(title or None, blocks)]."""
    sections = []
    for b in topic.get('blocks') or []:
        kind, text = b.get('type'), (b.get('text') or '').strip()
        if kind == 'h' and text:
            sections.append((text, []))
        elif (kind in ('p', 'quote', 'fact') and text) or (kind == 'list' and any(b.get('items') or [])):
            if not sections:
                sections.append((None, []))
            sections[-1][1].append(b)
    if sections:
        return sections
    for k in range(1, 6):
        title, body = (topic.get(f'layer_{k}_title') or '').strip(), topic.get(f'layer_{k}_body') or ''
        blocks = [{'type': 'p', 'text': p.strip()} for p in body.split('\n') if p.strip()]
        if blocks:
            sections.append((title or None, blocks))
    return sections


def entry_for(topic, old=None):
    """What _state.json keeps about a fact: its opening and section titles, never the rest of the article."""
    url, caption = main_photo(topic)
    file_title = commons_file(url) if url else None
    credit = (old or {}).get('credit') if old and old.get('image') == url else None
    if credit is None and file_title:
        credit = commons_credit(file_title)
    opening, rest = opening_and_rest(topic)
    page = urllib.parse.quote(file_title.replace(' ', '_'), safe=':') if file_title else None
    return {
        'id': str(topic['id']), 'slug': fact_slug(topic), 'date': topic['date'], 'category': topic.get('tier', ''),
        'label': LABELS.get(topic.get('tier', ''), (topic.get('tier') or 'Facts').title()),
        'headline': (topic.get('headline') or '').strip(), 'hook': (topic.get('hook') or '').strip(),
        'image': url, 'caption': caption, 'credit': credit or '',
        'cover': bool(url) and url == topic.get('image_url'),   # the fact's own cover photo, not one from further in
        'credit_url': f'https://commons.wikimedia.org/wiki/{page}' if page else None,
        'opening': opening, 'rest': rest,
        'subject': (topic.get('debug_image_query') or '').strip().lower(),   # several facts can be about one subject
    }


# ── HTML ─────────────────────────────────────────────────────────────────────

E = html.escape
FONT = '<link href="https://fonts.googleapis.com/css2?family=Montserrat:wght@500;600;700;800&family=Source+Serif+4:opsz,wght@8..60,400;8..60,600&display=swap" rel="stylesheet">'

CSS = """
*,*::before,*::after{margin:0;padding:0;box-sizing:border-box}
:root{--bg:#080c14;--panel:#0f1522;--line:rgba(122,138,160,.2);--t1:#f0f4ff;--t2:#b4c2d8;--t3:#7a8aa0;
--green:#188C67;--green-hi:#21a87d;--yellow:#FFD54A;--blue:#3d9aff}
html{-webkit-text-size-adjust:100%}
body{background:var(--bg);color:var(--t1);font-family:Montserrat,system-ui,sans-serif;line-height:1.6;min-height:100vh}
a{color:inherit}
.top{border-bottom:1px solid var(--line);background:var(--bg);position:sticky;top:0;z-index:5}
.top-in{max-width:760px;margin:0 auto;padding:10px 16px;display:flex;align-items:center;gap:10px}
.brand{display:flex;align-items:center;gap:9px;text-decoration:none;font-weight:800;font-size:1.05rem}
.brand img{width:32px;height:32px;border-radius:8px}
.brand small{font-weight:600;color:var(--t3);font-size:.78rem;margin-left:2px}
.top .app-btn{margin-left:auto;padding:8px 14px;font-size:.85rem}
.wrap{max-width:680px;margin:0 auto;padding:28px 16px 48px}
.meta{font-size:.8rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:var(--t3);margin-bottom:12px}
.meta .cat{color:var(--yellow)}
h1{overflow-wrap:anywhere;font-weight:800;font-size:clamp(1.7rem,6vw,2.5rem);line-height:1.12;letter-spacing:-.02em;margin-bottom:16px}
.lead{font-family:"Source Serif 4",Georgia,serif;font-size:1.25rem;line-height:1.55;color:var(--t1);margin-bottom:22px}
figure{margin:0 0 24px}
figure img{width:100%;height:auto;max-height:460px;object-fit:cover;border-radius:14px;background:var(--panel);display:block}
figcaption{font-size:.78rem;color:var(--t3);margin-top:8px;line-height:1.5}
figcaption a{color:var(--t3)}
.body p{font-family:"Source Serif 4",Georgia,serif;font-size:1.1rem;line-height:1.75;color:var(--t2);margin-bottom:18px}
.more{border:1px solid var(--line);background:var(--panel);border-radius:16px;padding:22px 20px;margin:30px 0}
.more h2{font-size:1.2rem;font-weight:800;margin-bottom:6px}
.more p{color:var(--t2);font-size:.95rem;margin-bottom:14px}
.toc{list-style:none;margin:0 0 18px;border-left:3px solid var(--green);padding-left:14px}
.toc li{font-family:"Source Serif 4",Georgia,serif;color:var(--t1);padding:3px 0}
.app-btn{display:inline-flex;align-items:center;gap:8px;background:var(--green);color:#fff;text-decoration:none;
font-weight:800;border-radius:999px;padding:13px 22px;font-size:1rem;border:0;cursor:pointer}
.app-btn:hover{background:var(--green-hi)}
.fine{font-size:.8rem;color:var(--t3);margin-top:10px}
.body h2{font-size:1.3rem;font-weight:800;line-height:1.3;letter-spacing:-.01em;margin:32px 0 12px}
.body blockquote{border-left:3px solid var(--yellow);padding-left:18px;margin:26px 0}
.body blockquote p{font-size:1.25rem;line-height:1.55;color:var(--t1);margin-bottom:6px}
.body cite{font-style:normal;font-size:.85rem;font-weight:600;color:var(--t3)}
.body .note{background:var(--panel);border-radius:14px;padding:16px 18px;margin:24px 0}
.body .note b{display:block;font-size:.75rem;letter-spacing:.06em;text-transform:uppercase;color:var(--yellow);margin-bottom:4px}
.body .note p{color:var(--t1);margin:0}
.body ul{margin:0 0 20px 20px}
.body li{font-family:"Source Serif 4",Georgia,serif;font-size:1.1rem;line-height:1.65;color:var(--t2);margin-bottom:8px}
.body li::marker{color:var(--green-hi)}
.fix{border-left:3px solid var(--yellow);background:var(--panel);border-radius:0 14px 14px 0;padding:14px 18px;margin:0 0 22px}
.fix b{font-size:.75rem;letter-spacing:.06em;text-transform:uppercase;color:var(--yellow)}
.fix p{font-size:.98rem;line-height:1.55;margin-top:6px}
.fix a{font-weight:700}
.crumbs{font-size:.85rem;font-weight:600;color:var(--t3);margin-bottom:14px}
.crumbs a,.meta a{text-decoration:none}
.crumbs a:hover,.meta a:hover{color:var(--t1)}
.cats{list-style:none;display:flex;flex-wrap:wrap;gap:8px;margin:0 0 8px}
.cats a{display:block;border:1px solid var(--line);background:var(--panel);border-radius:999px;padding:9px 14px;
text-decoration:none;font-weight:700;font-size:.88rem}
.cats a:hover{border-color:var(--green-hi)}
.cats small{color:var(--t3);font-weight:600;margin-left:6px}
.list p{font-family:"Source Serif 4",Georgia,serif;color:var(--t2);font-weight:400;margin-top:4px;line-height:1.5}
.all{display:inline-block;margin-top:12px;font-weight:700;color:var(--t2)}
.same h2,.list h2{font-size:.85rem;font-weight:800;letter-spacing:.06em;text-transform:uppercase;color:var(--t3);margin:34px 0 10px}
.same ul,.list ul{list-style:none}
.same li,.list li{border-top:1px solid var(--line)}
.same a,.list a{display:block;padding:12px 0;text-decoration:none;font-weight:700;line-height:1.35}
.same a span,.list a span{display:block;font-size:.72rem;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:var(--t3);margin-bottom:2px}
.same a:hover,.list a:hover{color:var(--yellow)}
.challenge{display:none;text-align:center;padding:12px 0 8px}
.challenge .tf{font-weight:800;color:var(--yellow);letter-spacing:.08em;text-transform:uppercase;font-size:.9rem;margin-bottom:14px}
.challenge .claim{font-family:"Source Serif 4",Georgia,serif;font-size:1.45rem;line-height:1.5;margin-bottom:26px}
.challenge .row{display:flex;gap:12px;justify-content:center}
.challenge button{font:inherit;font-weight:800;font-size:1.05rem;padding:14px 0;width:140px;border-radius:999px;cursor:pointer;
border:2px solid var(--t1);background:transparent;color:var(--t1)}
.challenge button:hover{background:rgba(255,255,255,.08)}
.challenge .by{font-size:.85rem;color:var(--t3);margin-top:20px}
.verdict{display:none;font-weight:800;font-size:1.1rem;color:var(--yellow);margin-bottom:10px}
body.ask .challenge{display:block}
body.ask #fact{display:none}
body.told .verdict{display:block}
footer{border-top:1px solid var(--line);padding:22px 16px 40px;text-align:center;font-size:.85rem;color:var(--t3)}
footer a{color:var(--t2);text-decoration:none;margin:0 8px;white-space:nowrap}
footer a:hover{color:var(--t1)}
.intro{color:var(--t2);margin-bottom:22px}
"""

SCRIPT = """
(function(){
  var q = new URLSearchParams(location.search);
  var challenge = q.has('challenge');
  var ref = (q.get('ref') || q.get('utm_source') || '').toLowerCase().replace(/[^a-z0-9_]/g, '').slice(0, 30);
  var ct = challenge ? 'challenge' : (ref || 'web');
  document.querySelectorAll('a[data-store]').forEach(function(a){
    a.href = 'https://apps.apple.com/app/apple-store/id%(app)s?pt=%(pt)s&ct=' + ct + '&mt=8';
  });
  if (!challenge || !document.getElementById('ask') || document.querySelector('.fix')) return;
  document.body.classList.add('ask');
  document.querySelectorAll('#ask button').forEach(function(b){
    b.addEventListener('click', function(){
      var right = b.getAttribute('data-guess') === 'true';
      document.getElementById('verdict').textContent = right ? 'You got it: it\\u2019s true.' : 'Surprise: it\\u2019s true.';
      document.body.classList.remove('ask');
      document.body.classList.add('told');
      window.scrollTo(0, 0);
    });
  });
})();
""" % {'app': APP_ID, 'pt': PROVIDER}


def head(title, description, canonical, image=None, kind='article', extra='', share_title=None, share_description=None):
    """share_title and share_description replace the title and description in link previews (Messages, Facebook) but
    not in search results."""
    tags = [
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f'<meta name="apple-itunes-app" content="app-id={APP_ID}">',
        f'<title>{E(title)}</title>',
        f'<meta name="description" content="{E(description)}">',
        f'<link rel="canonical" href="{E(canonical)}">',
        f'<meta property="og:type" content="{kind}">',
        '<meta property="og:site_name" content="Kurious">',
        f'<meta property="og:title" content="{E(share_title or title)}">',
        f'<meta property="og:description" content="{E(share_description or description)}">',
        f'<meta property="og:url" content="{E(canonical)}">',
        f'<meta name="twitter:card" content="{"summary_large_image" if image else "summary"}">',
        '<link rel="icon" type="image/png" href="/kurious/assets/kurious-icon-180.png">',
        '<link rel="apple-touch-icon" href="/kurious/assets/kurious-icon-180.png">',
        '<meta name="theme-color" content="#080c14">',
        '<meta name="referrer" content="strict-origin-when-cross-origin">',
    ]
    if image:
        tags.append(f'<meta property="og:image" content="{E(image)}">')
    return '\n'.join(tags) + '\n' + FONT + '\n<link rel="stylesheet" href="/kurious/assets/facts.css">\n' + extra


def top_bar():
    return ('<header class="top"><div class="top-in">'
            '<a class="brand" href="/kurious/facts/"><img src="/kurious/assets/kurious-icon-180.png" alt="" width="32" height="32">'
            'Kurious <small>by Galapptic</small></a>'
            f'<a class="app-btn" data-store href="{store_link("web")}">Get the app</a>'
            '</div></header>')


def footer():
    return ('<footer><a href="/kurious/facts/">All facts</a><a href="/app-kurious.html">About Kurious</a>'
            '<a href="/">Galapptic</a><a href="/kurious-privacy.html">Privacy</a></footer>')


def shorten(text, limit=160):
    return text if len(text) <= limit else text[:limit - 3].rsplit(' ', 1)[0] + '...'


def ld_script(data):
    return ('<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False).replace('</', '<\\/') +
            '</script>')


def breadcrumbs(*steps):
    """Google's breadcrumb data for (name, path) steps."""
    return ld_script({'@context': 'https://schema.org', '@type': 'BreadcrumbList', 'itemListElement': [
        {'@type': 'ListItem', 'position': i, 'name': name, 'item': SITE + path}
        for i, (name, path) in enumerate(steps, 1)]})


def end_box():
    """How every page ends."""
    return ('<aside class="more"><h2>Want another one tomorrow?</h2>'
            '<p>Kurious finds seven new facts like these every day and tells the story behind each one.</p>'
            f'<a class="app-btn" data-store href="{store_link("web")}">Get tomorrow&rsquo;s 7 facts in Kurious</a>'
            '<p class="fine">Free on the App Store for iPhone</p></aside>')


def article_html(sections):
    """The whole article. The first section's title is left out: it follows straight on from the hook."""
    out = ['<div class="body">']
    for i, (title, blocks) in enumerate(sections):
        if title and i:
            out.append(f'<h2>{E(title)}</h2>')
        for b in blocks:
            if b['type'] == 'p':
                out.append(''.join(f'<p>{E(x.strip())}</p>' for x in b['text'].split('\n') if x.strip()))
            elif b['type'] == 'quote':
                by = f'<cite>{E(b["by"])}</cite>' if b.get('by') else ''
                out.append(f'<blockquote><p>{E(b["text"].strip())}</p>{by}</blockquote>')
            elif b['type'] == 'fact':
                out.append(f'<div class="note"><b>Worth knowing</b><p>{E(b["text"].strip())}</p></div>')
            elif b['type'] == 'list':
                out.append('<ul>' + ''.join(f'<li>{E(str(x))}</li>' for x in b['items'] if x) + '</ul>')
    out.append('</div>')
    return ''.join(out)


def related(e, in_category, n=RELATED):
    """n other facts in the same category: the next older ones first (they don't change, so neither does this page),
    then the next newer ones. One per subject, and never this fact's own subject. in_category is newest first."""
    at = next((i for i, o in enumerate(in_category) if o['id'] == e['id']), None)
    if at is None:
        return []
    out, seen = [], {e.get('subject')}
    for o in in_category[at + 1:] + in_category[:at][::-1]:
        if len(out) >= n:
            break
        if o.get('subject') and o['subject'] in seen:
            continue
        seen.add(o.get('subject'))
        out.append(o)
    return out


def story_of(e):
    """What a fact is about, for finding the same story told again: '' when the backend gave no subject."""
    told = STORIES.get(e['id'][:8].lower())
    if told:
        return told
    plain = unicodedata.normalize('NFD', (e.get('subject') or '').lower())
    subject = ''.join(c for c in plain if not unicodedata.combining(c)).strip()
    return SAME_SUBJECT.get(subject, subject)


def main_pages(entries, full_days):
    """id -> the slug of the page search engines should show for it: the newest one with the same story that has its
    whole article on the web, if that is newer, else its own. entries are newest first."""
    main, newest = {}, {}
    for e in entries:
        story = story_of(e)
        main[e['id']] = newest.get(story, e['slug']) if story else e['slug']
        if story and story not in newest and e['date'] in full_days:
            newest[story] = e['slug']
    return main


def with_canonical(page, slug):
    return re.sub(r'<link rel="canonical" href="[^"]*">',
                  lambda _: f'<link rel="canonical" href="{SITE}{FACTS_PATH}/{slug}">', page, count=1)


def correction(e, by_id):
    """The note for a fact that a newer one corrects, or ''. by_id: the first 8 characters of an id -> the fact."""
    if e['id'][:8].lower() not in CORRECTIONS:
        return ''
    newer, text = CORRECTIONS[e['id'][:8].lower()]
    new = by_id.get(newer)
    link = (f'<p>Read the newer article: <a href="{FACTS_PATH}/{new["slug"]}">{E(new["headline"])}</a></p>') if new else ''
    return f'<aside class="fix"><b>Correction</b><p>{E(text)}</p>{link}</aside>'


def without_correction(topic):
    """The app shows a correction as the article's first section (kurious-backend sql/corrections_2026-12-13.sql); these
    pages have their own note for it, so here the article is the original one."""
    if str(topic.get('id'))[:8].lower() not in CORRECTIONS or topic.get('layer_1_title') != 'Correction':
        return topic
    layer = re.compile(r'layer_(\d)_(.+)')
    out = {k: v for k, v in topic.items() if not layer.fullmatch(k)}
    for k, v in topic.items():
        m = layer.fullmatch(k)
        if m and m[1] != '1':
            out[f'layer_{int(m[1]) - 1}_{m[2]}'] = v
    return out


def with_correction(page, note):
    page = re.sub(r'<aside class="fix">.*?</aside>\n', '', page, flags=re.S)
    return page.replace('</h1>\n', f'</h1>\n{note}\n', 1) if note else page


def moved_page(e):
    """What stays at a fact's old address once its headline, and so its address, has changed: it forwards people (with
    ?challenge=1 if it's there) and search engines to the new one."""
    path = f'{FACTS_PATH}/{e["slug"]}'
    go = f'<script>location.replace("{path}" + location.search)</script><meta http-equiv="refresh" content="0; url={path}">'
    return '\n'.join(['<!doctype html><html lang="en"><head>',
                      head(f'{e["headline"]} | Kurious', shorten(e['hook'] or e['headline']), SITE + path, e['image'], extra=go),
                      '</head><body><main class="wrap">', f'<p>This page has moved: <a href="{path}">{E(e["headline"])}</a></p>',
                      '</main></body></html>'])


def with_new_headline(page, old, new):
    """Another page's links to a fact whose headline changed."""
    return re.sub(f'<a href="{FACTS_PATH}/{re.escape(old["slug"])}">(<span>[^<]*</span>)?{re.escape(E(old["headline"]))}</a>',
                  lambda m: f'<a href="{FACTS_PATH}/{new["slug"]}">{m[1] or ""}{E(new["headline"])}</a>', page)


def fact_page(e, same_day, today, in_category=(), sections=None):
    """sections (article_sections) is given only for a fact old enough to be shown in full."""
    d = date.fromisoformat(e['date'])
    past = d < today
    url = f'{SITE}{FACTS_PATH}/{e["slug"]}'
    word, hub = hub_of(e['category'])[1], hub_path(e['category'])
    hook = e['hook'] or e['headline']
    description = shorten(f'Fun {word} fact: {hook}')
    ld = {'@context': 'https://schema.org', '@type': 'Article', 'headline': e['headline'][:110],
          'description': description, 'datePublished': e['date'], 'url': url, 'articleSection': e['label'],
          'publisher': {'@type': 'Organization', 'name': 'Galapptic', 'url': SITE}}
    if e['image']:
        ld['image'] = e['image']
    extra = ld_script(ld) + breadcrumbs(('Fun facts', f'{FACTS_PATH}/'), (f'{upper_first(word)} facts', hub),
                                        (e['headline'], f'{FACTS_PATH}/{e["slug"]}'))
    out = ['<!doctype html><html lang="en"><head>',
           # Link previews ask the question rather than give the answer: these links are mostly the app's challenges
           # (so the preview doesn't say "Fun ... fact:" either)
           head(f'{e["headline"]} \u2013 {upper_first(word)} fact | Kurious', description, url, e['image'], extra=extra,
                share_title='True or false?' if e['hook'] else None, share_description=shorten(hook)),
           '</head><body>', top_bar(), '<main class="wrap">']
    if e['hook']:
        out.append('<section class="challenge" id="ask" aria-label="True or false?">'
                   '<p class="tf">True or false?</p>'
                   f'<p class="claim">{E(e["hook"])}</p>'
                   '<div class="row"><button type="button" data-guess="true">True</button>'
                   '<button type="button" data-guess="false">False</button></div>'
                   '<p class="by">A friend challenged you with this fact from Kurious.</p></section>')
    out.append('<article id="fact">')
    out.append('<p class="verdict" id="verdict"></p>')
    out.append(f'<p class="meta"><a class="cat" href="{hub}">{E(e["label"])}</a> &middot; {E(nice_date(d))}</p>')
    out.append(f'<h1>{E(e["headline"])}</h1>')
    if e['hook']:
        out.append(f'<p class="lead">{E(e["hook"])}</p>')
    if e['image']:
        alt = e['caption'] or e['headline']
        cap = E(e['caption']) + ' ' if e['caption'] else ''
        credit = f'Photo: {E(e["credit"])}, via Wikimedia Commons' if e['credit'] else 'Photo: Wikimedia Commons'
        link = f'<a href="{E(e["credit_url"])}" rel="nofollow noopener" target="_blank">{credit}</a>' if e['credit_url'] else credit
        out.append(f'<figure><img src="{E(e["image"])}" alt="{E(alt)}" loading="eager" decoding="async">'
                   f'<figcaption>{cap}{link}</figcaption></figure>')
    if sections:
        out += [article_html(sections), end_box()]
    else:
        if past and e['opening']:
            out.append('<div class="body">' + ''.join(f'<p>{E(p)}</p>' for p in e['opening']) + '</div>')
        out.append('<aside class="more">')
        if past:
            out.append('<h2>Read the rest in Kurious</h2>')
            if e['rest']:
                out.append('<p>Still to come in this story:</p><ul class="toc">' +
                           ''.join(f'<li>{E(t)}</li>' for t in e['rest']) + '</ul>')
        else:
            out.append('<h2>Today&rsquo;s full story is in Kurious</h2>'
                       '<p>Kurious gives you seven new facts like this every day, each with the whole story behind it.</p>')
        out.append(f'<a class="app-btn" data-store href="{store_link("web")}">Get Kurious, free</a>'
                   '<p class="fine">7 new facts every day &middot; Free on the App Store for iPhone</p></aside>')
    more = related(e, list(in_category))
    out.append(f'<nav class="same"><h2>More {E(word)} facts</h2>')
    if more:
        out.append('<ul>' + ''.join(f'<li><a href="{FACTS_PATH}/{o["slug"]}">{E(o["headline"])}</a></li>' for o in more) +
                   '</ul>')
    out.append(f'<a class="all" href="{hub}">All {E(word)} facts &rarr;</a></nav>')
    others = [o for o in same_day if o['id'] != e['id']]
    if others:
        out.append(f'<nav class="same"><h2>More facts from {E(nice_date(d))}</h2><ul>' +
                   ''.join(f'<li><a href="{FACTS_PATH}/{o["slug"]}"><span>{E(o["label"])}</span>{E(o["headline"])}</a></li>'
                           for o in others) + '</ul></nav>')
    if not sections:
        out.append(end_box())
    out.append('</article></main>')
    out.append(footer())
    out.append('<script src="/kurious/assets/facts.js"></script></body></html>')
    return '\n'.join(out)


def hub_page(category, entries):
    """Every fact in a category, newest first."""
    _, word, intro = hub_of(category)
    url, n = f'{SITE}{hub_path(category)}', len(entries)
    title = f'Fun {word} facts'
    ld = ld_script({'@context': 'https://schema.org', '@type': 'CollectionPage', 'name': title, 'url': url,
                    'description': intro, 'isPartOf': {'@type': 'WebSite', 'name': 'Galapptic', 'url': SITE}})
    out = ['<!doctype html><html lang="en"><head>',
           head(f'{title}: {n} surprising, true stories | Kurious' if n > 1 else f'{title} | Kurious', shorten(intro), url,
                next((e['image'] for e in entries if e['image']), None), kind='website',
                extra=ld + breadcrumbs(('Fun facts', f'{FACTS_PATH}/'), (f'{upper_first(word)} facts', hub_path(category)))),
           '</head><body>', top_bar(), '<main class="wrap">',
           f'<p class="crumbs"><a href="{FACTS_PATH}/">All facts</a> &rsaquo; {E(LABELS.get(category, upper_first(word)))}</p>',
           f'<h1>{E(title)}</h1>', f'<p class="intro">{E(intro)}</p>',
           '<section class="list"><ul>']
    for e in entries:
        hook = f'<p>{E(e["hook"])}</p>' if e['hook'] else ''
        out.append(f'<li><a href="{FACTS_PATH}/{e["slug"]}"><span>{E(nice_date(date.fromisoformat(e["date"])))}</span>'
                   f'{E(e["headline"])}{hook}</a></li>')
    out += ['</ul></section>', end_box(), '</main>', footer(),
            '<script src="/kurious/assets/facts.js"></script></body></html>']
    return '\n'.join(out)


def index_page(entries, today):
    """The categories, then the latest 2 weeks. entries are newest first."""
    url = f'{SITE}{FACTS_PATH}/'
    desc = 'Surprising, true facts from Kurious, a new set of seven every day, with the story behind each one.'
    counts = {}
    for e in entries:
        counts[e['category']] = counts.get(e['category'], 0) + 1
    out = ['<!doctype html><html lang="en"><head>',
           head('Fun facts of the day | Kurious', desc, url, kind='website'),
           '</head><body>', top_bar(), '<main class="wrap">',
           '<h1>Fun facts of the day</h1>',
           '<p class="intro">Every day Kurious finds seven surprising, true facts and tells the story behind each one. '
           'Pick a subject, or start with the last two weeks.</p>',
           '<ul class="cats">' + ''.join(
               f'<li><a href="{hub_path(c)}">{E(LABELS.get(c, upper_first(hub_of(c)[1])))}<small>{counts[c]}</small></a></li>'
               for c in sorted(counts, key=lambda c: LABELS.get(c, c))) + '</ul>']
    since = (today - timedelta(days=LATEST_DAYS - 1)).isoformat()
    by_day = {}
    for e in entries:
        if e['date'] >= since:
            by_day.setdefault(e['date'], []).append(e)
    for day in sorted(by_day, reverse=True):
        out.append(f'<section class="list"><h2>{E(nice_date(date.fromisoformat(day)))}</h2><ul>' +
                   ''.join(f'<li><a href="{FACTS_PATH}/{e["slug"]}"><span>{E(e["label"])}</span>{E(e["headline"])}</a></li>'
                           for e in by_day[day]) + '</ul></section>')
    out += [end_box(), '</main>', footer(), '<script src="/kurious/assets/facts.js"></script></body></html>']
    return '\n'.join(out)


def sitemap(entries, today, full_days=None):
    """full_days: date -> the day its pages got the whole article, so search engines hear about the change."""
    urls = [(f'{SITE}{FACTS_PATH}/', today.isoformat())]
    newest = {}
    for e in entries:
        newest[e['category']] = max(newest.get(e['category'], ''), e['date'])
    urls += [(f'{SITE}{hub_path(c)}', newest[c]) for c in sorted(newest)]
    for e in entries:
        d = date.fromisoformat(e['date'])
        changed = (full_days or {}).get(e['date']) or min(d + timedelta(days=1), today).isoformat()
        urls.append((f'{SITE}{FACTS_PATH}/{e["slug"]}', changed))
    body = ''.join(f'<url><loc>{E(u)}</loc><lastmod>{m}</lastmod></url>' for u, m in urls)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</urlset>\n')


# ── the run ──────────────────────────────────────────────────────────────────

PUBLIC_KEYS = ('id', 'slug', 'date', 'category', 'label', 'headline', 'hook', 'image', 'cover', 'credit', 'credit_url')


def run(root, today, rebuild_all=False, fetch=day_topics, log=print, refetch=()):
    """Fetch the days that need it, write their pages, then the category pages, the list page, the sitemap, index.json
    (small: for the 404 redirect and the Friday Pinterest pins) and _state.json (for the next run; Jekyll leaves files
    starting with _ off the site). A day's pages get the whole article on the first run FULL_AFTER_DAYS later; if that
    day can't be fetched then, its pages stay as they are and the next run tries again. refetch: days (YYYY-MM-DD) to
    fetch again because a fact was edited in the backend."""
    facts = Path(root) / 'kurious' / 'facts'
    facts.mkdir(parents=True, exist_ok=True)
    assets = Path(root) / 'kurious' / 'assets'     # shared by every page, so a design change rewrites two files
    assets.mkdir(parents=True, exist_ok=True)
    (assets / 'facts.css').write_text(CSS.strip() + '\n', encoding='utf-8')
    (assets / 'facts.js').write_text(SCRIPT.strip() + '\n', encoding='utf-8')
    state_file = facts / '_state.json'
    state = json.loads(state_file.read_text(encoding='utf-8')) if state_file.exists() else {}
    days = state.get('days', {})                       # date -> ids, including days with none
    full_days = state.get('full_days', {})             # date -> the day its pages got the whole article
    entries = {e['id']: e for e in state.get('facts', [])}
    cutoff = today - timedelta(days=FULL_AFTER_DAYS)
    no_subject = {e['date'] for e in entries.values() if 'subject' not in e}      # kept since 2026-12-13

    all_days = [FIRST_DAY + timedelta(days=k) for k in range((today - FIRST_DAY).days + 1)]
    wanted = [d for d in all_days if d.isoformat() not in days or d >= today - timedelta(days=1)
              or d.isoformat() in no_subject or d.isoformat() in refetch
              or (d <= cutoff and days[d.isoformat()] and (rebuild_all or d.isoformat() not in full_days))]
    log(f'Fetching {len(wanted)} day(s), up to {today}')
    changed_days, articles, renamed = set(), {}, []
    for d in wanted:
        key = d.isoformat()
        try:
            topics = [without_correction(t) for t in fetch(d) if t.get('id') and t.get('headline') and t.get('date') == key]
        except Exception as ex:     # noqa: BLE001 (leave that day as it was; the next run tries again)
            log(f'  {key}: {ex}')
            continue
        old_ids = days.get(key, [])
        if old_ids and not topics and d < today - timedelta(days=1):
            log(f'  {key}: nothing came back for a day that had {len(old_ids)} facts; left as it was')
            continue
        new = [entry_for(t, entries.get(str(t['id']))) for t in topics]
        for gone in set(old_ids) - {e['id'] for e in new}:
            old = entries.pop(gone, None)
            if old:
                (facts / f'{old["slug"]}.html').unlink(missing_ok=True)
        for e in new:
            old = entries.get(e['id'])
            if old and old['slug'] != e['slug']:
                (facts / f'{old["slug"]}.html').write_text(moved_page(e), encoding='utf-8')
            if old and (old['slug'], old['headline']) != (e['slug'], e['headline']):
                renamed.append((old, e))
            entries[e['id']] = e
        days[key] = [e['id'] for e in new]
        changed_days.add(key)
        if d <= cutoff and topics:
            articles.update({str(t['id']): article_sections(t) for t in topics})
            full_days.setdefault(key, today.isoformat())
        if topics:
            log(f'  {key}: {len(topics)} fact(s)')

    ordered = sorted(entries.values(), key=lambda e: e['label'])
    ordered = sorted((e for e in ordered if e['date'] <= today.isoformat()), key=lambda e: e['date'], reverse=True)
    by_day = {}
    for e in sorted(ordered, key=lambda e: e['label']):
        by_day.setdefault(e['date'], []).append(e)
    by_category = {}
    for e in ordered:
        by_category.setdefault(e['category'], []).append(e)
    written = 0
    for e in ordered:
        page = facts / f'{e["slug"]}.html'
        if e['date'] in full_days and e['id'] not in articles and page.exists():
            continue                # it has the whole article already, and that isn't kept here to write it again
        if rebuild_all or e['date'] in changed_days or not page.exists():
            page.write_text(fact_page(e, by_day[e['date']], today, by_category[e['category']], articles.get(e['id'])),
                            encoding='utf-8')
            written += 1
    # The main page and the corrections change on older pages too, whose whole article isn't kept here: only those lines
    # are set
    main, moved = main_pages(ordered, full_days), 0
    by_id = {e['id'][:8].lower(): e for e in ordered}
    for e in ordered:
        page = facts / f'{e["slug"]}.html'
        was = page.read_text(encoding='utf-8')
        now = with_correction(with_canonical(was, main[e['id']]), correction(e, by_id))
        for old, new in renamed:
            now = with_new_headline(now, old, new)
        if now != was:
            page.write_text(now, encoding='utf-8')
            moved += 1
    for category, inside in by_category.items():
        hub = facts / hub_of(category)[0]
        hub.mkdir(exist_ok=True)
        (hub / 'index.html').write_text(hub_page(category, inside), encoding='utf-8')
    (facts / 'index.html').write_text(index_page(ordered, today), encoding='utf-8')
    (facts / 'sitemap.xml').write_text(sitemap([e for e in ordered if main[e['id']] == e['slug']], today, full_days),
                                        encoding='utf-8')
    state_file.write_text(json.dumps({
        'about': 'Kurious fact pages (tools/kurious_facts.py). Openings and section titles; never the full articles.',
        'days': dict(sorted(days.items())),
        'full_days': dict(sorted(full_days.items())),
        'facts': ordered,
    }, ensure_ascii=False, indent=0), encoding='utf-8')
    (facts / 'index.json').write_text(json.dumps({
        'updated': today.isoformat(),
        'facts': [{k: e[k] for k in PUBLIC_KEYS} for e in ordered],
    }, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    log(f'Wrote {written} page(s); {len(ordered)} facts in all; '
        f'{sum(main[e["id"]] != e["slug"] for e in ordered)} point to a newer page ({moved} page(s) updated)')
    return ordered


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--rebuild-all', action='store_true', help='rewrite every page (after a design change); the days '
                    'shown in full are fetched again, the others come from _state.json')
    ap.add_argument('--refetch', nargs='+', default=(), metavar='YYYY-MM-DD', help='fetch these days again (after '
                    'a fact was edited in the backend)')
    ap.add_argument('--today', help='YYYY-MM-DD (default: today in America/Chicago)')
    ap.add_argument('--root', default=str(Path(__file__).resolve().parent.parent))
    args = ap.parse_args(argv)
    today = date.fromisoformat(args.today) if args.today else chicago_today()
    run(args.root, today, rebuild_all=args.rebuild_all, refetch=args.refetch)


if __name__ == '__main__':
    sys.exit(main())
