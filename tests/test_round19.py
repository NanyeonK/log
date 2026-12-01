from unittest.mock import patch

import pytest

from test_round11 import p
from test_round17 import post
from test_round18 import tracked


def test_corrupt_untracked_academic_draft_does_not_block_log(tmp_path, capsys):
    academic = tmp_path/'academic'; academic.mkdir()
    log = tmp_path/'log'; log.mkdir()
    repo = tmp_path/'repo'; repo.mkdir()
    (academic/'draft.ulyz').write_bytes(b'partial')
    (log/'entry.md').write_text(post())
    assert p.scan('academic', academic) == {}
    desired = p.scan('log', log)
    assert [(op, dest) for op, dest, _ in p.plan('log', repo, desired, {})] == [
        ('write', 'src/content/posts/entry.md')
    ]
    assert '[error] draft.ulyz:' in capsys.readouterr().err


@pytest.mark.parametrize('name,raw', [('article.ulyz', b'partial'), ('article.md', b'\xff')])
def test_corrupt_tracked_academic_source_is_retained(tmp_path, capsys, name, raw):
    source = tmp_path/'source'; source.mkdir()
    repo = tmp_path/'repo'; repo.mkdir()
    old = tracked(repo, {name: 'content/blog/article/index.md'})
    (source/name).write_bytes(raw)
    desired = p.scan('academic', source, tracked=old)
    p.recover_academic(desired, repo)
    assert p.plan('academic', repo, desired, old) == []
    output = capsys.readouterr().err
    assert f'[error] {name}:' in output
    assert f'[warning] {name}:' in output


def test_unreadable_academic_markdown_is_skipped(tmp_path, capsys):
    source = tmp_path/'source'; source.mkdir()
    path = source/'draft.md'; path.write_text(post())
    with patch.object(type(path), 'read_text', side_effect=OSError('read failed')):
        assert p.scan('academic', source) == {}
    assert '[error] draft.md:' in capsys.readouterr().err


def test_corrupt_draft_does_not_block_live_journal_or_log_push(tmp_path, monkeypatch, capsys):
    import json
    import subprocess

    def git(*args, cwd=None):
        return subprocess.run(['git', *map(str, args)], cwd=cwd, check=True,
                              capture_output=True, text=True).stdout.strip()

    for key, value in {'GIT_AUTHOR_NAME': 'Test', 'GIT_AUTHOR_EMAIL': 'test@example.invalid',
                       'GIT_COMMITTER_NAME': 'Test', 'GIT_COMMITTER_EMAIL': 'test@example.invalid',
                       'BLOG_IMAGE_SINK': 'repo'}.items():
        monkeypatch.setenv(key, value)
    academic = tmp_path/'academic-source'; academic.mkdir()
    log = tmp_path/'log-source'; log.mkdir()
    (academic/'draft.ulyz').write_bytes(b'partial')
    (log/'entry.md').write_text(post())
    repos, remotes, commits = {}, {}, {}
    for kind in ('academic', 'log'):
        seed = tmp_path/(kind+'-seed'); seed.mkdir()
        if kind == 'log':
            (seed/'src').mkdir()
            (seed/'src/content.config.ts').write_text('collections = { posts }')
        else:
            (seed/'README').write_text('academic')
        git('init', '-b', 'main', cwd=seed)
        git('add', '.', cwd=seed)
        git('commit', '-m', 'seed', cwd=seed)
        commits[kind] = git('rev-parse', 'HEAD', cwd=seed)
        remotes[kind] = tmp_path/(kind+'.git')
        git('clone', '--bare', seed, remotes[kind])
        repos[kind] = tmp_path/(kind+'-checkout')
        git('clone', remotes[kind], repos[kind])
    state_dir = tmp_path/'state'; state_dir.mkdir()
    (state_dir/'pending.json').write_text(json.dumps({'kind': 'academic', 'commit': commits['academic'], 'state': {}}))
    monkeypatch.setattr(p, 'REPOS', repos)
    monkeypatch.setattr(p, 'SOURCES', {'academic': academic, 'log': log})
    monkeypatch.setattr(p, 'DEFAULT', state_dir)
    monkeypatch.setattr(p, 'build_log', lambda repo: None)
    monkeypatch.setattr(p.os.path, 'ismount', lambda path: True)
    monkeypatch.setattr('sys.argv', ['blog-publish'])
    p.main()
    assert not (state_dir/'pending.json').exists()
    assert 'title: "A"' in git('--git-dir', remotes['log'], 'show', 'main:src/content/posts/entry.md')
    assert '[error] draft.ulyz:' in capsys.readouterr().err
