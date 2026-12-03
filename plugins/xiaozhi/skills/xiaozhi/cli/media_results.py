"""Build browser-only previews for media returned by business commands."""
from html import escape
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

from image_preview import attach_gallery, cell, html_image, media_url, preview_urls

IMAGE_FIELDS = {'image_url', 'face_media_url', 'preview_url', 'cover_url', 'video_cover_url',
                'poster_url', 'poster_end_url', 'thumbnail_url', 'last_image_url'}
VIDEO_FIELDS = {'video_url', 'clip_url'}
FORMATS = {'图片': {'.png', '.jpg', '.jpeg', '.webp', '.gif', '.avif', '.bmp'},
           '视频': {'.mp4', '.webm', '.mov', '.m4v', '.m3u8', '.ogv'}}
NAMES = ('storyboard_alias', 'asset_name', 'label', 'name', 'character_name', 'scene_name',
         'prop_name', 'location_l3', 'ai_media_second_type', 'project_name', 'ai_project_name')


def collect_media(value, default_kind, domain='', parent=''):
    if isinstance(value, list):
        for item in value:
            yield from collect_media(item, default_kind, domain, parent)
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
        if key in {'call_back_info', 'parameters', 'base_info', 'send_json', 'ai_json'}:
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
            yield (name or ('智能剪辑成片' if key == 'clip_url' else kind), identifier, kind, url,
                   media_url(value.get('thumbnail_url'), domain), status or '可查看')


def media_view(items, directory=None):
    rows = []
    kinds = set()
    seen = set()
    markdown = ['| 名称 | ID | 类型 | 状态 |', '|---|---|---|---|']
    for name, identifier, kind, url, thumbnail, status in items:
        identity = (name, identifier, kind, url)
        if identity in seen:
            continue
        seen.add(identity)
        if url:
            kinds.add(kind)
        fields = [name, identifier, kind, status]
        markdown.append('| ' + ' | '.join(cell(v) for v in fields) + ' |')
        if not url:
            visual = '暂无预览'
        elif kind == '视频':
            visual = f'<video controls playsinline preload="none" src="{escape(url, quote=True)}"></video>'
        else:
            urls = preview_urls(url, '', thumbnail=thumbnail)
            visual = html_image(name, dict(urls, preview_url=url), original=url)
        rows.append((fields, visual))
    if not kinds:
        return None
    label = '查看' + ('图片和视频' if len(kinds) > 1 else next(iter(kinds))) + '详情'
    view = {'markdown': '\n'.join(markdown)}
    attach_gallery(view, label[2:], ['名称', 'ID', '类型', '状态', '预览'], rows, directory, label)
    return view


def add_media_view(result, group, action, directory=None):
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
    preview = media_view(collect_media(data, kind), directory)
    if preview:
        result['media_view'] = preview
