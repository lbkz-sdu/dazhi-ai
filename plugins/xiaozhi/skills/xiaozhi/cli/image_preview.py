"""Display authorized media in lists without navigating to an attachment."""
import re
import tempfile
from html import escape
from pathlib import Path
from string import Template
from urllib.parse import quote, urlsplit


def cell(value):
    return re.sub(r'([\\|`*_<>{}\[\]])', r'\\\1', ' '.join(str(value).split()))


def media_url(path, domain=''):
    if not isinstance(path, str) or not path.strip():
        return ''
    url = path.strip()
    try:
        if not urlsplit(url).scheme and domain and not url.startswith('//'):
            url = domain.rstrip('/') + '/' + url.lstrip('/')
        parts = urlsplit(url)
        if (parts.scheme not in ('http', 'https') or not parts.hostname or parts.username is not None
                or '\\' in url or any(ord(char) < 32 for char in url)):
            return ''
    except ValueError:
        return ''
    return url


def preview_urls(path, base, domain='', thumbnail=''):
    original = media_url(path, domain)
    thumb = media_url(thumbnail, domain)
    if not original:
        return {'thumbnail_url': '', 'preview_url': ''}
    parts = urlsplit(original)
    # Existing query strings can contain signatures or a stored transformation.
    if not thumb and not parts.query and not parts.fragment and parts.hostname in {
            'ai-video.haokanju.cn', 'oversea-media-ai.haokanju.cn', 'lbkz-media-ai.tos-cn-beijing.volces.com'}:
        thumb = original + '?x-tos-process=image/resize,w_480'
    return {'thumbnail_url': thumb, 'preview_url': base.rstrip('/') + '/cli/v1/image-preview#' + quote(original, safe='')}


def html_image(label, urls, original=None):
    if not urls['preview_url']:
        return '暂无预览'
    content = '查看大图'
    if urls['thumbnail_url']:
        src = escape(urls['thumbnail_url'], quote=True)
        content = f'<img src="{src}" alt="{escape(label, quote=True)}" loading="lazy" referrerpolicy="no-referrer">'
    source = f' data-original="{escape(original, quote=True)}"' if original else ''
    return f'<a{source} href="{escape(urls["preview_url"], quote=True)}" target="_blank" rel="noopener noreferrer">{content}</a>'


def attach_gallery(data, title, headers, rows, directory, link_label="查看图片详情"):
    if not rows:
        return
    directory = directory or Path.home() / '.local' / 'share' / 'lbkz-ai' / 'image-previews'
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    table_rows = []
    for values, visual in rows:
        cells = ''.join(f'<td>{escape(str(value))}</td>' for value in values)
        table_rows.append(f'<tr>{cells}<td>{visual}</td></tr>')
    template = Template(Path(__file__).with_name('image_gallery.html').read_text(encoding='utf-8'))
    page = template.substitute(title=escape(title), headers=''.join(f'<th scope="col">{escape(h)}</th>' for h in headers),
                               rows=''.join(table_rows))
    with tempfile.NamedTemporaryFile('w', dir=directory.resolve(), prefix='image-list-', suffix='.html',
                                     encoding='utf-8', delete=False) as gallery:
        gallery.write(page)
    data['path'] = gallery.name
    path = quote(gallery.name, safe='/:~._-')
    data['markdown'] += f'\n\n[{link_label}]({path})'


def search_previews(data, base, directory=None):
    rows = data['list']
    card_rows = []
    lines = ['| 资产 | 造型 | 资产 ID | media_id | 相似度 | 预览 |', '|---|---|---|---|---|---|']
    for row in rows:
        name = row.get('asset_name') or ''
        style = row.get('ai_media_second_type') or ''
        urls = preview_urls(row.get('media_url'), base, row.get('domain') or '', row.get('thumbnail_url'))
        row.update(urls)
        fields = [name, style, row.get('asset_id', ''), row.get('media_id', ''), row.get('score', '')]
        card_rows.append((fields, html_image(style or name, urls)))
        values = [cell(v) for v in fields]
        values.append('有图' if urls['preview_url'] else '暂无预览')
        lines.append('| ' + ' | '.join(values) + ' |')
    data['markdown'] = '\n'.join(lines) if rows else '没有匹配项'
    attach_gallery(data, '素材搜索 · 图片详情', ['资产', '造型', '资产 ID', 'media_id', '相似度', '预览'], card_rows, directory)
