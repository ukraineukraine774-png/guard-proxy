#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
guard_proxy —— 只服务一个域名的 HTTP 代理
作用：拦截 http://jiazhang.qq.com/... 的明文请求，返回 302 并注入 oldMan=1
      对 https 的 CONNECT 做透明转发（只放行 *.qq.com）

零依赖，只要 Python 3.7+
"""
import asyncio, base64, hmac, logging, os, sys
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode

LISTEN_HOST = os.environ.get('LISTEN_HOST', '0.0.0.0')
LISTEN_PORT = int(os.environ.get('LISTEN_PORT', '8080'))

# 只拦截这个域名
WATCH_HOST   = os.environ.get('WATCH_HOST', 'jiazhang.qq.com')
# 只有路径命中这个才注入参数，其余路径仅做 http->https 升级
WATCH_PATH   = os.environ.get('WATCH_PATH', 'guide.html')
# CONNECT 放行后缀
ALLOW_SUFFIX = tuple(x for x in os.environ.get('ALLOW_SUFFIX', '.qq.com').split(',') if x)
# 注入的参数
INJECT_KEY   = os.environ.get('INJECT_KEY', 'oldMan')
INJECT_VAL   = os.environ.get('INJECT_VAL', '1')
# 上游超时
UPSTREAM_TIMEOUT = float(os.environ.get('UPSTREAM_TIMEOUT', '15'))
# 代理认证：留空则不校验
PROXY_USER = os.environ.get('PROXY_USER', '').strip()
PROXY_PASS = os.environ.get('PROXY_PASS', '').strip()
# 日志
LOG_LEVEL = os.environ.get('LOG_LEVEL', 'INFO').upper()

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format='%(asctime)s %(levelname)s %(message)s',
)
log = logging.getLogger('guard')


def check_auth(header_lines) -> bool:
    """校验 Proxy-Authorization: Basic xxx"""
    if not PROXY_USER:
        return True
    for line in header_lines:
        if line.lower().startswith('proxy-authorization:'):
            val = line.split(':', 1)[1].strip()
            if not val.lower().startswith('basic '):
                return False
            try:
                raw = base64.b64decode(val[6:].strip()).decode('utf-8', 'replace')
            except Exception:
                return False
            u, _, pw = raw.partition(':')
            return hmac.compare_digest(u, PROXY_USER) and hmac.compare_digest(pw, PROXY_PASS)
    return False


def need_auth_response() -> bytes:
    return http_response(
        '407 Proxy Authentication Required',
        'auth required',
        'Proxy-Authenticate: Basic realm="guard"\r\n',
    )


def build_redirect(raw_uri: str, inject: bool = True) -> str:
    """把 http:// 升级到 https://；inject=True 时注入 oldMan=1"""
    parts = urlsplit(raw_uri)
    q = parse_qsl(parts.query, keep_blank_values=True)
    if inject and not any(k == INJECT_KEY for k, _ in q):
        q.append((INJECT_KEY, INJECT_VAL))
    new_query = urlencode(q)
    return urlunsplit(('https', parts.netloc, parts.path, new_query, parts.fragment))


def http_response(status_line: str, body: str = '', extra: str = '') -> bytes:
    b = body.encode('utf-8')
    head = (
        f'HTTP/1.1 {status_line}\r\n'
        f'{extra}'
        'Content-Type: text/plain; charset=utf-8\r\n'
        f'Content-Length: {len(b)}\r\n'
        'Connection: close\r\n\r\n'
    )
    return head.encode('latin1') + b


async def relay(reader, writer):
    try:
        while True:
            data = await reader.read(65536)
            if not data:
                break
            writer.write(data)
            await writer.drain()
    except Exception:
        pass
    finally:
        try:
            writer.close()
        except Exception:
            pass


