"""Offline publisher transactions against local bare remotes."""
import importlib.machinery
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
loader = importlib.machinery.SourceFileLoader('e2e_publisher', str(ROOT/'tools/blog-publish'))
spec = importlib.util.spec_from_loader(loader.name, loader)
publisher = importlib.util.module_from_spec(spec); loader.exec_module(publisher)

def run(*args, cwd=None, env=None):
    return subprocess.run(args, cwd=cwd, env=env, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True).stdout

def test_offline_transactions():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp); vault = root/'vault'; academic = root/'academic-source'; vault.mkdir(); academic.mkdir()
        (vault/'_TEMPLATE-log.md').write_text('template')
        (vault/'en').mkdir(); (vault/'images/f').mkdir(parents=True)
        (vault/'images/f/a.jpg').write_bytes(b'one'); (vault/'images/f/b.jpg').write_bytes(b'two')
        text = '---\ntitle: Example\ndate: "2026-11-22"\npublish: true\ntags: []\n---\n![one][image-1]\n\n![two][image-2]\n\n[image-1]:\timages/f/a.jpg\n[image-2]:\timages/f/b.jpg\n'
        (vault/'a.md').write_text(text); (vault/'en/a.md').write_text(text.replace('Example', 'English'))
        env = os.environ.copy(); env.update(GIT_AUTHOR_NAME='Test', GIT_AUTHOR_EMAIL='test@example.invalid', GIT_COMMITTER_NAME='Test', GIT_COMMITTER_EMAIL='test@example.invalid', BLOG_IMAGE_SINK='repo')
        remotes = {}; repos = {}
        for kind in ('academic', 'log'):
            seed = root/(kind+'-seed'); seed.mkdir()
            if kind == 'log':
                for name in ('src', 'public', 'scripts', 'astro.config.mjs', 'package.json', 'package-lock.json', 'tsconfig.json'):
                    src = ROOT/name; dst = seed/name
                    if src.is_dir(): shutil.copytree(src, dst)
                    elif src.exists(): shutil.copy2(src, dst)
            else: (seed/'README').write_text('academic')
            run('git', 'init', '-b', 'main', cwd=seed, env=env); run('git', 'add', '.', cwd=seed, env=env); run('git', 'commit', '-m', 'seed', cwd=seed, env=env)
            bare = root/(kind+'.git'); run('git', 'clone', '--bare', str(seed), str(bare), env=env)
            checkout = root/(kind+'-checkout'); run('git', 'clone', str(bare), str(checkout), env=env)
            remotes[kind] = bare; repos[kind] = checkout
        built = {}
        def build(repo):
            (repo/'node_modules').symlink_to(ROOT/'node_modules', target_is_directory=True)
            build_env = dict(env, ASTRO_CACHE_DIR=str(repo/'.astro-cache'))
            run('npm', 'run', 'build', cwd=repo, env=build_env)
            built.clear()
            for html in (repo/'dist').rglob('*.html'): built[html.relative_to(repo/'dist').as_posix()] = html.read_text()
            for image in (repo/'dist/images').rglob('*') if (repo/'dist/images').exists() else []:
                if image.is_file(): built['image:' + image.relative_to(repo/'dist').as_posix()] = image.read_bytes()
        def invoke():
            with patch.object(publisher, 'REPOS', repos), patch.object(publisher, 'SOURCES', {'academic': academic, 'log': vault}), patch.object(publisher, 'DEFAULT', root/'state'), patch.object(publisher, 'build_log', build), patch.object(publisher.os.path, 'ismount', return_value=True), patch.dict(os.environ, env, clear=False), patch('sys.argv', ['blog-publish', '--source-log', str(vault), '--source-academic', str(academic)]): publisher.main()
        def tree():
            return run('git', '--git-dir', str(remotes['log']), 'ls-tree', '-r', '--name-only', 'main')
        invoke(); assert 'src/content/posts/a.md' in tree() and 'src/content/posts/en/a.md' in tree()
        (vault/'a.md').write_text(text.replace('Example', 'Archive failure still publishes'))
        env['BLOG_ARCHIVE_DIR'] = str(root/'archive')
        with patch.object(publisher, 'archive_posts', side_effect=OSError('archive unavailable')):
            invoke()
        assert b'Archive failure still publishes' in subprocess.check_output(['git', '--git-dir', str(remotes['log']), 'show', 'main:src/content/posts/a.md'])
        del env['BLOG_ARCHIVE_DIR']
        assert 'lang="ko"' in built['posts/a/index.html'] and 'lang="en"' in built['en/posts/a/index.html']
        for data, name in [(b'one', 'a.jpg'), (b'two', 'b.jpg')]:
            key = publisher.digest(data)[:12]+'-'+name
            for page in ('posts/a/index.html', 'en/posts/a/index.html'):
                assert '/log/images/f/'+key in built[page]
            assert built['image:images/f/'+key] == data
        (vault/'a.md').write_text(text.replace('publish: true', 'publish: false')); invoke()
        assert 'src/content/posts/a.md' not in tree() and 'src/content/posts/en/a.md' not in tree()
        assert 'posts/a/index.html' not in built and 'en/posts/a/index.html' not in built
        (vault/'a.md').write_text(text)
        state_before = (root/'state/state.json').read_bytes()
        head_before = run('git', '--git-dir', str(remotes['log']), 'rev-parse', 'main')
        hook = remotes['log']/'hooks/pre-receive'; hook.write_text('#!/bin/sh\nexit 1\n'); hook.chmod(0o755)
        try: invoke(); assert False, 'push should fail'
        except ValueError as exc: assert 'push rejected' in str(exc)
        assert 'src/content/posts/a.md' not in tree()
        assert (root/'state/state.json').read_bytes() == state_before
        assert run('git', '--git-dir', str(remotes['log']), 'rev-parse', 'main') == head_before
        hook.unlink(); invoke(); before = run('git', '--git-dir', str(remotes['log']), 'rev-parse', 'main')
        assert before != head_before
        assert 'src/content/posts/a.md' in tree() and 'src/content/posts/en/a.md' in tree()
        assert 'posts/a/index.html' in built and 'en/posts/a/index.html' in built
        (vault/'a.md').write_text('---\npublish: true\n'); invoke(); assert run('git', '--git-dir', str(remotes['log']), 'rev-parse', 'main') == before
        (vault/'a.md').write_text(text.replace('Example', 'Changed'))
        fake = root/'rclone'; bucket = root/'bucket'; calls = root/'calls'
        fake.write_text(r"""#!/usr/bin/env python3
import os, pathlib, shutil, sys
args = sys.argv[1:]; base = pathlib.Path(os.environ['FAKE_BUCKET'])
if args[0] == 'lsf':
    p = base / args[-1].split(':', 1)[1]
    if not p.exists(): sys.exit(3)
    print('\n'.join(x.name for x in p.iterdir()))
elif args[0] == 'copyto':
    p = base / args[-1].split(':', 1)[1]; p.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(args[-2], p)
    with open(os.environ['FAKE_CALLS'], 'a') as f: f.write('upload\n')
"""); fake.chmod(0o755)
        env.update(BLOG_IMAGE_SINK='r2', BLOG_IMAGE_REMOTE='r2:bucket/images', BLOG_IMAGE_PUBLIC_BASE='https://cdn.example/images', FAKE_BUCKET=str(bucket), FAKE_CALLS=str(calls), PATH=str(root)+os.pathsep+env['PATH'])
        invoke(); assert len(calls.read_text().splitlines()) == 2
        html = built['posts/a/index.html']
        for data, name in [(b'one', 'a.jpg'), (b'two', 'b.jpg')]:
            key = publisher.digest(data)[:12]+'-'+name
            assert 'https://cdn.example/images/f/'+key in html
            assert 'https://cdn.example/images/f/'+key in built['en/posts/a/index.html']
            assert (bucket/'bucket/images/f'/key).read_bytes() == data
        invoke(); assert len(calls.read_text().splitlines()) == 2
