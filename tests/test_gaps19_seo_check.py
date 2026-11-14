"""Per-page checks in tools/check_site_seo.py: _check on hand-written HTML.

Behaviour pins for the h1, canonical, description, social card, JSON-LD and
image checks. One PREMISE probe (a JSON null name) is a strict xfail: the empty
check runs on str(value), so null is read as the text 'None' and passes.
"""

import importlib.util
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TYPES = ('Person', 'WebSite', 'SoftwareApplication')
OK_LD = ('[{"@type":"Person","name":"Ada"},{"@type":"WebSite","name":"W"},'
         '{"@type":"SoftwareApplication","name":"S"}]')
SOCIAL = {
    'og:title': '<meta property="og:title" content="t">',
    'og:description': '<meta property="og:description" content="d">',
    'og:url': '<meta property="og:url" content="https://x.test/">',
    'og:image': '<meta property="og:image" content="https://x.test/i.png">',
    'twitter:card': '<meta name="twitter:card" content="summary">',
    'twitter:image': '<meta name="twitter:image" content="https://x.test/i.png">',
}
SOCIAL_MARKUP = ''.join(SOCIAL.values())


def _load():
    spec = importlib.util.spec_from_file_location(
        'check_site_seo', os.path.join(ROOT, 'tools', 'check_site_seo.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


seo = _load()


def _html(desc='a' * 60, social=SOCIAL_MARKUP, ld=OK_LD, body='<h1>Title</h1>',
          canon='<link rel="canonical" href="https://x.test/">'):
    head = '<meta name="description" content="%s">%s%s' % (desc, social, canon)
    if ld is not None:
        head += '<script type="application/ld+json">%s</script>' % ld
    return '<!doctype html><html><head>%s</head><body>%s</body></html>' % (head, body)


def _run(tmp_path, html, types=TYPES, images=True):
    page = tmp_path / 'page.html'
    page.write_text(html, encoding='utf-8')
    problems = []
    seo._check(str(page), str(tmp_path), types, problems, images)
    return problems


def test_clean_page_has_no_problems(tmp_path):
    assert _run(tmp_path, _html()) == []


def test_one_h1_exactly(tmp_path):
    assert _run(tmp_path, _html(body='<h1>A</h1>')) == []
    assert _run(tmp_path, _html(body='<h1>A</h1><h1 class="x">B</h1>')) == \
        ['page.html: 2 <h1> elements']


def test_canonical_absolute_and_present(tmp_path):
    assert _run(tmp_path, _html(canon='')) == ['page.html: no canonical link']
    assert _run(tmp_path, _html(canon='<link rel="canonical" href="http://x.test/">')) == \
        ['page.html: canonical is not absolute: http://x.test/']


@pytest.mark.parametrize('length, expected', [
    (49, 'page.html: description is 49 chars (<50, too thin to be a snippet)'),
    (50, None),
    (165, None),
    (166, 'page.html: description is 166 chars (>165, a search result truncates)'),
])
def test_description_length_boundaries(tmp_path, length, expected):
    problems = _run(tmp_path, _html(desc='a' * length))
    assert problems == ([expected] if expected else [])


@pytest.mark.parametrize('key', list(SOCIAL))
def test_each_social_key_reported(tmp_path, key):
    rest = ''.join(tag for k, tag in SOCIAL.items() if k != key)
    assert _run(tmp_path, _html(social=rest)) == ['page.html: no %s' % key]


def test_unparseable_jsonld_reported_and_checking_continues(tmp_path):
    problems = _run(tmp_path, _html(ld='{bad', body='<h1>A</h1><h1>B</h1>'))
    assert any(p.startswith('page.html: JSON-LD does not parse: ') for p in problems)
    assert 'page.html: 2 <h1> elements' in problems


def test_graph_list_and_missing_type(tmp_path):
    graph = ('{"@graph":[{"@type":"Person","name":"A"},'
             '{"@type":"WebSite","name":"W"},'
             '{"@type":"SoftwareApplication","name":"S"}]}')
    assert _run(tmp_path, _html(ld=graph)) == []
    assert _run(tmp_path, _html(), types=TYPES + ('TechArticle',)) == \
        ['page.html: JSON-LD is missing TechArticle']


@pytest.mark.parametrize('node', [
    '{"@type":"Person","name":""}',
    '{"@type":"Person","name":"   "}',
])
def test_empty_name_flagged(tmp_path, node):
    assert _run(tmp_path, _html(ld='[%s]' % node), types=('Person',)) == \
        ['page.html: JSON-LD Person has an empty name']


def test_empty_name_and_description_each_reported(tmp_path):
    ld = '[{"@type":"Person","name":"","description":"  "}]'
    assert _run(tmp_path, _html(ld=ld), types=('Person',)) == [
        'page.html: JSON-LD Person has an empty name',
        'page.html: JSON-LD Person has an empty description',
    ]


def test_img_alt_and_dimensions(tmp_path):
    assert _run(tmp_path, _html(body='<h1>A</h1><img src="/a.png">')) == \
        ['page.html: an <img> has no alt: <img src="/a.png">']

    flagged = '<img src="/img/a.png" alt="a" width="1" height="1">'
    assert _run(tmp_path, _html(body='<h1>A</h1>' + flagged)) == \
        ['page.html: an <img> has no loading: ' + flagged]

    assert _run(tmp_path, _html(
        body='<h1>A</h1><img class="graph-real" src="x.svg" alt="g" width="1" height="1" loading="lazy">')) == []

    assert _run(tmp_path, _html(
        body='<h1>A</h1><img class="graph-real" src="x.svg" alt="g" loading="lazy">')) == [
        'page.html: an <img> has no width: <img class="graph-real" src="x.svg" alt="g" loading="lazy">',
        'page.html: an <img> has no height: <img class="graph-real" src="x.svg" alt="g" loading="lazy">',
    ]

    assert _run(tmp_path, _html(body='<h1>A</h1><img src="/a.png">'), images=False) == []


@pytest.mark.xfail(strict=True, reason=(
    "PREMISE: tools/check_site_seo.py:93 tests str(node[key]).strip(); "
    "str(None) is 'None', so a JSON null name passes the empty check"))
def test_null_name_is_flagged(tmp_path):
    ld = '[{"@type":"Person","name":null}]'
    assert _run(tmp_path, _html(ld=ld), types=('Person',)) == \
        ['page.html: JSON-LD Person has an empty name']
