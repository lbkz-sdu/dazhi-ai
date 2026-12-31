"""Build chat tables from the formal project image libraries."""
from html import escape
from itertools import count

from card_delivery import IMAGE_PAGE_SIZE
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
        if identifier not in seen and matches_asset(role, 'character', params):
            seen.add(identifier)
            yield role


def matches_asset(asset, subject, params):
    """在生成缓存、缩略图和下载清单前复核项目图片查询的目标。"""
    role = subject == 'character'
    name = asset.get('name' if role else subject + '_name')
    identifier = asset.get('character_id' if role else 'id')
    if 'asset_name' in params and str(name or '').strip() != params['asset_name']:
        return False
    if 'asset_id' in params and str(identifier) != str(params['asset_id']):
        return False
    if 'media_id' in params:
        key = 'images' if role else 'media_list'
        asset[key] = [item for item in asset.get(key) or []
                      if str(item.get('media_id') or item.get('id')) == str(params['media_id'])]
        return bool(asset[key])
    return True


def media_preview(media, asset, label, identifier, base, local_images):
    urls, preview = list_preview(label, media.get('media_url'), base, media.get('domain') or
                                 asset.get('domain') or '', media.get('thumbnail_url'), identifier, local_images)
    img = dict(urls, label=label, media_id=identifier) if urls['preview_url'] else None
    return img, preview


def character_rows(role, drafts, base, local_images):
    prefix = role['name'] + '-'
    planned = {'头像': ''}
    for draft in drafts:
        planned['头像'] = (draft.get('face_prompt') or '').strip() or planned['头像']
        for outfit in draft['appearances']:
            label = outfit.get('label') or '第{}套'.format(outfit.get('outfit_number') or outfit['outfit_id'])
            planned[label.removeprefix(prefix)] = (outfit.get('image_prompt') or '').strip()

    labels = set()
    for media in role['images']:
        label = (media.get('label') or '角色图').removeprefix(prefix)
        label = '头像' if label == '主视觉' else label
        labels.add(label)
        identifier = media.get('media_id')
        img, preview = media_preview(media, role, label, identifier, base, local_images)
        prompt = (media.get('prompt') or '').strip()
        if not prompt and planned.get(label):
            prompt = '草稿提示词：' + planned[label]
        yield label, prompt or '暂无提示词', img, preview
    for label, prompt in planned.items():
        if label not in labels:
            yield label, prompt or '暂无提示词', None, '暂无预览（角色详情中无图片）'


def library_rows(asset, title, drafts, base, local_images):
    prompts = {(d.get('image_prompt') or '').strip() for d in drafts}
    prompts.discard('')
    fallback = '暂无提示词'
    if len(prompts) == 1:
        fallback = '草稿提示词：' + prompts.pop()
    elif (asset.get('prompt') or '').strip():
        fallback = '资产提示词：' + asset['prompt'].strip()
    groups = {}
    for media in asset.get('media_list') or []:
        label = str(media.get('ai_media_second_type') or title + '图')
        images = groups.setdefault(label, {})
        if str(media.get('stats')) == '1':
            identifier = media.get('media_id') or media.get('id')
            img, preview = media_preview(media, asset, label, identifier, base, local_images)
            if img:
                prompt = (media.get('prompt') or '').strip() or fallback
                images.setdefault(img['preview_url'], (label, prompt, img, preview))
    if not groups:
        yield title, fallback, None, '暂无预览'
    for label, images in groups.items():
        yield from images.values() or [(label, fallback, None, '暂无预览')]


