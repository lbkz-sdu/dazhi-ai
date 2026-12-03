"""Build chat tables from the formal project image libraries."""
from image_preview import attach_gallery, cell, html_image, preview_urls


def pages(fetch, command, params, list_key, count_key):
    query = {'page_size': 50, 'page': 1, **params}
    while True:
        data = fetch(command, query.copy())
        yield from data[list_key]
        if 'page' in params or query['page'] * query['page_size'] >= int(data[count_key]):
            return
        query['page'] += 1


def image_list(params, fetch, base, directory=None):
    kind = params['library_type']
    subject, title = {1: ('character', '角色'), 2: ('scene', '场景'), 3: ('prop', '道具')}[kind]
    assets = list(pages(fetch, 'asset image-list', params, subject + 'List', subject + 'Count'))
    # Templates retain the names of planned outfits even before a preview exists.
    outfits = {}
    if kind == 1 and assets:
        query = {'project_id': params['project_id'], 'asset_type': 1}
        for draft in pages(fetch, 'script asset-list', query, 'list', 'total'):
            outfits.setdefault(str(draft['asset_id']), []).extend(draft['appearances'])

    headers = [title, '头像', '造型图'] if kind == 1 else [title, title + '图']
    lines = ['| ' + ' | '.join(headers) + ' |', '| ' + ' | '.join(['---'] * len(headers)) + ' |']
    previews_by_asset = []
    card_rows = []
    for asset in assets:
        name = asset.get(subject + '_name') or f"{title} #{asset['id']}"
        portraits, variants = [], {}
        for media in asset.get('media_list') or []:
            label = str(media.get('ai_media_second_type') or '')
            is_face = kind == 1 and label in ('头像', '主视觉')
            if kind == 1 and label.startswith(name + '-'):
                label = label[len(name) + 1:]
            label = ('头像' if is_face else label) or title + '图'
            images = portraits if is_face else variants.setdefault(label, [])
            if str(media.get('stats')) != '1':
                continue
            urls = preview_urls(media.get('media_url'), base, media.get('domain') or asset.get('domain') or '',
                                media.get('thumbnail_url'))
            if urls['preview_url'] and all(image['preview_url'] != urls['preview_url'] for image in images):
                images.append(dict(urls, label=label, media_id=media.get('media_id') or media.get('id')))
        for outfit in outfits.get(str(asset['id']), []):
            label = outfit.get('label') or '第{}套'.format(outfit.get('outfit_number') or outfit['outfit_id'])
            images = variants.setdefault(label, [])
            if not images:
                urls = preview_urls(outfit.get('preview_url'), base, thumbnail=outfit.get('thumbnail_url'))
                if urls['preview_url']:
                    images.append(dict(urls, label=label))
        groups = ([('头像', portraits)] if kind == 1 else []) + list(variants.items())
        previews_by_asset.append({'asset_id': asset['id'], 'images': [img for _, imgs in groups for img in imgs]})
        for label, images in groups or [(title, [])]:
            visual = ''.join(html_image(label, img) for img in images)
            card_rows.append(([name, label], visual or '暂无预览'))
        columns = [cell(name)]
        if kind == 1:
            columns.append(f'{len(portraits)} 张' if portraits else '暂无头像预览')
        previews = [cell(label) + (f' · {len(images)} 张' if images else ' · 暂无预览')
                    for label, images in variants.items()]
        columns.append('、'.join(previews) or '暂无预览')
        lines.append('| ' + ' | '.join(columns) + ' |')
    data = {
        'project_id': params['project_id'], 'library_type': kind, 'count': len(assets), 'previews': previews_by_asset,
        'markdown': '\n'.join(lines) if assets else '项目中暂无' + title + '。'}
    attach_gallery(data, f'项目 {params["project_id"]} · {title}图片详情', [title, '类别或造型', '预览'], card_rows, directory)
    return {'code': 200, 'message': 'ok', 'data': data}
