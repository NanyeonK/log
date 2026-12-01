from pathlib import Path
import json

from test_round11 import p, sheet, FOOT


def test_archive_owned_updates_withdrawals_and_unmanaged(tmp_path, capsys):
    source = tmp_path/'source'; source.mkdir()
    root = tmp_path/'archive'; root.mkdir()
    (root/'blocked.md').write_text('private')
    def post(slug, body):
        return (f'src/content/posts/{slug}.md', ('---\ntitle: T\n---\n'+body).encode())
    posts = {'a.ulyz': post('a', '![x](images/a/old.png)'), 'blocked.ulyz': post('blocked', 'public')}
    p.archive_posts(root, source, posts, {'a/old.png': b'old'})
    assert (root/'blocked.md').read_text() == 'private'
    assert 'warning' in capsys.readouterr().err.lower()
    manifest = json.loads((root/'.blog-archive-manifest.json').read_text())
    assert 'a.md' in manifest['files'] and 'blocked.md' not in manifest['files']
    (root/'a.md').write_text('changed outside publisher')
    p.archive_posts(root, source, {'a.ulyz': post('a', '![x](images/a/old.png)')}, {'a/old.png': b'changed'})
    assert (root/'a.md').read_text() == 'changed outside publisher'
    assert 'a.md' in capsys.readouterr().err
    assert 'a.md' not in json.loads((root/'.blog-archive-manifest.json').read_text())['files']
    assert (root/'images/a/old.png').read_bytes() == b'changed'
    p.archive_posts(root, source, {'a.ulyz': post('a', '![x](images/a/new.png)')}, {'a/new.png': b'new'})
    assert (root/'a.md').read_text() == 'changed outside publisher'
    assert not (root/'images/a/old.png').exists()
    assert (root/'images/a/new.png').read_bytes() == b'new'
    p.archive_posts(root, source, {}, {})
    assert (root/'a.md').read_text() == 'changed outside publisher' and not (root/'images/a/new.png').exists()
    assert (root/'blocked.md').read_text() == 'private'


def test_archive_changed_file_not_deleted(tmp_path, capsys):
    source = tmp_path/'source'; source.mkdir()
    root = tmp_path/'archive'; root.mkdir()
    post = ('src/content/posts/a.md', b'---\ntitle: T\n---\nbody')
    p.archive_posts(root, source, {'a.ulyz': post}, {})
    (root/'a.md').write_text('private')
    p.archive_posts(root, source, {}, {})
    assert (root/'a.md').read_text() == 'private'
    assert 'a.md' in capsys.readouterr().err
    assert 'a.md' not in json.loads((root/'.blog-archive-manifest.json').read_text())['files']


def test_archive_symlinks_never_followed(tmp_path, capsys):
    source = tmp_path/'source'; source.mkdir()
    root = tmp_path/'archive'; root.mkdir()
    outside = tmp_path/'outside'; outside.mkdir()
    victim = outside/'victim'; victim.write_text('private')
    (root/'.blog-archive-manifest.json.tmp').symlink_to(victim)
    (root/'a.md').symlink_to(victim)
    (root/'images').symlink_to(outside, target_is_directory=True)
    post = ('src/content/posts/a.md', b'---\ntitle: T\n---\n![x](images/x.png)')
    p.archive_posts(root, source, {'a.ulyz': post}, {'x.png': b'image'})
    assert victim.read_text() == 'private'
    assert not (outside/'x.png').exists()
    assert 'a.md' in capsys.readouterr().err
    assert (root/'.blog-archive-manifest.json').is_file()


def test_korean_collision_retains_entire_old_pair(tmp_path):
    raw = sheet('<p>T</p>'+FOOT)
    original = {'a.ulyz': raw, 'en/a.ulyz': raw}
    errors = {}; posts = p.scan('log', tmp_path, errors, snap=original)
    old = {}
    for key, (dest, data) in posts.items():
        path = tmp_path/dest; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(data)
        old[key] = {'path': dest, 'hash': p.digest(data)}
    errors = {}; desired = p.scan('log', tmp_path, errors, snap={**original, '2026-12-01-a.ulyz': raw})
    p.recover_pairs(desired, errors, old, tmp_path)
    assert set(desired) == set(original)
    assert p.plan('log', tmp_path, desired, old) == []


def test_bilingual_sheets_keep_distinct_images(tmp_path):
    ident = 'a'*32
    img = '<p><element kind="image"><attribute identifier="image">'+ident+'</attribute></element></p>'
    def make(data): return sheet('<p>T</p>'+img+FOOT, [('photo.'+ident+'.png', data)])
    errors, images = {}, {}
    posts = p.scan('log', tmp_path, errors, images, {'a.ulyz': make(b'ko'), 'en/a.ulyz': make(b'en')})
    assert not errors and set(images.values()) == {b'ko', b'en'}
    prepared = p.prepare_images(posts, images)
    for key, data in [('a.ulyz', b'ko'), ('en/a.ulyz', b'en')]:
        image = next(name for name, payload in prepared.items() if payload == data)
        assert ('images/'+image).encode() in posts[key][1]
