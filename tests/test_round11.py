import importlib.machinery
import importlib.util
import io
import os
from pathlib import Path
from unittest.mock import patch
import zipfile
import pytest

ROOT = Path(__file__).resolve().parents[1]
loader = importlib.machinery.SourceFileLoader('round11_publisher', str(ROOT/'tools/blog-publish'))
spec = importlib.util.spec_from_loader(loader.name, loader)
p = importlib.util.module_from_spec(spec)
loader.exec_module(p)
DIV = '<p><tags><tag kind="divider"/></tags></p>'
FOOT = DIV + '<p>publish: 2026-12-01</p>'

def sheet(body, extra=()):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('s.ulysses/Content.xml', '<sheet><string>'+body+'</string></sheet>')
        for name, data in extra: z.writestr('s.ulysses/Media/'+name, data)
    return buf.getvalue()

def scan(snap):
    errors = {}
    posts = p.scan('log', Path('.'), errors, snap=snap)
    return posts, errors

def test_comment_never_title_or_body():
    c = '<p><tags><tag kind="comment"/></tags>private</p>'
    data, body, _ = p.ulyz.read_post(sheet(c+'<p>Title</p>'+c+'<p>Body</p>'+FOOT), 'a')
    assert data['title'] == 'Title' and body == 'Body'

def test_element_after_footer_prevents_publication():
    raw = sheet('<p>Title</p>'+FOOT+'<p><element kind="strong"/></p>')
    data, _, _ = p.ulyz.read_post(raw, 'a')
    assert not data['publish']
    ident = 'b'*32
    image = '<p><element kind="image"><attribute identifier="image">'+ident+'</attribute></element></p>'
    data, _, _ = p.ulyz.read_post(sheet('<p>Title</p>'+FOOT+image, [('photo.'+ident+'.png', b'x')]), 'a')
    assert not data['publish']

def test_empty_filename_slug_rejected_without_title_fallback_and_media_paths():
    ident = 'a'*32
    img = '<p><element kind="image"><attribute identifier="image">'+ident+'</attribute></element></p>'
    raw = sheet('<p>T</p>'+img+FOOT, [('x..y.'+ident+'.png', b'x')])
    _, errors = scan({'!!!.ulyz': raw})
    assert '!!!.ulyz' in str(errors['!!!.ulyz'])
    assert 'no usable slug' in str(errors['!!!.ulyz'])
    _, _, images = p.ulyz.read_post(raw, 'a')
    assert all(not k.startswith('/') and '..' not in k for k in images)
    for slug in ('', '../bad', '/bad'):
        with pytest.raises(ValueError): p.ulyz.read_post(raw, slug)

def test_archive_overlap_and_unmanaged(tmp_path, capsys):
    source = tmp_path/'source'; source.mkdir()
    posts = {'a.ulyz': ('src/content/posts/a.md', b'---\ntitle: A\n---\nbody')}
    for directory in (source, source/'archive', tmp_path):
        with pytest.raises(ValueError): p.archive_posts(directory, source, posts, {})
    archive = tmp_path/'archive'; archive.mkdir(); (archive/'a.md').write_text('unmanaged')
    p.archive_posts(archive, source, posts, {})
    assert '[warning]' in capsys.readouterr().err
    assert (archive/'a.md').read_text() == 'unmanaged'

def test_code_preserves_literal():
    raw = sheet('<p>T</p><p><element kind="code">a_b &lt;x&gt; ++</element></p><p><tags><tag kind="codeblock"/></tags>a_b &lt;x&gt; ++</p>'+FOOT)
    _, body, _ = p.ulyz.read_post(raw, 'a')
    assert body == '`a_b <x> ++`\n```\na_b <x> ++\n```'

def test_all_slug_clash_members_named():
    raw = sheet('<p>T</p>'+FOOT)
    names = ['a.ulyz', '2026-12-01-a.ulyz', 'a.md']
    posts, errors = scan({names[0]: raw, names[1]: raw, names[2]: b'bad'})
    assert not posts and set(errors) == set(names)
    assert all(all(name in str(errors[key]) for name in names) for key in names)
    posts, errors = scan({'en/a.ulyz': raw, 'en/2026-12-01-a.ulyz': raw})
    assert not posts and len(errors) == 2

def test_withdrawal_suppresses_invalid_other_format():
    posts, errors = scan({'a.ulyz': sheet('<p>T</p>'), 'en/a.md': b'bad'})
    assert not posts and not errors

def test_size_checked_before_read(tmp_path):
    path = tmp_path/'large.ulyz'
    with path.open('wb') as f: f.truncate(p.ulyz.MAX_TOTAL+1)
    with patch.object(os, 'fdopen', side_effect=AssertionError('read attempted')):
        result = p.snapshot(tmp_path, 'log')
    assert 'large.ulyz' in str(result['large.ulyz'])

def test_cli_error_names_sheet(tmp_path):
    import subprocess
    path = tmp_path/'broken.ulyz'; path.write_bytes(b'bad')
    proc = subprocess.run([str(ROOT/'tools/ulyz-to-post'), str(path)], capture_output=True, text=True)
    assert proc.returncode and 'broken.ulyz' in proc.stderr
