"""Export image query results to local files without passing a CLI session to media hosts."""
from contextlib import closing
import fcntl
import filecmp
import hashlib
from http.client import HTTPException
import os
from pathlib import Path
import re
import sqlite3
import tempfile
from urllib.error import HTTPError
from urllib.parse import unquote, urlsplit, urlunsplit

from image_preview import media_url
from local_images import image_mime
from smartclip_download import save_file


def project_original(image):
    # Project image-list wraps the original URL in the preview page fragment.
    preview = urlsplit(media_url(image.get('preview_url')))
    if preview.path.endswith('/cli/v1/image-preview'):
        return media_url(unquote(preview.fragment))
    return ''


def image_rows(reply):
    if not isinstance(reply, dict) or reply.get('code') != 200:
        raise ValueError('请提供一次成功查询返回的完整 JSON')
    data = reply.get('data')
    view = reply.get('media_view') or {}
    if isinstance(view.get('images'), list):
        for item in view['images']:
            yield item, media_url(item.get('url'))
    elif isinstance(data, dict) and isinstance(data.get('previews'), list):
        for group in data['previews']:
            for item in group['images']:
                yield dict(item, asset_id=group.get('asset_id')), project_original(item)
    elif isinstance(data, dict) and isinstance(data.get('characters'), list):
        for group in data['characters']:
            for item in group['images']:
                yield dict(item, character_id=group.get('character_id')), media_url(item.get('media_url'))
    elif isinstance(data, dict) and isinstance(data.get('list'), list):
        for item in data['list']:
            if not isinstance(item, dict) or not {'media_url', 'thumbnail_url', 'image_number'}.intersection(item):
                raise ValueError('查询结果不是图片列表')
            yield item, media_url(item.get('media_url'), item.get('domain') or '')
    else:
        raise ValueError('结果中没有可下载的图片列表')


def image_extension(header):
    if header.startswith(b'BM'):
        return 'bmp'
    if header[4:8] == b'ftyp' and (header[8:12] in (b'avif', b'avis') or
                                     any(header[i:i + 4] in (b'avif', b'avis') for i in range(16, len(header), 4))):
        return 'avif'
    try:
        mime = image_mime(header)
    except ValueError as error:
        raise ValueError('下载内容不是受支持的图片（JPEG、PNG、GIF、WebP、BMP 或 AVIF）') from error
    return 'jpg' if mime == 'image/jpeg' else mime.removeprefix('image/')


def save_image(url, directory, headers):
    # Publish complete bytes only. Equal content has the same name on retries and concurrent runs.
    with tempfile.TemporaryDirectory(dir=directory) as work:
        raw = Path(work) / 'image'
        response = save_file(url, raw, headers)
        digest = hashlib.sha256()
        with raw.open('rb') as stream:
            extension = image_extension(stream.read(64))
            stream.seek(0)
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                digest.update(block)
        target = directory / f'{digest.hexdigest()}.{extension}'
        try:
            os.link(raw, target)
        except FileExistsError:
            if target.is_symlink() or not target.is_file() or not filecmp.cmp(raw, target, shallow=False):
                raise ValueError('目标文件已存在且内容不符')
        return target, response


def default_download_dir():
    cli_root = Path(__file__).resolve().parents[1]
    # Installed layout: <plugin>/skills/xiaozhi/cli; the standalone CLI lives at <repo>/cli.
    plugin_root = cli_root.parent.parent
    if cli_root.parent.name == 'skills' and (plugin_root / '.codex-plugin/plugin.json').is_file():
        return plugin_root / 'downloads/images'
    return cli_root / 'downloads/images'


def resource_key(url):
    parts = urlsplit(url)
    # Preserve transformations and object versions; only signing parameters may rotate.
    fields = parts.query.split('&')
    stable_query = '&'.join(field for field in fields
                            if not field.lower().startswith(('x-tos-signature=', 'x-tos-date=', 'x-tos-expires=',
                                                            'x-amz-signature=', 'x-amz-date=', 'x-amz-expires=')))
    identity = urlunsplit((parts.scheme, parts.netloc, parts.path, stable_query, ''))
    return hashlib.sha256(identity.encode()).hexdigest()


def cached_image(db, directory, url, key):
    # Only validators captured alongside these exact bytes can authorize a 304 cache hit.
    lock_dir = directory / '.image-locks'
    lock_dir.mkdir(exist_ok=True)
    with (lock_dir / key).open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        row = db.execute('SELECT filename, size, etag, modified FROM http_images WHERE key = ?', (key,)).fetchone()
        headers = {}
        if row and re.fullmatch(r'[0-9a-f]{64}\.(png|jpg|gif|webp|bmp|avif)', row[0]):
            target = directory / row[0]
            if not target.is_symlink() and target.is_file() and target.stat().st_size == row[1]:
                if row[2]:
                    headers['If-None-Match'] = row[2]
                elif row[3]:
                    headers['If-Modified-Since'] = row[3]
        try:
            target, response = save_image(url, directory, headers)
        except HTTPError as error:
            with error:
                if error.code == 304 and headers:
                    return str(target)
                raise
        with db:
            db.execute(
                'INSERT OR REPLACE INTO http_images (key, filename, size, etag, modified) VALUES (?, ?, ?, ?, ?)',
                (key, target.name, target.stat().st_size, response.get('ETag'), response.get('Last-Modified')),
            )
        return str(target)


def download_images(reply, directory=None):
    try:
        rows = list(image_rows(reply))
    except (AttributeError, KeyError, TypeError) as error:
        raise ValueError('图片查询结果格式无效') from error
    directory = (directory or default_download_dir()).resolve()
    files, errors = [], []
    if rows:
        directory.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(directory / '.image-index.sqlite3', timeout=120)) as db:
            db.execute('CREATE TABLE IF NOT EXISTS http_images (key TEXT PRIMARY KEY, filename TEXT, size INTEGER, '
                       'etag TEXT, modified TEXT)')
            checked = {}
            for item, url in rows:
                record = {key: item[key] for key in ('image_number', 'media_id', 'asset_id', 'character_id', 'id')
                          if key in item}
                source = 'original' if url else 'thumbnail'
                url = url or media_url(item.get('thumbnail_url'), item.get('domain') or '')
                try:
                    if not url:
                        raise ValueError('查询结果缺少可下载的远程图片地址')
                    key = resource_key(url)
                    if key not in checked:
                        checked[key] = cached_image(db, directory, url, key)
                    path = checked[key]
                    files.append(dict(record, local_path=path, source=source))
                except (OSError, ValueError, HTTPException, sqlite3.Error) as error:
                    errors.append(dict(record, message=str(error)))
    return {'code': 409 if errors else 200, 'message': '部分或全部下载未完成' if errors else '下载完成',
            'data': {'output_dir': str(directory), 'files': files, 'errors': errors}}
