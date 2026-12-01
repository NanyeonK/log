import pytest

from test_round11 import p


def post(title='A', publish='publish: true\n'):
    return f'---\ntitle: {title}\ndate: "2026-12-01"\n{publish}tags: []\n---\nBody'


def setup_posts(tmp_path):
    source = tmp_path/'source'; source.mkdir()
    repo = tmp_path/'repo'; repo.mkdir()
    for name in ('a.md', 'b.md'):
        (source/name).write_text(post())
    posts = p.scan('academic', source)
    old = {}
    for name, (dest, content) in posts.items():
        target = repo/dest; target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(content)
        old[name] = {'path': dest, 'hash': p.digest(content)}
    return source, repo, old


@pytest.mark.parametrize('bad', [post(publish=''), post(publish='publish: maybe\n'), post(title=''), '---\npublish: no\ntitle: [\n---\n', 'plain text'])
def test_invalid_tracked_academic_preserved(tmp_path, capsys, bad):
    source, repo, old = setup_posts(tmp_path)
    (source/'a.md').write_text(bad)
    desired = p.scan('academic', source, tracked=old)
    assert desired['a.md'][0] == old['a.md']['path']
    p.guard_removals({'log': tmp_path}, {'log': {}, 'academic': old}, False, {'log': {}}, desired)
    p.recover_academic(desired, repo)
    assert p.plan('academic', repo, desired, old) == []
    assert '[warning] a.md:' in capsys.readouterr().err


def test_academic_title_change_keeps_destination(tmp_path):
    source, repo, old = setup_posts(tmp_path)
    old['a.md']['path'] = 'content/blog/legacy/index.md'
    legacy = repo/old['a.md']['path']; legacy.parent.mkdir(parents=True); legacy.write_bytes((repo/'content/blog/a/index.md').read_bytes())
    (source/'a.md').write_text(post(title='Updated'))
    desired = p.scan('academic', source, tracked=old)
    changes = p.plan('academic', repo, desired, old)
    assert [(op, dest) for op, dest, _ in changes] == [('write', old['a.md']['path'])]
    assert b'Updated' in changes[0][2]


@pytest.mark.parametrize('value', ['false', 'no', '"FaLsE"', '"NO"'])
def test_explicit_academic_withdrawal(tmp_path, value):
    source, repo, old = setup_posts(tmp_path)
    (source/'a.md').write_text(f'---\npublish: {value}\n---\n')
    desired = p.scan('academic', source, tracked=old)
    assert [(op, dest) for op, dest, _ in p.plan('academic', repo, desired, old)] == [('remove', old['a.md']['path'])]


def test_unpublished_academic_stays_unpublished(tmp_path):
    (tmp_path/'a.md').write_text(post(publish=''))
    assert p.scan('academic', tmp_path, tracked={}) == {}


def test_absent_academic_withdraws(tmp_path):
    source, repo, old = setup_posts(tmp_path)
    (source/'a.md').unlink()
    desired = p.scan('academic', source, tracked=old)
    assert [(op, dest) for op, dest, _ in p.plan('academic', repo, desired, old)] == [('remove', old['a.md']['path'])]


def test_missing_tracked_destination_stops_recovery(tmp_path):
    source, repo, old = setup_posts(tmp_path)
    (source/'a.md').write_text(post(publish=''))
    (repo/old['a.md']['path']).unlink()
    desired = p.scan('academic', source, tracked=old)
    with pytest.raises(ValueError, match='tracked academic destination missing'):
        p.recover_academic(desired, repo)
