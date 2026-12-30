"""Collect project character details and publish the appearance selection card."""
import json
from itertools import count
from pathlib import Path

from card_delivery import card_script, card_css, card_delivery, open_card
from image_preview import media_url
from project_images import character_details


def character_images(params, fetch, directory=None, *, project_name="当前项目"):
    project = params['project_id']
    characters = []
    numbers = count(1)
    for row in character_details(fetch, {'page_size': 5, **params}):
        domain = row.get('domain') or ''
        for item in row['images']:
            item['media_url'] = media_url(item['media_url'], domain)
            item['thumbnail_url'] = media_url(item.get('thumbnail_url'), domain) or item['media_url']
            item['image_number'] = next(numbers) if item['thumbnail_url'] else None
        portrait = next((i for i in row['images'] if i['label'] in ('头像', '主视觉')), {})
        row['cover'] = (row['images'][0]['thumbnail_url'] if 'media_id' in params else
                        portrait.get('thumbnail_url') or media_url(row.get('cover'), domain))
        characters.append(row)
    if any(key in params for key in ('asset_name', 'asset_id', 'media_id')):
        if not characters:
            return {'code': 404, 'message': '未找到指定的角色或图片。', 'data': None}
        if len(characters) > 1:
            return {'code': 409, 'message': '匹配多个角色，请指定角色资产编号。',
                    'data': {'asset_ids': [row['character_id'] for row in characters]}}
    data = {'project_id': project, 'project_name': project_name, 'characters': characters}
    directory = directory or Path.home() / '.local/share/lbkz-ai/image-previews'
    template = Path(__file__).with_name('character_picker.html').read_text(encoding='utf-8')
    pager = Path(__file__).with_name('list_pager.js').read_text(encoding='utf-8')
    with open_card(directory, 'character-picker') as card:
        data['picker_id'] = Path(card.name).stem
        config = json.dumps(data, ensure_ascii=False).replace('<', r'\u003c')
        card.write(template.replace("__CARD_CSS__", card_css()).replace("__STUDIO__", card_script()).replace('__PAGER__', pager).replace('__CONFIG__', config))
    data.update(card_delivery(card.name))
    data['markdown'] = data['card_markdown']
    return {'code': 200, 'message': 'ok', 'data': data}
