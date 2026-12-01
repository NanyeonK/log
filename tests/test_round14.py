import io
from pathlib import Path
import zipfile

from test_round11 import p, sheet, FOOT


FIXTURE = Path(__file__).parent / 'fixtures' / 'filename-line.ulyz'
FILENAME = '<p><tags><tag kind="filename">@: </tag></tags>hidden-name</p>'


def published_fixture():
    output = io.BytesIO()
    with zipfile.ZipFile(FIXTURE) as source, zipfile.ZipFile(output, 'w') as target:
        for info in source.infolist():
            content = source.read(info.filename)
            if info.filename.endswith('/Content.xml'):
                content = content.replace(b'publish: ', b'publish: 2026-12-01', 1)
            target.writestr(info, content)
    return output.getvalue()


def test_real_filename_paragraph_is_ignored():
    data, body, _ = p.ulyz.read_post(FIXTURE.read_bytes(), FIXTURE.stem)
    assert data['title'] == '제목'
    assert data['publish'] is False
    assert '@:' not in body and 'claude-test-music-post' not in body
    assert '사진은 메뉴 Insert' not in body


def test_published_real_filename_sheet():
    data, body, _ = p.ulyz.read_post(published_fixture(), FIXTURE.stem)
    assert data == {'title': '제목', 'publish': True, 'date': '2026-12-01', 'tags': ['음악']}
    assert '@:' not in body and 'claude-test-music-post' not in body


def test_filename_after_divider_does_not_disqualify_footer():
    data, body, _ = p.ulyz.read_post(sheet('<p>Title</p><p>Body</p>' + FOOT + FILENAME + '<p>tags: 음악</p>'), 'file-slug')
    assert data == {'title': 'Title', 'publish': True, 'date': '2026-12-01', 'tags': ['음악']}
    assert body == 'Body'
