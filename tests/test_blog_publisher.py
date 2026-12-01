#!/usr/bin/env python3
import importlib.machinery
import importlib.util
import io
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
loader = importlib.machinery.SourceFileLoader('blog_publish', str(ROOT / 'tools/blog-publish'))
spec = importlib.util.spec_from_loader(loader.name, loader)
publisher = importlib.util.module_from_spec(spec)
loader.exec_module(publisher)

def git(*args, cwd):
    return subprocess.run(['git', *args], cwd=cwd, text=True, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout

def note(path, extra='', body='Body'):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('---\ntitle: Example\ndate: "2026-11-22"\npublish: true\ntags: [] # template comment\n' + extra + '---\n' + body + '\n', encoding='utf-8')

class PublisherRegression(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.source = self.root/'source'
        self.source.mkdir()
    def tearDown(self): self.tmp.cleanup()
    def scan(self):
        errors, images = {}, {}
        posts = publisher.scan('log', self.source, errors, images)
        return posts, errors, images
    def test_pair_and_images(self):
        path = self.source/'images/2026-11-22-hello/01.jpg'
        path.parent.mkdir(parents=True); path.write_bytes(b'image')
        name = '2026-11-22-Hello.md'
        note(self.source/name, 'cover: images/2026-11-22-hello/01.jpg\n', '![alt](images/2026-11-22-hello/01.jpg)')
        note(self.source/'en'/name)
        posts, errors, images = self.scan()
        self.assertFalse(errors)
        self.assertEqual(posts[name][0], 'src/content/posts/hello.md')
        self.assertEqual(posts['en/'+name][0], 'src/content/posts/en/hello.md')
        self.assertIn(b'![alt](images/2026-11-22-hello/01.jpg)', posts[name][1])
        self.assertEqual(len(images), 1)
    def test_english_requires_published_korean(self):
        note(self.source/'en/a.md')
        posts, errors, _ = self.scan()
        self.assertFalse(posts); self.assertFalse(errors)
        note(self.source/'a.md'); (self.source/'a.md').write_text((self.source/'a.md').read_text().replace('publish: true', 'publish: false'))
        self.assertFalse(self.scan()[0])
    def test_bad_posts_are_isolated(self):
        note(self.source/'ok.md')
        cases = {'missing': ('', '![a](images/f/a.jpg)', 'missing'), 'escape': ('', '![a](images/../a.jpg)', 'invalid image'), 'wiki': ('', '![[image.jpg]]', 'wiki-style'), 'rating': ('rating: 6\n', 'Body', 'rating'), 'unknown': ('category: test\n', 'Body', 'unknown key: category')}
        for name, (extra, body, _) in cases.items(): note(self.source/(name+'.md'), extra, body)
        image = self.source/'images/f/a.jpg'; image.parent.mkdir(parents=True); (self.root/'outside.jpg').write_bytes(b'outside'); image.symlink_to(self.root/'outside.jpg')
        note(self.source/'symlink.md', '', '![a](images/f/a.jpg)')
        posts, errors, _ = self.scan()
        self.assertIn('ok.md', posts)
        for name, (_, _, message) in cases.items(): self.assertIn(message, errors[name+'.md'])
        self.assertIn('symlinked', errors['symlink.md'])
    def test_dry_run_plan_sizes(self):
        image = self.source/'images/f/a.jpg'; image.parent.mkdir(parents=True); image.write_bytes(b'12345')
        note(self.source/'a.md', '', '![a](images/f/a.jpg)')
        note(self.source/'en/a.md')
        academic = self.root/'academic'; academic.mkdir()
        repo = self.root/'site'; repo.mkdir()
        state = self.root/'state'
        with patch.object(publisher, 'REPOS', {'academic': repo, 'log': repo}), patch.object(publisher, 'DEFAULT', state), patch.object(publisher.shutil, 'which', return_value='/mock/rclone'), patch('sys.argv', ['blog-publish', '--dry-run', '--source-log', str(self.source), '--source-academic', str(academic)]), patch.dict(os.environ, {'BLOG_IMAGE_SINK':'r2', 'BLOG_IMAGE_PUBLIC_BASE':'https://images.example', 'BLOG_IMAGE_REMOTE':'r2:bucket/images'}, clear=False), redirect_stdout(io.StringIO()) as output:
            publisher.main()
        text = output.getvalue()
        for value in ('log ko: add', 'log en: add', '5994471abb01-a.jpg (5 bytes)', 'total: up to 5 bytes (keys already present remotely are skipped)'): self.assertIn(value, text)
    def test_repo_transfer_and_hash(self):
        repo = self.root/'repo'; repo.mkdir(); git('init', cwd=repo)
        image = self.source/'images/f/a.jpg'; image.parent.mkdir(parents=True); image.write_bytes(b'abc')
        publisher.transfer_images({'f/a.jpg': image.read_bytes()}, 'repo', repo)
        self.assertEqual((repo/'public/images/f/a.jpg').read_bytes(), b'abc')
        self.assertFalse(publisher.image_plan({'f/a.jpg': image.read_bytes()}, {'f/a.jpg': publisher.digest(b'abc')}))
    def test_r2_fake_rclone(self):
        binary = self.root/'rclone'; calls = self.root/'calls'
        binary.write_text('#!/bin/sh\nprintf "%s\\n" "$@" > "$CALLS"\n'); binary.chmod(0o755)
        image = self.source/'a.jpg'; image.write_bytes(b'a')
        with patch.dict(os.environ, {'PATH': str(self.root)+os.pathsep+os.environ['PATH'], 'CALLS': str(calls)}):
            publisher.transfer_images({'f/a.jpg': image.read_bytes()}, 'r2', self.root, 'r2:bucket/images')
        self.assertEqual(calls.read_text().splitlines()[0], 'copyto')
        self.assertEqual(calls.read_text().splitlines()[-1], 'r2:bucket/images/f/a.jpg')
    def test_unmanaged_refused(self):
        note(self.source/'a.md'); desired = self.scan()[0]
        dest, content = desired['a.md']; target = self.root/dest
        target.parent.mkdir(parents=True); target.write_bytes(content)
        with self.assertRaisesRegex(ValueError, 'unmanaged'): publisher.plan('log', self.root, desired, {})

    def test_rejected_and_ambiguous_push_journal(self):
        journal = self.root/'pending.json'
        journal.write_text('{}')
        rejected = subprocess.CompletedProcess([], 1, '! refs/heads/main [rejected] denied', '')
        with patch.object(publisher.subprocess, 'run', return_value=rejected):
            with self.assertRaisesRegex(ValueError, 'push rejected'): publisher.push_commit(self.root, journal)
        self.assertFalse(journal.exists())
        journal.write_text('{}')
        ambiguous = subprocess.CompletedProcess([], 1, '', 'connection lost')
        with patch.object(publisher.subprocess, 'run', return_value=ambiguous):
            with self.assertRaisesRegex(ValueError, 'outcome unknown'): publisher.push_commit(self.root, journal)
        self.assertTrue(journal.exists())

if __name__ == '__main__': unittest.main()

class ReviewRegression(PublisherRegression):
    def test_withdraw_published_pair(self):
        note(self.source/'a.md'); note(self.source/'en/a.md')
        desired, _, _ = self.scan(); old = {}
        for key, (dest, data) in desired.items():
            target = self.root/dest; target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(data)
            old[key] = {'path': dest, 'hash': publisher.digest(data)}
        (self.source/'a.md').write_text((self.source/'a.md').read_text().replace('publish: true', 'publish: false'))
        desired, errors, _ = self.scan()
        self.assertFalse(errors)
        self.assertEqual(len(publisher.plan('log', self.root, desired, old)), 2)

    def test_collision_and_symlinked_ancestors(self):
        note(self.source/'A!.md'); note(self.source/'A?.md')
        posts, errors, _ = self.scan()
        self.assertFalse(posts); self.assertIn('A!.md', errors); self.assertIn('A?.md', errors)
        outside = self.root/'outside'; outside.mkdir()
        parent = self.root/'src/content/posts'; parent.mkdir(parents=True); (parent/'en').symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, 'symlink'):
            publisher.plan('log', self.root, {'en/a': ('src/content/posts/en/a.md', b'x')}, {})
        (self.source/'en').symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, 'symlinked source en'): self.scan()

    def test_snapshot_and_html_rejection(self):
        image = self.source/'images/f/a.jpg'; image.parent.mkdir(parents=True); image.write_bytes(b'original')
        note(self.source/'a.md', '', '![a](images/f/a.jpg)')
        _, _, images = self.scan(); image.write_bytes(b'changed')
        self.assertEqual(images['f/a.jpg'], b'original')
        note(self.source/'bad.md', '', '<img src="images/f/a.jpg">')
        self.assertIn('raw HTML', self.scan()[1]['bad.md'])

    def test_remote_ownership(self):
        binary = self.root/'rclone'
        binary.write_text('#!/bin/sh\n[ "$1" = lsf ] || exit 9\nif [ "$MISSING" = 1 ]; then exit 3; fi\nprintf "%s" "$LISTING"\n')
        binary.chmod(0o755)
        images = {'f/123456789abc-a.jpg': b'content'}
        with patch.dict(os.environ, {'PATH': str(self.root)+os.pathsep+os.environ['PATH'], 'MISSING':'1'}):
            self.assertEqual(publisher.remote_image_plan(images, {}, 'r:bucket'), images)
        with patch.dict(os.environ, {'PATH': str(self.root)+os.pathsep+os.environ['PATH'], 'MISSING':'0', 'LISTING':''}):
            self.assertEqual(publisher.remote_image_plan(images, {}, 'r:bucket'), images)
        with patch.dict(os.environ, {'PATH': str(self.root)+os.pathsep+os.environ['PATH'], 'MISSING':'0', 'LISTING':'123456789abc-a.jpg\n'}):
            self.assertEqual(publisher.remote_image_plan(images, {}, 'r:bucket'), {})

    def test_push_failure_retry_local_bare(self):
        bare = self.root/'origin.git'; work = self.root/'work'; work.mkdir()
        git('init', '--bare', '--initial-branch=main', str(bare), cwd=self.root)
        git('init', '--initial-branch=main', cwd=work)
        git('config', 'user.name', 'Test', cwd=work); git('config', 'user.email', 'test@example.invalid', cwd=work)
        git('remote', 'add', 'origin', str(bare), cwd=work)
        (work/'post').write_text('content'); git('add', 'post', cwd=work); git('commit', '-m', 'test', cwd=work)
        journal = self.root/'pending.json'; journal.write_text('{}')
        def build_then_push(build):
            build(); publisher.push_commit(work, journal)
        with self.assertRaisesRegex(ValueError, 'failed build'):
            build_then_push(lambda: (_ for _ in ()).throw(ValueError('failed build')))
        result = subprocess.run(['git', '--git-dir', str(bare), 'rev-parse', '--verify', 'refs/heads/main'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.assertNotEqual(result.returncode, 0)
        build_then_push(lambda: None)
        self.assertEqual(git('rev-parse', 'HEAD', cwd=work).strip(), subprocess.check_output(['git', '--git-dir', str(bare), 'rev-parse', 'refs/heads/main'], text=True).strip())

class SecondReviewRegression(PublisherRegression):
    def test_content_addressed_urls_and_source_unchanged(self):
        image = self.source/'images/f/a-b.jpg'; image.parent.mkdir(parents=True); image.write_bytes(b'abc')
        body = '![x](images/f/a-b.jpg)\n\n![y](images/f/a-b.jpg)'
        note(self.source/'a.md', 'cover: images/f/a-b.jpg\n', body)
        note(self.source/'en/a.md', '', body)
        before = (self.source/'a.md').read_bytes()
        posts, errors, images = self.scan(); self.assertFalse(errors)
        keys = publisher.prepare_images(posts, images, 'https://cdn.example/base')
        self.assertEqual(list(keys), ['f/ba7816bf8f01-a-b.jpg'])
        for _, content in posts.values():
            self.assertIn(b'https://cdn.example/base/f/ba7816bf8f01-a-b.jpg', content)
            self.assertNotIn(b'](images/', content)
        self.assertEqual(before, (self.source/'a.md').read_bytes())
        for base in ('https://user:pass@host', 'https://host/?secret=x', 'https://host/#x', 'http://host'):
            with self.assertRaises(ValueError): publisher.prepare_images({}, images, base)

    def test_pair_errors_and_withdrawal(self):
        note(self.source/'a.md'); note(self.source/'en/a.md')
        posts, _, _ = self.scan(); old = {}
        for key, (dest, data) in posts.items():
            target = self.root/dest; target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(data)
            old[key] = {'path':dest, 'hash':publisher.digest(data)}
        (self.source/'a.md').write_text('---\nbad: [\n---\n')
        desired, errors, _ = self.scan(); publisher.recover_pairs(desired, errors, old, self.root)
        self.assertEqual(publisher.plan('log', self.root, desired, old), [])
        (self.source/'a.md').write_text('---\npublish: false\n---\n')
        (self.source/'en/a.md').write_text('---\nbad: [\n---\n')
        desired, errors, _ = self.scan(); publisher.recover_pairs(desired, errors, old, self.root)
        self.assertEqual(len(publisher.plan('log', self.root, desired, old)), 2)
        (self.source/'a.md').write_text('---\npublish: true\n')
        desired, errors, _ = self.scan(); publisher.recover_pairs(desired, errors, old, self.root)
        self.assertEqual(publisher.plan('log', self.root, desired, old), [])

    def test_site_image_base_allowlist(self):
        for base, valid in [('/log/images', True), ('https://cdn.test/images', True), ('relative/path', False), ('http://cdn.test/images', False), ('https://user@cdn.test/', False), ('/images?token=x', False), ('https://cdn.test/#fragment', False)]:
            env = dict(os.environ, PUBLIC_IMAGE_BASE=base)
            result = subprocess.run(['node', '--input-type=module', '-e', "import './astro.config.mjs'"], cwd=ROOT, env=env, capture_output=True, text=True)
            self.assertEqual(result.returncode == 0, valid, base)
            if not valid: self.assertIn('Invalid PUBLIC_IMAGE_BASE', result.stderr)

    def test_source_guards(self):
        old = {f'{n}.md': {} for n in range(3)}
        with self.assertRaisesRegex(ValueError, 'sentinel'): publisher.guard_absent(self.source, old, False)
        (self.source/'_TEMPLATE-log.md').write_text('template')
        with self.assertRaisesRegex(ValueError, 'more than 2'): publisher.guard_absent(self.source, old, False)
        publisher.guard_absent(self.source, old, True)
        publisher.guard_absent(self.source, {'en/a.md': {}}, True)
        with patch.object(Path, 'iterdir', side_effect=PermissionError('denied')):
            with self.assertRaises(PermissionError): publisher.guard_absent(self.source, old, True)
        with patch('sys.argv', ['blog-publish', '--dry-run']), patch.object(publisher.os.path, 'ismount', return_value=False):
            with self.assertRaisesRegex(ValueError, 'NAS'): publisher.main()

    def test_academic_golden_old_converter(self):
        old_path = Path('/home/nanyeon99/bin/blog-publish')
        if not old_path.exists(): self.skipTest('installed old publisher unavailable')
        loader = importlib.machinery.SourceFileLoader('old_blog_publish', str(old_path))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        old = importlib.util.module_from_spec(spec); loader.exec_module(old)
        old.JSYAML = publisher.JSYAML
        fixtures = {'none.md': 'plain text', 'false.md': '---\npublish: false\n---\nBody',
                    'wiki.md': '---\ntitle: Example\ndate: "2026-11-22"\npublish: true\ntags: []\n---\n[[target|Label]] and ![[figure]]',
                    'A!.md': '---\ntitle: A\ndate: "2026-11-22"\npublish: true\ntags: []\n---\nFirst',
                    'A?.md': '---\ntitle: A\ndate: "2026-11-22"\npublish: true\ntags: []\n---\nSecond'}
        fixtures['crlf.md'] = '---\r\ntitle: Example\r\ndate: "2026-11-22"\r\npublish: true\r\ntags: []\r\n---\r\nfirst\r\nsecond\r\n'
        for name, content in fixtures.items():
            (self.source/name).write_bytes(content.encode())
        with patch.object(old, 'SOURCES', {'academic': self.source, 'log': self.source}), patch.object(old, 'REPOS', {'academic': self.root, 'log': self.root}), patch.object(publisher, 'SOURCES', {'academic': self.source, 'log': self.source}), patch.object(publisher, 'REPOS', {'academic': self.root, 'log': self.root}):
            with self.assertRaisesRegex(ValueError, 'published slug collision'): old.scan('academic', self.source)
            with self.assertRaisesRegex(ValueError, 'published slug collision'): publisher.scan('academic', self.source)
            (self.source/'A?.md').unlink()
            expected = old.scan('academic', self.source)
            actual = publisher.scan('academic', self.source)
            self.assertEqual(actual, expected)
            self.assertEqual(publisher.plan('academic', self.root, actual, {}), old.plan('academic', self.root, expected, {}))
            alias = self.root/'academic-alias'; alias.symlink_to(self.source, target_is_directory=True)
            self.assertEqual(publisher.scan('academic', alias), old.scan('academic', alias))
            with patch('os.scandir', side_effect=PermissionError('private?token=secret')):
                self.assertEqual(publisher.scan('academic', self.source), old.scan('academic', self.source))
                self.assertEqual(publisher.scan('academic', self.source), {})

    def test_normalized_tags_and_collisions(self):
        note(self.source/'a.md', '', 'Body')
        p = self.source/'a.md'; p.write_text(p.read_text().replace('tags: []', 'tags: ["e\\u0301"]'))
        posts, errors, _ = self.scan(); self.assertFalse(errors); self.assertIn('é'.encode(), posts['a.md'][1])
        p.write_text(p.read_text().replace('["e\\u0301"]', '["e\\u0301", "é"]'))
        posts, errors, _ = self.scan(); self.assertFalse(errors); self.assertIn('tags: ["é"]'.encode(), posts['a.md'][1])

    def test_html_code_and_redaction(self):
        note(self.source/'a.md', '', '```html\n<img>\n```\n\n`<iframe>`')
        self.assertFalse(self.scan()[1])
        for tag in ('img', 'image', 'svg', 'picture', 'source', 'object', 'embed', 'iframe'):
            note(self.source/'a.md', '', '<'+tag+'>')
            self.assertIn('raw HTML', self.scan()[1]['a.md'])
        note(self.source/'a.md', '', '![x](https://user:password@example.test/a?token=secret)')
        error = self.scan()[1]['a.md']
        for secret in ('password', 'token', 'secret', 'user'): self.assertNotIn(secret, error)
        self.assertEqual(publisher.safe_diagnostic(ValueError('x?token=secret')), 'validation error')

class SnapshotRules(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.source = self.root/'source'; self.source.mkdir()
        note(self.source/'a.md'); note(self.source/'en/a.md')
        desired, errors, _ = self.scan(); self.assertFalse(errors)
        self.old = {}
        for key, (dest, content) in desired.items():
            target = self.root/dest; target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(content)
            self.old[key] = {'path': dest, 'hash': publisher.digest(content)}
    def tearDown(self): self.tmp.cleanup()
    def scan(self):
        errors, images = {}, {}
        posts = publisher.scan('log', self.source, errors, images)
        return posts, errors, images
    def changes(self):
        desired, errors, _ = self.scan(); publisher.recover_pairs(desired, errors, self.old, self.root)
        return publisher.plan('log', self.root, desired, self.old)
    def test_korean_true_publishes_update(self):
        note(self.source/'a.md', '', 'Updated')
        self.assertEqual([x[0] for x in self.changes()], ['write'])
    def test_korean_false_withdraws_pair(self):
        (self.source/'a.md').write_text('---\npublish: false\ntitle: [bad]\n---\n<img>')
        self.assertEqual([x[0] for x in self.changes()], ['remove', 'remove'])
    def test_korean_absent_withdraws_pair(self):
        (self.source/'a.md').unlink()
        self.assertEqual([x[0] for x in self.changes()], ['remove', 'remove'])
    def test_korean_error_preserves_pair(self):
        (self.source/'a.md').write_text('---\npublish: "false"\n---\n')
        self.assertEqual(self.changes(), [])
    def test_english_error_preserves_pair(self):
        note(self.source/'a.md', '', 'Updated')
        (self.source/'en/a.md').write_text('---\npublish: true\n')
        self.assertEqual(self.changes(), [])
    def test_english_false_withdraws_english(self):
        (self.source/'en/a.md').write_text('---\npublish: false\ntitle: [bad]\n---\n<img>')
        self.assertEqual([(x[0], x[1]) for x in self.changes()], [('remove', 'src/content/posts/en/a.md')])
    def test_english_absent_withdraws_english(self):
        (self.source/'en/a.md').unlink()
        self.assertEqual([(x[0], x[1]) for x in self.changes()], [('remove', 'src/content/posts/en/a.md')])
    def test_parser_rejections_and_comments(self):
        image = self.source/'images/f/a.jpg'; image.parent.mkdir(parents=True); image.write_bytes(b'a')
        for body, expected in [('[a]: images/f/a.jpg', 'definition'),
                               ('Text[^a]\n\n[^a]: ![x](images/f/a.jpg)', 'footnote'),
                               ('![x](images/f/a.jpg "title")', 'title'),
                               ('![x](images/f/a?secret.jpg)', 'invalid image'),
                               ('<svg>', 'raw HTML')]:
            note(self.source/'a.md', '', body)
            self.assertIn(expected, self.scan()[1]['a.md'])
        note(self.source/'a.md', '', '<!-- comment -->')
        self.assertIn('raw HTML', self.scan()[1]['a.md'])
    def test_full_reference_images_and_rewrites(self):
        image = self.source/'images/f/a.jpg'; image.parent.mkdir(parents=True); image.write_bytes(b'a')
        body = '![one][Image-1] and ![two][image-1]\n\n![inline](images/f/a.jpg)\n\n[image-1]:\timages/f/a.jpg'
        for base in (None, 'https://cdn.example/images'):
            note(self.source/'a.md', '', body)
            posts, errors, images = self.scan(); self.assertFalse(errors)
            publisher.prepare_images(posts, images, base)
            content = posts['a.md'][1].decode()
            url = (base or 'images') + '/f/ca978112ca1b-a.jpg'
            self.assertIn('[image-1]:\t' + url, content)
            self.assertIn('![inline](' + url + ')', content)
            self.assertEqual(content.count(url), 2)
    def test_reference_image_rejections(self):
        image = self.source/'images/f/a.jpg'; image.parent.mkdir(parents=True); image.write_bytes(b'a')
        cases = ('![x][a]\n\n[a]: images/f/a.jpg\n\n[A]: images/f/a.jpg',
                 '![x][missing]', '![x][]\n\n[x]: images/f/a.jpg',
                 '![x]\n\n[x]: images/f/a.jpg', '![x][]', '![x]',
                 '![x][a]\n\n[a]: images/f/a.jpg "title"',
                 '![x][a]\n\n[a]: https://example.com/a.jpg',
                 '![x][a]\n\n[a]: images/../a.jpg',
                 '![x][a]\n\n[a]: <images/f/a.jpg>',
                 'Text[^a]\n\n[^a]: ![x][b]\n\n[b]: images/f/a.jpg')
        for body in cases:
            with self.subTest(body=body):
                note(self.source/'a.md', '', body)
                self.assertTrue(self.scan()[1])
        note(self.source/'a.md', '', '[link][a]\n\n[a]: https://example.com')
        self.assertFalse(self.scan()[1])

    def test_review_seven_image_rejections(self):
        image = self.source/'images/f/a.jpg'; image.parent.mkdir(parents=True); image.write_bytes(b'a')
        cases = ('![*x*][missing]', '![first\nsecond][missing]',
                 '![<b>x</b>][image-1]\n\n[image-1]: images/f/a.jpg',
                 '![<b>x</b>](images/f/a.jpg)',
                 '![x][a] [open][a]\n\n[a]: images/f/a.jpg',
                 'Text ![x\\] literal only', 'Text ![ literal prose')
        for body in cases:
            with self.subTest(body=body):
                with self.assertRaises(ValueError):
                    publisher.image_refs(self.source/'a.md', self.source, ({}, body))
        shared = '![x][a] [open][A]\n\n[a]: images/f/a.jpg'
        self.assertEqual(publisher.markdown(shared, {'images/f/a.jpg': 'images/f/new.jpg'})['body'], shared)

    def test_image_markers_in_code_and_escaped_text(self):
        body = r'\![literal] and `![code]`' + '\n\n```\n![code]\n```'
        self.assertEqual(publisher.image_refs(self.source/'a.md', self.source, ({}, body)), {})
        with self.assertRaises(ValueError):
            publisher.image_refs(self.source/'a.md', self.source, ({}, r'\\![literal]'))

    def test_reference_rewrite_spaces_crlf_no_final_newline(self):
        body = '![x][a]\r\n\r\n[a]:   images/f/a.jpg'
        self.assertEqual(publisher.image_refs(self.source/'a.md', self.source, ({}, body), {'images/f/a.jpg': b'a'}), {'f/a.jpg': b'a'})
        for base in (None, 'https://cdn.example/images'):
            with self.subTest(base=base):
                posts = {'a.md': ('a.md', ('---\ntitle: "t"\n---\n' + body).encode())}
                publisher.prepare_images(posts, {'f/a.jpg': b'a'}, base)
                url = (base or 'images') + '/f/ca978112ca1b-a.jpg'
                self.assertTrue(posts['a.md'][1].endswith(('![x][a]\r\n\r\n[a]:   ' + url).encode()))
    def test_literal_image_allowlist_and_wiki_text(self):
        image = self.source/'images/폴더/a.jpg'; image.parent.mkdir(parents=True); image.write_bytes(b'a')
        for body in ('![x](<images/폴더/a.jpg>)', '![x](images/폴더/a(b).jpg)', '![x](images/폴더/a%20b.jpg)'):
            note(self.source/'a.md', '', body)
            self.assertTrue(self.scan()[1], body)
        note(self.source/'a.md', '', '![x](images/폴더/a.jpg)\n\n`![[code]]`\n\n```\n![[code]]\n```')
        self.assertFalse(self.scan()[1])
        note(self.source/'a.md', '', '![[actual]]')
        self.assertIn('wiki-style', self.scan()[1]['a.md'])

    def test_html_nodes_and_unknown_key_sanitization(self):
        for body in ('<div>hello</div>', 'text <b>hello</b>', '<!-- one --><!-- two -->', '<!-- a single comment -->', '<!--><img src="/sample.png"><!-- -->'):
            note(self.source/'a.md', '', body)
            self.assertIn('raw HTML', self.scan()[1]['a.md'])
        note(self.source/'a.md', '"https://user:password@example.test/a?secret=token": x\n')
        error = self.scan()[1]['a.md']
        for forbidden in (':', '/', '?', '=', 'password@example'):
            self.assertNotIn(forbidden, error.removeprefix('unknown key: '))
        self.assertLessEqual(len(error.removeprefix('unknown key: ')), 40)

    def test_first_line_trim_validation_and_rewrite(self):
        image = self.source/'images/f/a.jpg'; image.parent.mkdir(parents=True); image.write_bytes(b'a')
        note(self.source/'a.md', '', '    ![x](images/f/a.jpg)   ')
        posts, errors, images = self.scan(); self.assertFalse(errors)
        self.assertEqual(images, {'f/a.jpg': b'a'})
        publisher.prepare_images(posts, images)
        self.assertTrue(posts['a.md'][1].endswith(b'![x](images/f/ca978112ca1b-a.jpg)'))
        note(self.source/'a.md', '', '    ![x](/sample.png)')
        self.assertIn('invalid image', self.scan()[1]['a.md'])
        note(self.source/'a.md', '', '    <b>sample</b>')
        self.assertIn('raw HTML', self.scan()[1]['a.md'])

    def test_diagnostic_labels_and_exception_classes(self):
        self.assertEqual(publisher.file_label('en/name?token=secret.md'), 'name')
        self.assertEqual(publisher.file_label('a\n#secret'), 'a')
        self.assertEqual(len(publisher.file_label('x' * 100)), 80)
        for exc in (ValueError('x?token=secret'), OSError('private'), RuntimeError('private')):
            self.assertNotIn('private', publisher.safe_diagnostic(exc))
            self.assertNotIn('secret', publisher.safe_diagnostic(exc))

    def test_dry_and_live_diagnostics_do_not_expose_vault_values(self):
        academic = self.root/'academic'; academic.mkdir()
        repo = self.root/'repo'; repo.mkdir()
        note(self.source/'review?token=FILESECRET.md')
        path = self.source/'review?token=FILESECRET.md'
        path.write_text(path.read_text().replace('2026-11-22', 'x?t=DATESECRET'))
        sources = {'academic': academic, 'log': self.source}
        original = publisher.cmd
        for dry in (True, False):
            output = io.StringIO()
            with patch.object(publisher, 'SOURCES', sources), patch.object(publisher, 'REPOS', {'academic': repo, 'log': repo}), patch.object(publisher, 'DEFAULT', self.root/'state'), patch.object(publisher.os.path, 'ismount', return_value=True), patch('sys.argv', ['blog-publish'] + (['--dry-run'] if dry else [])), patch.object(publisher, 'cmd', wraps=publisher.cmd) as command, redirect_stdout(output), redirect_stderr(output):
                if not dry:
                    command.side_effect = lambda *args, **kwargs: original(*args, **kwargs) if args[0] == 'node' else (_ for _ in ()).throw(ValueError('CLONESECRET'))
                    with self.assertRaises(ValueError): publisher.main()
                else:
                    publisher.main()
            self.assertIn('[error] review: validation error', output.getvalue())
            for secret in ('FILESECRET', 'DATESECRET', 'CLONESECRET'): self.assertNotIn(secret, output.getvalue())

    def test_academic_absence_does_not_trigger_log_guard(self):
        state = {'academic': {f'{n}.md': {} for n in range(4)}, 'log': {}}
        publisher.guard_removals({'log': self.source}, state, False, {'log': publisher.snapshot(self.source, 'log')})

    def test_repo_immutable_images(self):
        desired = {'a.md': ('src/content/posts/a.md', b'---\ncover: "images/f/a.jpg"\npublish: true\n---\n![x](images/f/a.jpg)')}
        images = publisher.prepare_images(desired, {'f/a.jpg': b'first'})
        name = next(iter(images))
        self.assertIn(('images/'+name).encode(), desired['a.md'][1])
        repo = self.root/'repo'; repo.mkdir(); git('init', cwd=repo)
        publisher.transfer_images(images, 'repo', repo)
        with self.assertRaisesRegex(ValueError, 'overwrite'):
            publisher.repo_image_plan({name: b'different'}, {}, repo)
        self.assertEqual((repo/'public/images'/name).read_bytes(), b'first')

    def test_snapshot_removals_use_same_listing(self):
        snap = publisher.snapshot(self.source, 'log')
        old = {f'{n}.md': {} for n in range(3)}
        for name in old: note(self.source/name)
        with self.assertRaisesRegex(ValueError, 'sentinel'): publisher.guard_absent(self.source, old, False, snap=snap)
    def test_tag_collision_rejects_all(self):
        for name, tag in [('a.md', 'é'), ('b.md', 'é'), ('c.md', 'e\u0301')]:
            note(self.source/name); path = self.source/name; path.write_text(path.read_text().replace('tags: []', f'tags: ["{tag}"]'))
        posts, errors, _ = self.scan()
        self.assertFalse(errors)
        for name in ('a.md', 'b.md', 'c.md'): self.assertIn(name, posts)

class UlyssesIntegrationTests(PublisherRegression):
    def sheet(self, name, published=True):
        import zipfile
        path = self.source/name
        path.parent.mkdir(parents=True, exist_ok=True)
        footer = '<p><tags><tag kind="divider">----</tag></tags></p><p>publish: 2026-12-01</p><p>tags: test</p>' if published else ''
        with zipfile.ZipFile(path, 'w') as z:
            z.writestr('sheet.ulysses/Content.xml', '<sheet><string><p>Title</p><p>Body</p>'+footer+'</string></sheet>')
        return path

    def test_ulyz_pair_with_md_and_withdrawal(self):
        self.sheet('a.ulyz'); note(self.source/'en/a.md')
        posts, errors, _ = self.scan()
        self.assertFalse(errors); self.assertEqual(set(posts), {'a.ulyz', 'en/a.md'})
        self.sheet('a.ulyz', False)
        self.assertFalse(self.scan()[0])

    def test_clash_names_both(self):
        self.sheet('a.ulyz'); note(self.source/'a.md')
        posts, errors, _ = self.scan()
        self.assertFalse(posts)
        self.assertIn('a.md', str(errors['a.ulyz']))
        self.assertIn('a.ulyz', str(errors['a.ulyz']))

    def test_archive_copy_and_refuse_source(self):
        self.sheet('a.ulyz')
        posts, errors, images = self.scan(); self.assertFalse(errors)
        publisher.archive_posts(self.root/'archive', self.source, posts, images)
        self.assertIn('Body', (self.root/'archive/a.md').read_text())
        with self.assertRaisesRegex(ValueError, 'inside source'):
            publisher.archive_posts(self.source/'archive', self.source, posts, images)

    def test_ulyz_dry_run(self):
        self.sheet('a.ulyz'); self.sheet('skipped.ulyz', False)
        academic = self.root/'academic'; academic.mkdir()
        repo = self.root/'site'; repo.mkdir()
        with patch.object(publisher, 'REPOS', {'academic': repo, 'log': repo}), patch.object(publisher, 'DEFAULT', self.root/'state'), patch('sys.argv', ['blog-publish', '--dry-run', '--source-log', str(self.source), '--source-academic', str(academic)]), patch.dict(os.environ, {'BLOG_IMAGE_SINK':'repo', 'BLOG_ARCHIVE_DIR':str(self.root/'archive')}, clear=False), redirect_stdout(io.StringIO()) as output:
            publisher.main()
        self.assertIn('log ko: add a.md', output.getvalue())
        self.assertIn('skipped: skipped.ulyz', output.getvalue())
        self.assertFalse((self.root/'archive').exists())

    def test_failed_format_change_preserves_old_post(self):
        note(self.source/'a.md')
        old_posts, _, _ = self.scan()
        dest, content = old_posts['a.md']
        target = self.root/dest; target.parent.mkdir(parents=True); target.write_bytes(content)
        old = {'a.md': {'path': dest, 'hash': publisher.digest(content)}}
        (self.source/'a.md').unlink()
        (self.source/'a.ulyz').write_bytes(b'bad zip')
        desired, errors, _ = self.scan()
        publisher.recover_pairs(desired, errors, old, self.root)
        self.assertEqual(desired['a.md'], (dest, content))
        self.assertFalse(publisher.plan('log', self.root, desired, old))

    def test_archive_real_image(self):
        import zipfile
        fixture = ROOT/'tests/fixtures/sample.ulyz'
        with zipfile.ZipFile(fixture) as original, zipfile.ZipFile(self.source/'photo.ulyz', 'w') as dest:
            for info in original.infolist():
                data = original.read(info)
                if info.filename.endswith('/Content.xml'):
                    data = data.replace(b'</string>', b'<p><tags><tag kind="divider">----</tag></tags></p><p>publish: 2026-12-01</p><p>tags: test</p></string>')
                dest.writestr(info, data)
        posts, errors, images = self.scan()
        self.assertFalse(errors); self.assertEqual(len(images), 1)
        archive = self.root/'archive'
        publisher.archive_posts(archive, self.source, posts, images)
        for name, data in images.items():
            self.assertEqual((archive/'images'/name).read_bytes(), data)
            self.assertIn('images/'+name, (archive/'photo.md').read_text())
