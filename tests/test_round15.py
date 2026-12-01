from pathlib import Path
from unittest.mock import patch
import os
import pytest

from test_round11 import p, sheet, FOOT, DIV


@pytest.mark.parametrize('bad', [sheet('<p>Title</p><p>Body</p>'), sheet('<p>Title</p>'+FOOT+'<p>extra</p>'), sheet('<p>Title</p>'+DIV+'<p>publish: </p>'), b'bad archive'])
def test_invalid_published_sheet_preserves_pair(tmp_path, bad):
    good = sheet('<p>Title</p>'+FOOT)
    snap = {'a.ulyz': good, 'en/a.ulyz': good}
    old_posts = p.scan('log', tmp_path, {}, snap=snap)
    old = {}
    for key, (dest, content) in old_posts.items():
        target = tmp_path/dest; target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(content)
        old[key] = {'path': dest, 'hash': p.digest(content)}
    errors = {}
    desired = p.scan('log', tmp_path, errors, snap={**snap, 'a.ulyz': bad}, tracked=old)
    p.recover_pairs(desired, errors, old, tmp_path)
    assert p.plan('log', tmp_path, desired, old) == []
    assert 'a.ulyz' in errors


@pytest.mark.parametrize('value', ['false', 'FaLsE', 'no', 'NO'])
@pytest.mark.parametrize('ext', ['md', 'ulyz'])
def test_explicit_withdrawal(value, ext, tmp_path):
    raw = (f'---\npublish: {value}\n---\n'.encode() if ext == 'md' else sheet('<p>Title</p>'+DIV+f'<p>publish: {value}</p>'))
    errors = {}
    desired = p.scan('log', tmp_path, errors, snap={f'a.{ext}': raw}, tracked={f'a.{ext}': {}})
    assert not desired and not errors


def test_academic_mass_removal_guard(tmp_path):
    log = tmp_path/'log'; log.mkdir()
    academic = tmp_path/'academic'; academic.mkdir()
    state = {'log': {}, 'academic': {'a.md': {}, 'b.md': {}}}
    with pytest.raises(ValueError, match='academic'):
        p.guard_removals({'log': log, 'academic': academic}, state, False, {'log': {}} , academic_desired={})
    p.guard_removals({'log': log, 'academic': academic}, state, True, {'log': {}}, academic_desired={})


@pytest.mark.parametrize('remote,has_rclone', [('', True), ('r2:bucket/images', False)])
def test_r2_dry_run_precondition(tmp_path, monkeypatch, capsys, remote, has_rclone):
    log = tmp_path/'log'; log.mkdir(); academic = tmp_path/'academic'; academic.mkdir()
    image = log/'images/f/a.png'; image.parent.mkdir(parents=True); image.write_bytes(b'x')
    (log/'a.md').write_text('---\ntitle: A\ndate: "2026-12-01"\npublish: true\ntags: []\n---\n![a](images/f/a.png)')
    monkeypatch.setattr(p, 'REPOS', {'log': tmp_path, 'academic': tmp_path})
    monkeypatch.setattr(p, 'DEFAULT', tmp_path/'state')
    monkeypatch.setenv('BLOG_IMAGE_SINK', 'r2'); monkeypatch.setenv('BLOG_IMAGE_PUBLIC_BASE', 'https://cdn.example/images')
    monkeypatch.setenv('BLOG_IMAGE_REMOTE', remote)
    monkeypatch.setattr(p.shutil, 'which', lambda name: '/bin/rclone' if has_rclone else None)
    monkeypatch.setattr('sys.argv', ['blog-publish', '--dry-run', '--source-log', str(log), '--source-academic', str(academic)])
    with pytest.raises(ValueError, match='r2 images require named BLOG_IMAGE_REMOTE and rclone'):
        p.main()
    assert '[error] r2 images require named BLOG_IMAGE_REMOTE and rclone' in capsys.readouterr().err

@pytest.mark.parametrize('key,bad', [
    ('a.md', b'---\ntitle: A\npublish:\n---\n'),
    ('a.md', b'---\ntitle: [\n---\n'),
    ('en/a.md', b'plain text'),
    ('en/a.ulyz', sheet('<p>Title</p>'+FOOT+'<p>extra</p>')),
])
def test_invalid_markdown_or_english_preserves_published_pair(tmp_path, key, bad, capsys):
    good = b'---\ntitle: A\ndate: "2026-12-01"\npublish: true\ntags: []\n---\nBody'
    snap = {'a.md': good, 'en/a.md': good}
    if key.endswith('.ulyz'):
        snap['en/a.ulyz'] = sheet('<p>Title</p>'+FOOT); del snap['en/a.md']
    previous = p.scan('log', tmp_path, {}, snap=snap)
    old = {}
    for name, (dest, content) in previous.items():
        target = tmp_path/dest; target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(content)
        old[name] = {'path': dest, 'hash': p.digest(content)}
    errors = {}; desired = p.scan('log', tmp_path, errors, snap={**snap, key: bad}, tracked=old)
    p.report_scan_errors(errors, old)
    assert '[warning]' in capsys.readouterr().err
    p.recover_pairs(desired, errors, old, tmp_path)
    assert p.plan('log', tmp_path, desired, old) == []
    assert key in errors


def test_academic_threshold_and_partial_removal(tmp_path):
    sources = {'log': tmp_path, 'academic': tmp_path}
    old = {f'{i}.md': {'path': f'content/blog/{i}/index.md'} for i in range(4)}
    state = {'log': {}, 'academic': old}
    one_left = {'0.md': ('content/blog/0/index.md', b'')}
    with pytest.raises(ValueError, match='academic'):
        p.guard_removals(sources, state, False, {'log': {}}, one_left)
    two_left = {str(i): (f'content/blog/{i}/index.md', b'') for i in range(2)}
    p.guard_removals(sources, state, False, {'log': {}}, two_left)


def test_missing_images_do_not_require_r2_configuration():
    with patch.object(p.shutil, 'which', return_value=None):
        p.image_precondition({}, 'r2', '')