def image_list(params, fetch, base, directory=None, local_images=None, asset_name=None, card=None, *, project_name="当前项目"):
    if asset_name is not None:
        params = dict(params, asset_name=asset_name)
    asset_name = params.get('asset_name')
    focused = any(key in params for key in ('asset_name', 'asset_id', 'media_id'))
    kind = params['library_type']
    subject, title = {1: ('character', '角色'), 2: ('scene', '场景'), 3: ('prop', '道具')}[kind]
    if kind == 1:
        query = {key: params[key] for key in ('project_id', 'page', 'page_size', 'asset_id', 'asset_name', 'media_id')
                 if key in params}
        # Keep the existing explicit page boundaries; smaller automatic pages bound detail lookup time.
        query.setdefault('page_size', 50 if 'page' in query else 5)
        assets = list(character_details(fetch, query))
    else:
        assets = [asset for asset in pages(fetch, 'asset image-list', params, subject + 'List', subject + 'Count')
                  if matches_asset(asset, subject, params)]
    if focused and len(assets) > 1:
        ids = [asset['character_id' if kind == 1 else 'id'] for asset in assets]
        return {'code': 409, 'message': '匹配多个资产，请指定资产编号。', 'data': {'asset_ids': ids}}
    drafts = {}
    if assets:
        query = {'project_id': params['project_id'], 'library_type': kind}
        if focused:
            # 仅查询已确认属于本次结果的正式资产对应的草稿，保留缺图时的提示词。
            query['asset_id'] = assets[0]['character_id' if kind == 1 else 'id']
        if kind == 2:
            # The scene endpoint returns the complete tree; total counts leaves, not pages.
            tree = fetch('asset draft-list', query)['list']
            draft_rows = (leaf for location in tree for area in location['children'] for leaf in area['children'])
        else:
            draft_rows = pages(fetch, 'asset draft-list', query, 'list', 'total')
        for draft in draft_rows:
            drafts.setdefault(str(draft['asset_id']), []).append(draft)

    numbers = count(1)
    headers = ['图号', title, '类别或造型' if kind == 1 else '类别', '提示词', '预览']
    lines = ['| ' + ' | '.join(headers) + ' |', '| ' + ' | '.join(['---'] * len(headers)) + ' |']
    previews_by_asset = []
    card_rows = []
    for asset in assets:
        if kind == 1:
            asset_id, name = asset['character_id'], asset['name']
            rows = character_rows(asset, drafts.get(str(asset_id), []), base, local_images)
        else:
            asset_id = asset['id']
            name = asset.get(subject + '_name') or f'{title} #{asset_id}'
            rows = library_rows(asset, title, drafts.get(str(asset_id), []), base, local_images)
        images = []
        previews_by_asset.append({'asset_id': asset_id, 'images': images})
        for label, prompt, img, preview in rows:
            # 点名单张图片时不补齐其他造型或缺图占位行。
            if 'media_id' in params and not img:
                continue
            number, visual = '—', preview
            if img:
                number = img['image_number'] = next(numbers)
                images.append(img)
                visual = html_image(label, img)
            fields = [number, name, label, prompt]
            card_rows.append((fields, visual))
            values = [cell(v) for v in fields]
            lines.append('| ' + ' | '.join([*values, preview]) + ' |')
    if focused and not card_rows:
        return {'code': 404, 'message': '未找到指定的' + title + '或图片，请核对名称或编号。', 'data': None}
    data = {
        'project_id': params['project_id'], 'project_name': project_name, 'library_type': kind, 'count': len(assets), 'previews': previews_by_asset,
        'markdown': '\n'.join(lines) if assets else (f'没有匹配的{title}。' if asset_name else '项目中暂无' + title + '。')}
    total_images = sum(len(group['images']) for group in previews_by_asset)
    unit = {1: '位', 2: '个', 3: '件'}[kind]
    data['markdown'] = f"### {escape(cell(project_name))} · {title} · {len(assets)} {unit} · {total_images} 张图\n\n" + data['markdown']
    attach_gallery(data, f'{project_name} · {asset_name or title}图片详情', headers, card_rows, directory,
                   f'查看全部 {total_images} 张{title}图片' if total_images else f'查看{title}清单',
                   reference=f'本次{title}图片列表', card=card, page_size=IMAGE_PAGE_SIZE)
    return {'code': 200, 'message': 'ok', 'data': data}
