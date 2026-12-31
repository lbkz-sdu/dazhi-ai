"""Display authorized media in lists without navigating to an attachment."""
import hashlib
import secrets
import re
import subprocess
import sys
import tempfile
from html import escape
from itertools import count
from pathlib import Path
from string import Template
from urllib.parse import quote, urlsplit

from card_delivery import LIST_PAGE_SIZE, card_script, card_css, list_text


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
    thumb = media_url(thumbnail, domain)
    original = media_url(path, domain) or thumb
    if not original:
        return {'thumbnail_url': '', 'preview_url': ''}
    parts = urlsplit(original)
    # Existing query strings can contain signatures or a stored transformation.
    if not thumb and not parts.query and not parts.fragment and parts.hostname in {
            'ai-video-new.haokanju.cn', 'ai-asset-new.haokanju.cn',
            'oversea-media-ai-new.haokanju.cn', 'lbkz-media-ai-new.tos-cn-beijing.volces.com'}:
        thumb = original + '?x-tos-process=image/resize,w_480'
    return {'thumbnail_url': thumb, 'preview_url': base.rstrip('/') + '/cli/v1/image-preview#' + quote(original, safe='')}


def write_thumbnail(source, output):
    if sys.platform == 'darwin':
        subprocess.run(['/usr/bin/sips', '-s', 'format', 'png', '-Z', '240', str(source),
                        '--out', str(output)], capture_output=True, check=True, timeout=20)
    else:
        from PIL import Image, ImageOps
        with Image.open(source) as image:
            image.thumbnail((240, 240))
            ImageOps.exif_transpose(image).convert('RGBA').save(output)


def cached_thumbnail(media_id, original, source=None):
    """Only read local originals explicitly supplied to the CLI."""
    if not str(media_id).isascii() or not str(media_id).isdigit() or not original:
        return ''
    parts = urlsplit(original)
    path = parts.path.lstrip('/')
    # Upload keys include a unique object ID, shared by regional CDN hosts.
    identity = path if re.fullmatch(r'(?:\d+/uploads/\d+|cli/\d+/image/[a-f0-9]{32}/[a-f0-9]{64})/[a-f0-9]{32}\.\w+', path) else original
    key = hashlib.sha256(identity.encode()).hexdigest()
    folder = Path.home() / '.local/share/lbkz-ai/image-previews/thumbnails'
    target = folder / f'{media_id}-{key}.png'
    try:
        if source is None:
            return str(target) if target.is_file() else ''
        source = Path(source).expanduser().resolve(strict=True)
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=folder, suffix='.png', delete=False) as tmp:
            output = Path(tmp.name)
        try:
            write_thumbnail(source, output)
            if output.stat().st_size:
                output.replace(target)
                return str(target)
        finally:
            output.unlink(missing_ok=True)
    except (ImportError, OSError, ValueError, subprocess.SubprocessError):
        pass
    return ''


DETAIL = '[查看图片详情][本次图片列表]'


def chat_image(label, urls, local=''):
    if local:
        target = quote(local, safe='/')
    elif urls['thumbnail_url']:
        target = quote(urls['thumbnail_url'], safe=":/?#%&=+$,@;!~*-._")
    else:
        return DETAIL if urls['preview_url'] else '暂无预览'
    return f'![{cell(label or "缩略图")}]({target}) {DETAIL}'


def list_preview(label, path, base, domain, thumbnail, media_id, local_images):
    urls = preview_urls(path, base, domain, thumbnail)
    original = media_url(path, domain) or urls['thumbnail_url']
    source = (local_images or {}).get(str(media_id))
    if source and not original:
        original = Path(source).expanduser().absolute().as_uri()
    local = cached_thumbnail(media_id, original, source)
    if local and not urls['preview_url']:
        urls = {'thumbnail_url': Path(local).as_uri(), 'preview_url': original}
    return urls, chat_image(label, urls, local)


def html_image(label, urls, original=None):
    if not urls['preview_url']:
        return '暂无预览'
    content = '查看大图'
    if urls['thumbnail_url']:
        src = escape(urls['thumbnail_url'], quote=True)
        content = f'<img src="{src}" alt="{escape(label, quote=True)}" loading="lazy" referrerpolicy="no-referrer">'
    source = f' data-original="{escape(original, quote=True)}"' if original else ''
    return f'<a{source} href="{escape(urls["preview_url"], quote=True)}" target="_blank" rel="noopener noreferrer">{content}</a>'


