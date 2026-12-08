"""Build chat tables from the formal project image libraries."""
from itertools import count

from image_preview import attach_gallery, cell, html_image, list_preview


def pages(fetch, command, params, list_key, count_key):
    query = {'page_size': 50, 'page': 1, **params}
    while True:
        data = fetch(command, query.copy())
        yield from data[list_key]
        if 'page' in params or query['page'] * query['page_size'] >= int(data[count_key]):
            return
        query['page'] += 1


def character_details(fetch, params):
    seen = set()
    for role in pages(fetch, 'asset character-images', params, 'list', 'total'):
        identifier = role['character_id']
        if identifier not in seen:
            seen.add(identifier)
            yield role


def media_preview(media, asset, label, identifier, base, local_images):
    urls, preview = list_preview(label, media.get('media_url'), base, media.get('domain') or
                                 asset.get('domain') or '', media.get('thumbnail_url'), identifier, local_images)
    img = dict(urls, label=label, media_id=identifier) if urls['preview_url'] else None
    return img, preview


def character_rows(role, outfits, base, local_images):
    labels = set()
    for media in role['images']:
        label = (media.get('label') or '角色图').removeprefix(role['name'] + '-')
        label = '头像' if label == '主视觉' else label
        labels.add(label)
        identifier = media.get('media_id')
        img, preview = media_preview(media, role, label, identifier, base, local_images)
        yield label, identifier, img, preview
    planned = ['头像']
    for outfit in outfits:
        planned.append(outfit.get('label') or '第{}套'.format(outfit.get('outfit_number') or outfit['outfit_id']))
    for label in planned:
        if label not in labels:
            yield label, None, None, '暂无预览（角色详情中无图片）'
            labels.add(label)


def library_rows(asset, title, base, local_images):
    groups = {}
    for media in asset.get('media_list') or []:
        label = str(media.get('ai_media_second_type') or title + '图')
        images = groups.setdefault(label, {})
        if str(media.get('stats')) == '1':
            identifier = media.get('media_id') or media.get('id')
            img, preview = media_preview(media, asset, label, identifier, base, local_images)
            if img:
                images.setdefault(img['preview_url'], (label, identifier, img, preview))
    for label, images in groups.items():
        yield from images.values() or [(label, None, None, '暂无预览')]


def image_list(params, fetch, base, directory=None, local_images=None, asset_name=None, card=None):
    kind = params['library_type']
    subject, title = {1: ('character', '角色'), 2: ('scene', '场景'), 3: ('prop', '道具')}[kind]
    if kind == 1:
        query = {key: params[key] for key in ('project_id', 'page', 'page_size') if key in params}
        # Keep the existing explicit page boundaries; smaller automatic pages bound detail lookup time.
        query.setdefault('page_size', 50 if 'page' in query else 5)
        assets = list(character_details(fetch, query))
    else:
        assets = list(pages(fetch, 'asset image-list', params, subject + 'List', subject + 'Count'))
    if asset_name is not None:
        key = 'name' if kind == 1 else subject + '_name'
        assets = [asset for asset in assets if asset.get(key) == asset_name]
    # Templates retain the names of planned outfits even before a preview exists.
    outfits = {}
    if kind == 1 and assets:
        query = {'project_id': params['project_id'], 'asset_type': 1}
        for draft in pages(fetch, 'script asset-list', query, 'list', 'total'):
            outfits.setdefault(str(draft['asset_id']), []).extend(draft['appearances'])

    numbers = count(1)
    headers = ['图号', title + '序号', title, '类别或造型', 'media_id', '预览']
    lines = ['| ' + ' | '.join(headers) + ' |', '| ' + ' | '.join(['---'] * len(headers)) + ' |']
    previews_by_asset = []
    card_rows = []
    for asset_number, asset in enumerate(assets, 1):
        if kind == 1:
            asset_id, name = asset['character_id'], asset['name']
            rows = character_rows(asset, outfits.get(str(asset_id), []), base, local_images)
        else:
            asset_id = asset['id']
            name = asset.get(subject + '_name') or f'{title} #{asset_id}'
            rows = library_rows(asset, title, base, local_images)
        images = []
        previews_by_asset.append({'asset_id': asset_id, 'images': images})
        for label, identifier, img, preview in list(rows) or [(title, None, None, '暂无预览')]:
            number, visual = '—', preview
            identifier = identifier or '—'
            if img:
                number = img['image_number'] = next(numbers)
                images.append(img)
                visual = html_image(label, img)
            fields = [number, asset_number, name, label, identifier]
            card_rows.append((fields, visual))
            values = [cell(v) for v in fields]
            lines.append('| ' + ' | '.join([*values, preview]) + ' |')
    data = {
        'project_id': params['project_id'], 'library_type': kind, 'count': len(assets), 'previews': previews_by_asset,
        'markdown': '\n'.join(lines) if assets else (f'没有匹配的{title}。' if asset_name else '项目中暂无' + title + '。')}
    total_images = sum(len(group['images']) for group in previews_by_asset)
    unit = {1: '位', 2: '个', 3: '件'}[kind]
    data['markdown'] = f"### {title} · {len(assets)} {unit} · {total_images} 张图\n\n" + data['markdown']
    attach_gallery(data, f'项目 {params["project_id"]} · {asset_name or title}图片详情', headers, card_rows, directory,
                   f'查看全部 {total_images} 张{title}图片' if total_images else f'查看{title}清单',
                   reference=f'项目{params["project_id"]}{title}图片列表', card=card)
    return {'code': 200, 'message': 'ok', 'data': data}
