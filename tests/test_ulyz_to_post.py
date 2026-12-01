import importlib.machinery
import importlib.util
import io
from pathlib import Path
import unittest
import zipfile

loader = importlib.machinery.SourceFileLoader('ulyz', str(Path(__file__).resolve().parents[1] / 'tools/ulyz-to-post'))
spec = importlib.util.spec_from_loader(loader.name, loader)
ulyz = importlib.util.module_from_spec(spec)
loader.exec_module(ulyz)


def archive(paragraphs, extra=()):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w') as z:
        z.writestr('sheet.ulysses/Content.xml', '<sheet><markup/><string>' + paragraphs + '</string></sheet>')
        for name, data in extra:
            z.writestr(name, data)
    return stream.getvalue()


class UlyssesReaderTests(unittest.TestCase):
    def test_plain_and_missing_publish(self):
        data, body, images = ulyz.read_post(archive('<p>Title</p><p>A * B</p>'), 'post')
        self.assertFalse(data['publish'])
        self.assertEqual(body, r'A \* B')
        self.assertEqual(images, {})

    def test_footer(self):
        data, body, _ = ulyz.read_post(archive('<p>Title</p><p>Body</p><p><tags><tag kind="divider"/></tags></p><p>publish: 2026-12-01</p><p>tags: one, two</p>'), 'post')
        self.assertEqual((data['date'], data['tags'], body), ('2026-12-01', ['one', 'two'], 'Body'))

    def test_traversal_and_entity_rejected(self):
        with self.assertRaisesRegex(ValueError, 'traversal'):
            ulyz.read_post(archive('<p>Title</p>', [('../bad', b'x')]), 'post')
        with self.assertRaises(ValueError):
            ulyz.read_post(archive('<p>Title</p>', [('sheet.ulysses/../../evil', b'x')]), 'post')
        raw = io.BytesIO()
        with zipfile.ZipFile(raw, 'w') as z:
            z.writestr('sheet.ulysses/Content.xml', '<!DOCTYPE sheet [<!ENTITY x "x">]><sheet><string><p>&x;</p></string></sheet>')
        with self.assertRaisesRegex(ValueError, 'entities'):
            ulyz.read_post(raw.getvalue(), 'post')

    def test_unknown_and_raw_html_rejected(self):
        for paragraph in ('<p><tags><tag kind="video"/></tags></p>', '<p>&lt;script&gt;</p>'):
            with self.subTest(paragraph=paragraph), self.assertRaises(ValueError):
                ulyz.read_post(archive('<p>Title</p>' + paragraph), 'post')

class RealSampleTests(unittest.TestCase):
    def test_real_image_sample(self):
        raw = (Path(__file__).parent/'fixtures/sample.ulyz').read_bytes()
        data, body, images = ulyz.read_post(raw, 'sample')
        self.assertEqual(data['title'], 'ㅁㄴㅇ')
        self.assertFalse(data['publish'])
        self.assertIn('![', body)
        self.assertEqual(len(images), 1)

    def test_real_rich_sample_rejects_empty_image(self):
        raw = (Path(__file__).parent/'fixtures/sample-rich.ulyz').read_bytes()
        with self.assertRaisesRegex(ValueError, 'empty or unresolved image'):
            ulyz.read_post(raw, 'sample-rich')

    def test_footer_last_divider_and_blank_lines(self):
        paragraphs = ('<p></p><p>Title</p><p>A</p><p><tags><tag kind="divider">----</tag></tags></p>'
                      '<p>Body</p><p><tags><tag kind="divider">----</tag></tags></p><p></p>'
                      '<p>publish: 2026-12-01</p><p>tags: one, two</p><p>lang: ko</p>')
        data, body, _ = ulyz.read_post(archive(paragraphs), 'post')
        self.assertEqual(data['lang'], 'ko')
        self.assertIn('----', body)
        self.assertNotIn('publish:', body)

    def test_body_divider_without_footer(self):
        data, body, _ = ulyz.read_post(archive('<p>Title</p><p><tags><tag kind="divider">----</tag></tags></p><p>body</p>'), 'post')
        self.assertFalse(data['publish'])
        self.assertIn('----', body)

    def test_link_without_url_and_consecutive_list(self):
        raw = archive('<p>T</p><p><element kind="link">here</element></p><p><tags><tag kind="unorderedList">- </tag></tags>one</p><p><tags><tag kind="unorderedList">- </tag></tags>two</p>')
        _, body, _ = ulyz.read_post(raw, 'post')
        self.assertEqual(body, 'here\n- one\n- two')

    def test_unknown_element(self):
        with self.assertRaisesRegex(ValueError, 'unsupported kind mystery'):
            ulyz.read_post(archive('<p>T</p><p><element kind="mystery">text</element></p>'), 'post')

    def test_real_rich_formatting_after_removing_empty_image(self):
        raw = (Path(__file__).parent/'fixtures/sample-rich.ulyz').read_bytes()
        result = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(raw)) as source, zipfile.ZipFile(result, 'w') as target:
            for item in source.infolist():
                data = source.read(item)
                if item.filename.endswith('/Content.xml'):
                    data = data.replace('<element kind="image"></element>'.encode(), b'')
                target.writestr(item, data)
        data, body, _ = ulyz.read_post(result.getvalue(), 'rich')
        self.assertEqual(data['title'], '변환기 시험 글')
        self.assertEqual(data['date'], '2026-12-01')
        self.assertIn('**굵은 글씨**', body)
        self.assertIn('*기울인 글씨*', body)
        self.assertIn('## 작은 제목', body)
        self.assertIn('- 목록 첫째\n- 목록 둘째\n- 목록 셋째', body)
        self.assertIn('> 인용문', body)
        self.assertIn('여기', body)
        self.assertNotIn('publish:', body)
