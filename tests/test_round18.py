from pathlib import Path

import pytest

from test_round11 import p, sheet, FOOT
from test_round17 import post


def tracked(repo, paths):
    result = {}
    for key, dest in paths.items():
        content = f'published {key}'.encode()
        target = repo/dest
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        result[key] = {'path': dest, 'hash': p.digest(content)}
    return result


def test_log_title_edit_preserves_both_languages(tmp_path, capsys):
    repo = tmp_path/'repo'; repo.mkdir()
    old = tracked(repo, {'!.md': 'src/content/posts/a.md', 'en/!.md': 'src/content/posts/en/a.md'})
    snap = {'!.md': post(title='Updated').encode(), 'en/!.md': post(title='Translation').encode()}
    errors = {}
    desired = p.scan('log', tmp_path, errors, snap=snap, tracked=old)
    p.report_scan_errors(errors, old)
    p.recover_pairs(desired, errors, old, repo)
    assert p.plan('log', repo, desired, old) == []
    assert all('file name has no usable slug; rename the file' in str(errors[k]) for k in snap)
    assert capsys.readouterr().err.count('[warning]') == 2


def test_academic_punctuation_title_preserves_tracked_bytes(tmp_path, capsys):
    repo = tmp_path/'repo'; repo.mkdir()
    source = tmp_path/'source'; source.mkdir()
    old = tracked(repo, {'!.md': 'content/blog/a/index.md'})
    (source/'!.md').write_text(post(title='!!!'))
    desired = p.scan('academic', source, tracked=old)
    p.recover_academic(desired, repo)
    assert p.plan('academic', repo, desired, old) == []
    assert '[warning] !.md: file name has no usable slug; rename the file' in capsys.readouterr().err


def test_pending_state_scan_does_not_block_reconciliation(tmp_path, capsys):
    repo = tmp_path/'repo'; repo.mkdir()
    source = tmp_path/'source'; source.mkdir()
    (source/'!.md').write_text(post(title='B'))
    (source/'b.md').write_text(post(title='B'))
    initial = p.scan('academic', source, tracked={})
    assert set(initial) == {'b.md'}
    assert '[error] !.md: file name has no usable slug; rename the file' in capsys.readouterr().err
    old = tracked(repo, {'!.md': 'content/blog/a/index.md'})
    desired = p.scan('academic', source, tracked=old)
    p.recover_academic(desired, repo)
    assert [(op, dest) for op, dest, _ in p.plan('academic', repo, desired, old)] == [('write', 'content/blog/b/index.md')]
    assert '[warning] !.md:' in capsys.readouterr().err


@pytest.mark.parametrize('kind', ['academic', 'log'])
@pytest.mark.parametrize('ext', ['md', 'ulyz'])
def test_empty_slug_rejected_per_file_and_tracked_preserved(tmp_path, capsys, kind, ext):
    source = tmp_path/'source'; source.mkdir()
    repo = tmp_path/'repo'; repo.mkdir()
    key = f'2026-12-01-!!!.{ext}'
    raw = post().encode() if ext == 'md' else sheet('<p>Title</p>'+FOOT)
    (source/key).write_bytes(raw)
    dest = 'content/blog/old/index.md' if kind == 'academic' else 'src/content/posts/old.md'
    old = tracked(repo, {key: dest})
    errors = {}
    desired = p.scan(kind, source, errors, tracked=old)
    if kind == 'academic':
        p.recover_academic(desired, repo)
    else:
        p.report_scan_errors(errors, old)
        p.recover_pairs(desired, errors, old, repo)
    assert p.plan(kind, repo, desired, old) == []
    assert f'[warning] {key}: file name has no usable slug; rename the file' in capsys.readouterr().err
    errors = {}
    desired = p.scan(kind, source, errors, tracked={})
    if kind == 'log': p.report_scan_errors(errors, {})
    assert desired == {}
    assert f'[error] {key}: file name has no usable slug; rename the file' in capsys.readouterr().err


@pytest.mark.parametrize('kind', ['academic', 'log'])
def test_multiple_empty_slugs_report_individual_names(tmp_path, capsys, kind):
    for name in ('?.md', '!.md'):
        (tmp_path/name).write_text(post())
    errors = {}
    assert p.scan(kind, tmp_path, errors) == {}
    if kind == 'log': p.report_scan_errors(errors, {})
    output = capsys.readouterr().err
    for name in ('?.md', '!.md'):
        assert f'[error] {name}: file name has no usable slug; rename the file' in output


def test_academic_ulysses_valid_filename_publishes(tmp_path):
    (tmp_path/'article.ulyz').write_bytes(sheet('<p>Title</p><p>Body</p>'+FOOT))
    desired = p.scan('academic', tmp_path)
    assert desired['article.ulyz'][0] == 'content/blog/article/index.md'