async def handle_plain(reader, writer, method, uri, headers):
    """普通 HTTP 请求（代理格式，uri 是绝对地址）"""
    try:
        parts = urlsplit(uri)
        host = parts.netloc.split(':')[0].lower()
    except Exception:
        host = ''

    if host == WATCH_HOST.lower():
        path = urlsplit(uri).path
        inject = WATCH_PATH in path
        target = build_redirect(uri, inject=inject)
        tag = 'HIT+INJECT' if inject else 'HIT+UPGRADE'
        log.info('%s 302 %s -> %s', tag, uri[:90], target[:120])
        writer.write(http_response(
            '302 Found',
            f'redirecting to {target}',
            f'Location: {target}\r\nCache-Control: no-store\r\n',
        ))
        await writer.drain()
        return

    # 其他 http 请求：不放行（这个代理只为这一个域名存在）
    log.info('MISS 403 %s', uri[:90])
    writer.write(http_response('403 Forbidden', 'only %s is served' % WATCH_HOST))
    await writer.drain()


async def handle_connect(reader, writer, authority):
    """CONNECT 隧道，只放行白名单后缀"""
    host, _, port = authority.rpartition(':')
    if not host:
        host, port = authority, '443'
    host_l = host.lower()

    if not any(host_l.endswith(sfx) or host_l == sfx.lstrip('.') for sfx in ALLOW_SUFFIX):
        log.info('CONNECT 403 %s', authority)
        writer.write(http_response('403 Forbidden', 'blocked'))
        await writer.drain()
        return

    try:
        up_r, up_w = await asyncio.wait_for(
            asyncio.open_connection(host, int(port)), timeout=UPSTREAM_TIMEOUT
        )
    except Exception as e:
        log.warning('CONNECT upstream fail %s: %s', authority, e)
        writer.write(http_response('502 Bad Gateway', 'upstream unreachable'))
        await writer.drain()
        return

    log.info('CONNECT 200 %s', authority)
    writer.write(b'HTTP/1.1 200 Connection Established\r\n\r\n')
    await writer.drain()

    await asyncio.gather(
        relay(reader, up_w),
        relay(up_r, writer),
        return_exceptions=True,
    )


async def handle_client(reader, writer):
    peer = writer.get_extra_info('peername')
    try:
        header_blob = b''
        while b'\r\n\r\n' not in header_blob:
            chunk = await asyncio.wait_for(reader.read(8192), timeout=20)
            if not chunk:
                return
            header_blob += chunk
            if len(header_blob) > 65536:
                return

        head, _, _rest = header_blob.partition(b'\r\n\r\n')
        lines = head.decode('latin1').split('\r\n')
        try:
            method, uri, _ver = lines[0].split(' ', 2)
        except ValueError:
            writer.write(http_response('400 Bad Request', 'bad request line'))
            await writer.drain()
            return

        hdrs = lines[1:]
        if not check_auth(hdrs):
            log.info('AUTH 407 %s', (peer or ('?',))[0])
            writer.write(need_auth_response())
            await writer.drain()
            return

        if method.upper() == 'CONNECT':
            await handle_connect(reader, writer, uri)
        else:
            await handle_plain(reader, writer, method, uri, hdrs)
    except asyncio.TimeoutError:
        pass
    except Exception as e:
        log.debug('client err %s: %s', peer, e)
    finally:
        try:
            writer.close()
            await writer.wait_closed()
        except Exception:
            pass


async def main():
    server = await asyncio.start_server(handle_client, LISTEN_HOST, LISTEN_PORT)
    addrs = ', '.join(str(s.getsockname()) for s in server.sockets)
    log.info('guard_proxy 监听 %s  拦截=%s/*%s*  注入=%s=%s  放行=%s  认证=%s',
             addrs, WATCH_HOST, WATCH_PATH, INJECT_KEY, INJECT_VAL, ALLOW_SUFFIX,
             'ON(' + PROXY_USER + ')' if PROXY_USER else 'OFF')
    async with server:
        await server.serve_forever()


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(0)