def gallery_fragment(title, headers, rows, previews, page_size=LIST_PAGE_SIZE):
    table_rows = []
    for values, visual in rows:
        cells = ''.join(f'<td class="image-prompt">{list_text(str(value))}</td>' if header == '提示词'
                        else f'<td><div class="cell-value">{escape(str(value))}</div></td>' for header, value in zip(headers, values))
        number = values[0] if headers[0] == '图号' and isinstance(values[0], int) else None
        if number in previews:
            thumbnail = f'<img src="{previews[number]}" alt="图 {number}" loading="lazy">'
            anchor, sep, _ = visual.partition('>')
            visual = anchor + sep + thumbnail + '</a>' if anchor.startswith('<a ') else thumbnail
        table_rows.append(f'<tr>{cells}<td>{visual}</td></tr>')
    template = Template(Path(__file__).with_name('image_gallery.html').read_text(encoding='utf-8'))
    return template.substitute(
        css=card_css(), studio=card_script(), root='gallery-' + secrets.token_hex(12),
        page_size=min(LIST_PAGE_SIZE, page_size), gallery_class='project-images' if '提示词' in headers else '',
        title=escape(title), headers=''.join(f'<th scope="col">{escape(h)}</th>' for h in headers),
        rows=''.join(table_rows), pager=Path(__file__).with_name('list_pager.js').read_text(encoding='utf-8'))


def attach_gallery(data, title, headers, rows, directory, link_label="查看图片详情", reference="本次图片列表",
                   card=None, page_size=LIST_PAGE_SIZE, video_details=False):
    if not rows:
        return
    directory = directory or Path.home() / '.local' / 'share' / 'lbkz-ai' / 'image-previews'
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    page_size = min(LIST_PAGE_SIZE, page_size)
    fragment = gallery_fragment(title, headers, rows, {}, page_size)
    if card is not None and (video_details or headers[0] == '图号' and ('提示词' in headers or len(rows) > page_size)):
        card.update(title=title, headers=headers, rows=rows, directory=directory, page_size=page_size)
    with tempfile.NamedTemporaryFile('w', dir=directory.resolve(), prefix='image-list-', suffix='.html',
                                     encoding='utf-8', delete=False) as gallery:
        gallery.write('<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
                      '<meta name="viewport" content="width=device-width,initial-scale=1">'
                      f'<title>{escape(title)}</title><body class="xz-page">{fragment}</body></html>')
    data['path'] = gallery.name
    path = quote(gallery.name, safe='/:~._-')
    has_image_links = DETAIL in data['markdown']
    if has_image_links and reference != '本次图片列表':
        data['markdown'] = data['markdown'].replace(DETAIL, f'[查看图片详情][{reference}]')
    data['markdown'] += f'\n\n[{link_label}]({path})'
    if has_image_links:
        data['markdown'] += f'\n\n[{reference}]: {path}'


def search_previews(data, base, directory=None, local_images=None, card=None, *, facial=False):
    rows = data['list']
    card_rows = []
    numbers = count(1)
    headers = ['图号', '资产', '造型', '资产 ID', 'media_id', '相似度', '预览']
    lines = ['| ' + ' | '.join(headers) + ' |', '| ' + ' | '.join(['---'] * len(headers)) + ' |']
    for row in rows:
        name = row.get('asset_name') or ''
        style = row.get('ai_media_second_type') or ''
        urls, preview = list_preview(style or name, row.get('media_url'), base, row.get('domain') or '',
                                     row.get('thumbnail_url'), row.get('media_id'), local_images)
        row.update(urls)
        row['image_number'] = next(numbers) if urls['preview_url'] else None
        fields = [row['image_number'] or '—', name, style, row.get('asset_id', ''),
                  row.get('media_id', ''), row.get('score', '')]
        card_rows.append((fields, html_image(style or name, urls)))
        values = [cell(v) for v in fields]
        values.append(preview)
        lines.append('| ' + ' | '.join(values) + ' |')
    data['markdown'] = '\n'.join(lines) if rows else '没有匹配项'
    title = '角色五官搜索' if facial else '素材库搜索'
    attach_gallery(data, title, headers, card_rows, directory, card=card)
