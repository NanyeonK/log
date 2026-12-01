import pytest

from test_round11 import p, sheet, FOOT, DIV


def tracked_pair(tmp_path, ext):
    good = (b'---\ntitle: A\ndate: "2026-12-01"\npublish: true\ntags: []\n---\nBody'
            if ext == 'md' else sheet('<p>Title</p>'+FOOT))
    snap = {f'a.{ext}': good, f'en/a.{ext}': good}
    posts = p.scan('log', tmp_path, {}, snap=snap)
    old = {}
    for key, (dest, content) in posts.items():
        target = tmp_path/dest
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        old[key] = {'path': dest, 'hash': p.digest(content)}
    return snap, old


def planned(tmp_path, snap, old):
    errors = {}
    desired = p.scan('log', tmp_path, errors, snap=snap, tracked=old)
    p.recover_pairs(desired, errors, old, tmp_path)
    return p.plan('log', tmp_path, desired, old), errors


def test_multiline_summary_does_not_withdraw(tmp_path):
    snap, old = tracked_pair(tmp_path, 'md')
    snap['a.md'] = b'---\ntitle: A\ndate: "2026-12-01"\npublish: true\ntags: []\nsummary: "line one\npublish: no\nline three"\n---\nBody'
    actions, errors = planned(tmp_path, snap, old)
    assert not errors
    assert [(action, dest) for action, dest, _ in actions] == [('write', 'src/content/posts/a.md')]


@pytest.mark.parametrize('value', ['no', '"FaLsE"', 'false'])
def test_parsed_withdrawal_after_embedded_delimiter(tmp_path, value):
    snap, old = tracked_pair(tmp_path, 'md')
    snap['a.md'] = f'---\ntitle: "A---B"\npublish: {value}\n---\n'.encode()
    actions, errors = planned(tmp_path, snap, old)
    assert not errors
    assert {dest for action, dest, _ in actions if action == 'remove'} == {v['path'] for v in old.values()}


def test_invalid_yaml_with_withdrawal_text_preserves_pair(tmp_path, capsys):
    snap, old = tracked_pair(tmp_path, 'md')
    snap['a.md'] = b'---\npublish: no\ntitle: [\n---\n'
    actions, errors = planned(tmp_path, snap, old)
    p.report_scan_errors(errors, old)
    assert not actions and 'a.md' in errors
    assert '[warning] a.md:' in capsys.readouterr().err


@pytest.mark.parametrize('field', ['rating: oops', 'cover: nope', 'year: nope', 'title: forbidden'])
@pytest.mark.parametrize('value', ['no', 'FaLsE'])
def test_sheet_withdrawal_precedes_other_footer_validation(tmp_path, field, value):
    snap, old = tracked_pair(tmp_path, 'ulyz')
    snap['a.ulyz'] = sheet(f'<p>Title</p>{DIV}<p>{field}</p><p>publish: {value}</p>')
    actions, errors = planned(tmp_path, snap, old)
    assert not errors
    assert {dest for action, dest, _ in actions if action == 'remove'} == {v['path'] for v in old.values()}
