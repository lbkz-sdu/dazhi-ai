"""Upload local asset pictures with a per-object TOS authorization."""
import hashlib
import json
import os
import re
import tempfile
import urllib.parse
import urllib.request
from http.client import HTTPException
from pathlib import Path


def image_mime(header):
    if header.startswith(b'\x89PNG\r\n\x1a\n'):
        mime = 'image/png'
    elif header.startswith(b'\xff\xd8\xff'):
        mime = 'image/jpeg'
    elif header[:6] in (b'GIF87a', b'GIF89a'):
        mime = 'image/gif'
    elif header[:4] == b'RIFF' and header[8:12] == b'WEBP':
        mime = 'image/webp'
    else:
        raise ValueError('请选择 JPEG、PNG、WebP 或 GIF 图片')
    return mime


def image_info(stream):
    mime = image_mime(stream.read(16))
    stream.seek(0)
    digest = hashlib.sha256()
    for block in iter(lambda: stream.read(1024 * 1024), b''):
        digest.update(block)
    stream.seek(0)
    return {'mime': mime, 'sha256': digest.hexdigest()}


def upload_ref(data):
    """续办仅传已上传的对象地址。"""
    return {"image_url": data["image_url"]}


def upload_key(data):
    """从已上传地址恢复分镜文件编号，与 Open 的回执一致。"""
    return Path(data["image_url"]).stem


def save_credentials(result):
    if result['code'] != 200:
        return result
    data = result['data']
    data["image_url"] = data["url"]
    with tempfile.NamedTemporaryFile('w', prefix='xiaozhi-upload-', suffix='.json',
                                     encoding='utf-8', delete=False) as handle:
        json.dump(data, handle, ensure_ascii=False)
    return {'code': 200, 'message': '上传凭证已写入本机私有文件',
            'data': {'upload_id': data['upload_id'], 'object_key': data['object_key'], 'path': handle.name, **upload_ref(data)}}


def reference_files(bindings, prompt):
    """Resolve named mentions to the same ordinal positions used by ImageInfos."""
    files = {}
    for binding in bindings:
        alias, separator, filename = binding.partition('=')
        if not separator or not re.fullmatch(r'[\w.-]+', alias) or not filename:
            raise ValueError('参考图格式为 别名=文件路径，别名可用文字、数字、下划线、点或短横线')
        if alias in files:
            raise ValueError(f'参考图别名重复：@{alias}')
        path = Path(filename).expanduser().resolve()
        if not path.is_file():
            raise ValueError(f'未找到参考图：{path}')
        with path.open('rb') as stream:
            image_mime(stream.read(16))
        files[alias] = str(path)

    return files, reference_prompt(list(files), prompt, require_all=True)


def reference_prompt(aliases, prompt, require_all=False):
    """Number mentions by upload order, including references already written as 图片N."""
    positions = {alias: i for i, alias in enumerate(aliases, 1)}
    if len(positions) != len(aliases):
        raise ValueError('参考图别名重复')
    used = set()
    names = '|'.join(map(re.escape, sorted(aliases, key=len, reverse=True)))
    unknown_mention = r'|[\w{-]*' if require_all else ''
    mentions = (r'\{\{(?P<placeholder>[^{}]*)\}\}|'
                rf'@(?:\{{(?P<braced>[^{{}}]+)\}}|(?P<alias>{names})(?![a-zA-Z0-9_-]){unknown_mention})|'
                r'图片(?P<number>[0-9]+)|\{\{|\}\}')

    def mention(match):
        if match.group('number'):
            number = int(match.group('number'))
        else:
            alias = (match.group('placeholder') or match.group('braced') or match.group('alias') or '').strip()
            if alias not in positions:
                raise ValueError(f'无法绑定参考图：{match.group()}')
            number = positions[alias]
        if not 1 <= number <= len(aliases):
            raise ValueError(f'参考图编号超出范围：图片{number}')
        used.add(number)
        # Keep a mention distinct from the following text, including literal digits.
        end = match.end()
        separator = ' ' if end < len(prompt) and prompt[end].isalnum() else ''
        return f'图片{number}' + separator

    resolved = re.sub(mentions, mention, prompt)
    if not used and len(aliases) == 1:
        return '图片1 ' + resolved
    if require_all and len(used) != len(aliases):
        missing = [alias for alias, number in positions.items() if number not in used]
        raise ValueError('提示词缺少参考图引用：' + '、'.join('@' + alias for alias in missing))
    return resolved


def put_image(path, project, call, opener, credentials_only=False):
    file = Path(path).expanduser()
    if not file.is_file():
        raise ValueError('未找到本地图片文件')
    with file.open('rb') as stream:
        result = call('upload sign', {'project_id': project, **image_info(stream)})
        if result['code'] != 200:
            return result
        if credentials_only:
            return save_credentials(result)
        data = result['data']
        url = urllib.parse.urlsplit(data['url'])
        if (url.scheme != 'https' or not url.hostname or url.username is not None
                or url.netloc != data['headers'].get('Host')):
            raise ValueError('上传凭证未提供有效的 HTTPS 对象桶地址')
        headers = {**data['headers'], 'Content-Length': str(os.fstat(stream.fileno()).st_size)}
        req = urllib.request.Request(data['url'], method='PUT', data=stream, headers=headers)
        try:
            with opener.open(req, timeout=120) as response:
                if not 200 <= response.getcode() < 300:
                    raise ValueError('对象桶未确认上传')
        except (OSError, HTTPException, ValueError) as error:
            return {'code': 502, 'message': 'TOS 上传未确认成功', 'data': {
                'upload_id': data['upload_id'], 'http_status': getattr(error, 'code', None)}}
    ref = {"image_url": data["url"]}
    return {'code': 200, 'data': {**ref, 'object_key': data['object_key']}}


def upload(path, params, credentials_only, call, opener):
    if not credentials_only:
        if params['kind'] not in ('character', 'appearance', 'prop', 'scene'):
            raise ValueError('kind 请选择 character、appearance、prop 或 scene')
        if ('asset_id' in params) == ('draft_id' in params):
            raise ValueError('请提供 --asset-id 或 --draft-id 其中之一')
        if (params['kind'] == 'appearance') != ('label' in params):
            raise ValueError('仅角色造型图需要 --label 造型标签')
    result = put_image(path, params['project_id'], call, opener, credentials_only)
    if result['code'] != 200 or credentials_only:
        return result
    data = result['data']
    target = dict(params, **upload_ref(data))
    result = call('upload finish', target)
    if result['code'] != 200:
        result['data'] = {'finish_parameters': target, 'details': result.get('data')}
    else:
        from image_preview import cached_thumbnail
        cached_thumbnail(result['data'].get('media_id'), data['object_key'], Path(path).expanduser())
    return result
