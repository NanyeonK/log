#!/usr/bin/env python3
import importlib.machinery
import importlib.util
import io
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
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
        self.assertFalse(posts); self.assertIn('Korean source', errors['en/a.md'])
        note(self.source/'a.md'); (self.source/'a.md').write_text((self.source/'a.md').read_text().replace('publish: true', 'publish: false'))
        self.assertIn('en/a.md', self.scan()[1])
    def test_bad_posts_are_isolated(self):
        note(self.source/'ok.md')
        cases = {'missing': ('', '![a](images/f/a.jpg)', 'missing'), 'escape': ('', '![a](images/../a.jpg)', 'invalid image'), 'wiki': ('', '![[image.jpg]]', 'wiki-style'), 'rating': ('rating: 6\n', 'Body', 'rating'), 'unknown': ('category: test\n', 'Body', 'unknown key: category')}
        for name, (extra, body, _) in cases.items(): note(self.source/(name+'.md'), extra, body)
        image = self.source/'images/f/a.jpg'; image.parent.mkdir(parents=True); image.symlink_to(self.root/'outside.jpg')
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
        with patch.object(publisher, 'REPOS', {'academic': repo, 'log': repo}), patch.object(publisher, 'DEFAULT', state), patch('sys.argv', ['blog-publish', '--dry-run', '--source-log', str(self.source), '--source-academic', str(academic)]), patch.dict(os.environ, {'BLOG_IMAGE_SINK':'r2'}, clear=False), redirect_stdout(io.StringIO()) as output:
            publisher.main()
        text = output.getvalue()
        for value in ('log ko: add', 'log en: add', 'f/a.jpg (5 bytes)', 'total: 5 bytes'): self.assertIn(value, text)
    def test_repo_transfer_and_hash(self):
        repo = self.root/'repo'; repo.mkdir(); git('init', cwd=repo)
        image = self.source/'images/f/a.jpg'; image.parent.mkdir(parents=True); image.write_bytes(b'abc')
        publisher.transfer_images({'f/a.jpg': image}, 'repo', repo)
        self.assertEqual((repo/'public/images/f/a.jpg').read_bytes(), b'abc')
        self.assertFalse(publisher.image_plan({'f/a.jpg': image}, {'f/a.jpg': publisher.digest(b'abc')}))
    def test_r2_fake_rclone(self):
        binary = self.root/'rclone'; calls = self.root/'calls'
        binary.write_text('#!/bin/sh\nprintf "%s\\n" "$@" > "$CALLS"\n'); binary.chmod(0o755)
        image = self.source/'a.jpg'; image.write_bytes(b'a')
        with patch.dict(os.environ, {'PATH': str(self.root)+os.pathsep+os.environ['PATH'], 'CALLS': str(calls)}):
            publisher.transfer_images({'f/a.jpg': image}, 'r2', self.root, 'r2:bucket/images')
        self.assertEqual(calls.read_text().splitlines(), ['copyto', str(image), 'r2:bucket/images/f/a.jpg'])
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
