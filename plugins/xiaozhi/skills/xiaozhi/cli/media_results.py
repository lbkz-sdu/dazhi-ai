"""Build chat and browser previews for media returned by business commands."""
import tempfile
from html import escape
from pathlib import Path, PurePosixPath
from urllib.parse import quote, urlsplit

from card_delivery import LIST_PAGE_SIZE, card_css, card_script
from image_preview import attach_gallery, cached_thumbnail, cell, chat_image, html_image, media_url, preview_urls

IMAGE_FIELDS = {'image_url', 'face_media_url', 'preview_url', 'cover_url', 'video_cover_url',
                'poster_url', 'poster_end_url', 'thumbnail_url', 'last_image_url'}
VIDEO_FIELDS = {'video_url', 'clip_url'}
FORMATS = {'图片': {'.png', '.jpg', '.jpeg', '.webp', '.gif', '.avif', '.bmp'},
           '视频': {'.mp4', '.webm', '.mov', '.m4v', '.m3u8', '.ogv'}}
NAMES = ('storyboard_name', 'storyboard_alias', 'asset_name', 'label', 'name', 'character_name', 'scene_name',
         'prop_name', 'location_l3', 'ai_media_second_type', 'project_name', 'ai_project_name')


def collect_media(value, default_kind, domain='', parent='', storyboard=False):
    if isinstance(value, list):
        for item in value:
            yield from collect_media(item, default_kind, domain, parent, storyboard)
        return
    if not isinstance(value, dict):
        return
    domain = value.get('domain') if isinstance(value.get('domain'), str) and value['domain'] else domain
    name = next((str(value[k]) for k in NAMES if value.get(k)), parent)
    identifier = value.get('media_id') or value.get('id') or value.get('ai_batch_key') or ''
    if not name and value.get('storyboard_order'):
        name = f"分镜 {value['storyboard_order']}"
    state = value.get('status')
    status = {'processing': '生成中', 'success': '已完成', 'failed': '失败'}.get(str(state), '')
    if 'ai_batch_key' in value:
        status = {'0': '生成中', '1': '已完成', '-1': '失败'}.get(str(value.get('state')), status)
    if state in ('processing', 'failed') and 'clip_url' in value and not value['clip_url']:
        yield (name or '智能剪辑成片', identifier, '视频', '', '', value.get('message') or status)
    # Ignore callback payloads, request echoes and free-form script/prompt content.
    for key, item in value.items():
        if key in {'call_back_info', 'parameters', 'base_info', 'send_json', 'left_info', 'ai_json', 'video_detail'}:
            continue
        if isinstance(item, (dict, list)):
            yield from collect_media(item, default_kind, domain, name)
            continue
        if key not in IMAGE_FIELDS | VIDEO_FIELDS | {'media_url', 'tmp_url'}:
            continue
        if key == 'tmp_url' and value.get('media_url'):
            continue
        if key == 'preview_url' and value.get('image_url'):
            continue
        if key == 'thumbnail_url' and any(value.get(k) for k in ('image_url', 'preview_url', 'media_url')):
            continue
        url = media_url(item, domain)
        if not url:
            continue
        if key in IMAGE_FIELDS:
            kind = '图片'
        elif key in VIDEO_FIELDS:
            kind = '视频'
        else:
            ext = PurePosixPath(urlsplit(url).path).suffix.lower()
            kind = next((k for k, extensions in FORMATS.items() if ext in extensions), None)
            if not kind and not ext:
                kind = default_kind
        if kind:
            row = (name or ('智能剪辑成片' if key == 'clip_url' else kind), identifier, kind, url,
                   media_url(value.get('thumbnail_url'), domain), status or '可查看')
            # 详情随本行传给播放器，禁止按名称、位置或图片编号跨行匹配。
            if kind == '视频' and storyboard:
                yield (*row, value.get('video_detail') or {})
            else:
                yield row


def video_player(name, url, directory, detail=''):
    directory = directory or Path.home() / '.local' / 'share' / 'lbkz-ai' / 'image-previews'
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    title = escape(name)
    with tempfile.NamedTemporaryFile('w', dir=directory.resolve(), prefix='video-player-', suffix='.html',
                                     encoding='utf-8', delete=False) as player:
        player.write(f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer"><title>{title}</title>
<style>{card_css()}</style></head>
<body class="xz-page"><main class="xz-card"><div class="shell">
<header class="topbar"><h1>{title}</h1></header><div class="panel">
<video controls playsinline preload="metadata" src="{escape(url, quote=True)}"></video>
<p role="alert"></p>{detail}</div></div></main><script>
{card_script()}
const video = document.querySelector('video');
function showError() {{ document.querySelector('[role=alert]').textContent = '视频加载失败，请重新查询视频后再试。'; }}
video.addEventListener('error', showError);
if (video.error) showError();
</script></body></html>''')
    return player.name


def media_view(items, directory=None, card=None):
    rows = []
    kinds = set()
    seen = set()
    images = []
    videos = []
    video_details = False
    for name, identifier, kind, url, thumbnail, status, *details in items:
        identity = (name, identifier, kind, url)
        if identity in seen:
            continue
        seen.add(identity)
        if url:
            kinds.add(kind)
        fields = [name, identifier, kind, status]
        number, preview = '—', '—'
        if not url:
            visual = '暂无预览'
        elif kind == '视频':
            detail = ''
            if details:
                from video_detail import render_detail
                video_details = True
                detail = render_detail(details[0])
            path = video_player(name, url, directory, detail)
            preview = f'[{"播放与分镜详情" if detail else "播放视频"}]({quote(path, safe="/")})'
            videos.append({'name': name, 'id': identifier, 'path': path})
            visual = f'<video controls playsinline preload="none" src="{escape(url, quote=True)}"></video>'
            if detail:
                visual += render_detail(details[0], expanded=False)
        else:
            number = len(images) + 1
            images.append({'image_number': number, 'id': identifier, 'name': name, 'url': url})
            urls = preview_urls(url, '', thumbnail=thumbnail)
            visual = html_image(name, dict(urls, preview_url=url), original=url)
            preview = chat_image(name, urls, cached_thumbnail(identifier, url))
        rows.append((number, fields, preview, visual))
    if not kinds:
        return None
    label = '查看' + ('图片和视频' if len(kinds) > 1 else next(iter(kinds))) + '详情'
    headers = ['名称', 'ID', '类型', '状态']
    if images:
        headers.insert(0, '图号')
    gallery_headers = [*headers, '预览']
    chat_headers = gallery_headers
    markdown = [chat_headers, ['---'] * len(chat_headers)]
    gallery_rows = []
    for number, fields, preview, visual in rows:
        if images:
            fields = [number, *fields]
        gallery_rows.append((fields, visual))
        values = [cell(v) for v in fields]
        values.append(preview)
        markdown.append(values)
    view = {'markdown': '\n'.join('| ' + ' | '.join(row) + ' |' for row in markdown)}
    if videos:
        view['videos'] = videos
    if images:
        view['images'] = images
    attach_gallery(view, label[2:], gallery_headers, gallery_rows, directory, label, card=card, video_details=video_details)
    return view


def show_saved_images(result):
    """Render the files already returned by the query's export. This step uses no network."""
    paths = {f['image_number']: quote(f['local_path'], safe='/') for f in result['image_download']['files']
             if f.get('image_number')}
    view = result.get('media_view')
    failed = {f['image_number'] for f in result['image_download']['errors'] if f.get('image_number')}
    if not view or not (paths or failed):
        return
    data = result.get('data')
    markdown = view['markdown']
    if any(line.startswith('| 图号 |') for line in markdown.splitlines()):
        # Our three table renderers put the image number first and the preview last.
        # Split only at those boundaries: user-provided names can contain escaped pipes.
        detail = '[查看图片详情](' + quote(view['path'], safe='/') + ')'
        lines = markdown.splitlines()
        for index, line in enumerate(lines):
            if not line.startswith('| ') or not line.endswith(' |'):
                continue
            number = line[2:].partition(' | ')[0]
            if not number.isascii() or not number.isdigit():
                continue
            path = paths.get(int(number))
            if path or int(number) in failed:
                fields = line[:-2].rpartition(' | ')[0]
                preview = f'![图 {number}]({path})' if path else '本次图片获取失败'
                lines[index] = f'{fields} | {preview} {detail} |'
        updated = '\n'.join(lines)
    elif isinstance(data, dict) and data.get('characters') is not None and data.get('card_markdown') == markdown:
        rows = ['| 图号 | 角色 | 造型 | 预览 |', '| --- | --- | --- | --- |']
        for role in data['characters']:
            name = cell(role.get('name') or role.get('character_name') or role.get('character_id') or '')
            for item in role['images']:
                number = item.get('image_number')
                preview = f'![图 {number}]({paths[number]})' if number in paths else '暂无本机图片'
                rows.append(f"| {number or '—'} | {name} | {cell(item.get('label') or '')} | {preview} |")
        updated = '\n'.join(rows) + '\n\n' + markdown
    else:
        return
    view['markdown'] = updated
    if isinstance(data, dict) and data.get('markdown') == markdown:
        data['markdown'] = updated


def add_media_view(result, group, action, directory=None, card=None):
    data = result.get('data')
    if group == 'smartclip' and action == 'download' and isinstance(data, dict):
        files = [Path(f) for f in data.get('files', []) if Path(f).suffix.lower() == '.mp4']
        preview = media_view(((f.stem, '', '视频', f.resolve().as_uri(), '', '已下载') for f in files), directory)
        if preview:
            result['media_view'] = preview
        return
    if result.get('code') != 200 or not isinstance(data, (dict, list)):
        return
    if isinstance(data, dict):
        if data.get('path') and data.get('markdown'):
            result['media_view'] = {'path': data['path'], 'markdown': data['markdown']}
            return
        if 'media_view' in data:
            result['media_view'] = data['media_view']
            return
    kind = '视频' if group in ('smartclip', 'video') and action != 'shot-assets' else '图片'
    if group == 'project' and action == 'list' and isinstance(data, list):
        # A project cover has no media ID unless the service supplies one separately.
        # Do not use the project row's id as a visible media identifier.
        data = [{key: val for key, val in row.items() if key != 'id'}
                for row in data if isinstance(row, dict)]
    storyboard = (group, action) == ('smartclip', 'sources') or (
        (group, action) == ('video', 'status') and isinstance(data, dict) and data.get('model_type', 2) == 2)
    preview = media_view(collect_media(data, kind, storyboard=storyboard), directory, card=card)
    if preview:
        result['media_view'] = preview


def paginate_chat_list(result, page_size=LIST_PAGE_SIZE):
    """Page the rendered rows, including placeholders, after local previews are attached."""
    view = result.get('media_view') or {}
    original = view.get('markdown', '')
    lines = original.splitlines()
    header = next((i for i, line in enumerate(lines) if line.startswith('| 图号 |')), None)
    if header is None:
        return
    start = header + 2
    end = start
    while end < len(lines) and lines[end].startswith('| '):
        end += 1
    rows = lines[start:end]
    if len(rows) <= page_size:
        return
    count = (len(rows) + page_size - 1) // page_size
    pages = []
    gallery = Path(view['path']) if view.get('path') else None
    for offset in range(0, len(rows), page_size):
        number = offset // page_size + 1
        footer = f'第 {number} / {count} 页 · 共 {len(rows)} 条'
        for caption, target in [('上一页', number - 1), ('下一页', number + 1)]:
            if 1 <= target <= count:
                if gallery and gallery.name.startswith('image-list-'):
                    footer += f' · [{caption}]({quote(str(gallery), safe="/")}#page={target})'
                else:
                    footer += f' · 回复「{caption}」'
        pages.append('\n'.join([*lines[:start], *rows[offset:offset + page_size], '', footer, *lines[end:]]))
    view.update(markdown=pages[0], markdown_pages=pages)
    data = result.get('data')
    if isinstance(data, dict) and data.get('markdown') == original:
        data['markdown'] = pages[0]


def attach_chat_card(result, card):
    """Render the same gallery rows with the previews downloaded by this query."""
    from card_delivery import card_delivery, open_card
    from asset_review import local_previews
    from image_preview import gallery_fragment

    files = [f for f in result.get('image_download', {}).get('files', []) if f.get('image_number')]
    images = [dict(image_number=f['image_number'], url=f['image_number']) for f in files]
    previews = {number: preview[0] for number, preview in local_previews(images, files).items()}
    with open_card(card['directory'], 'image-list-card') as output:
        output.write(gallery_fragment(card['title'], card['headers'], card['rows'], previews, card.get('page_size', LIST_PAGE_SIZE)))
    delivery = card_delivery(output.name)
    result['media_view']['card_markdown'] = delivery['card_markdown']
    result['media_view']['browser_path'] = delivery['browser_path']
