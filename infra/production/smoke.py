#!/usr/bin/env python3
"""Verify the public MVP over HTTPS. Two single-skill export jobs exercise the worker."""
import argparse
import csv
import hashlib
import html
import io
import json
import sys
import time
from datetime import datetime, timezone
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def require(condition, message):
    if not condition:
        raise ValueError(message)


def verify(base, edition, report):
    def request(path, *, payload=None, query=None, status=200, headers=None):
        if query:
            path += '?' + urlencode(query)
        data = None if payload is None else json.dumps(payload).encode()
        req = Request(base + path, data=data, headers={
            'User-Agent': 'curriculos-abertos-release-smoke/1',
            'Content-Type': 'application/json', **(headers or {})})
        try:
            response = urlopen(req, timeout=30)
        except HTTPError as exc:
            response = exc
        with response:
            require(response.status == status, f'{path}: HTTP {response.status}, expected {status}')
            body = response.read(8 * 1024 * 1024 + 1)
            require(len(body) <= 8 * 1024 * 1024, f'{path}: exceeded 8 MiB')
            return response.headers, body

    def api(path, **kwargs):
        return json.loads(request(path, **kwargs)[1])

    def check_edition(result):
        require(result.get('publication') == edition, 'Unexpected publication')
        return result

    def content(path, terms, query=None):
        headers, body = request(path, query=query)
        text = html.unescape(body.decode())
        require('text/html' in headers['Content-Type'] and all(term in text for term in terms),
                f'{path}: missing expected HTML content')

    require(api('/api/health')['status'] == 'ok', 'Liveness failed')
    ready = check_edition(api('/api/ready'))
    require(all(ready.get(k) == 'ok' for k in ('database', 'worker')) and ready['status'] == 'ready',
            'Application not ready')
    report['ready'] = ready
    pin = {'publication': edition}
    rr_id = 'rr-ef-000421'
    rr_filters = {**pin, 'uf': 'RR', 'stage': 'EF', 'q': 'EF06LE01', 'component': 'Língua Espanhola'}
    search = check_edition(api('/api/v1/aprendizagens', query={**rr_filters, 'limit': 5}))
    require(search['total'] == 1 and search['data'][0]['id'] == rr_id, 'RR exact search mismatch')
    rows = [(search['data'][0]['id'], 'EF06LE01', 'Língua Espanhola', 304),
            ('to-ef-000257', 'EF04LP14-TO', 'Língua Portuguesa', 118)]
    report['curriculum_details'] = []
    for item_id, code, component, page in rows:
        detail = check_edition(api('/api/v1/aprendizagens/' + item_id, query=pin))['data']
        require(detail['code'] == code and any(p.get('component') == component for p in detail['positions']),
                f'{item_id}: wrong component or code')
        source_id = detail['source_id']
        require(any(e.get('source_id') == source_id and e.get('page') == page for e in detail['evidence']),
                f'{item_id}: missing source page')
        source = check_edition(api('/api/v1/fontes/' + source_id, query=pin))['data']
        require(source['id'] == source_id and bool(source['title']), f'{item_id}: source unavailable')
        content('/aprendizagens/' + item_id, [code, detail['text'][:35], component], pin)
        report['curriculum_details'].append({'id': item_id, 'source': source_id, 'page': page})
    content('/buscar', ['Buscar aprendizagens', '/aprendizagens/' + rr_id], rr_filters)

    ufs = ['SP', 'PE', 'MG']
    compared = check_edition(api('/api/v1/comparacoes', payload={**pin, 'ufs': ufs, 'stage': 'EF', 'limit': 1}))
    columns = compared['data']['columns']
    require([c['uf'] for c in columns] == ufs and all(c['items'] for c in columns),
            'Three-state comparison failed')
    report['comparison'] = ufs

    mcp_headers = {'Accept': 'application/json, text/event-stream', 'MCP-Protocol-Version': '2025-11-25'}
    def rpc(identifier, method, params):
        value = api('/mcp', headers=mcp_headers, payload={'jsonrpc': '2.0', 'id': identifier,
                                                         'method': method, 'params': params})
        require(value.get('id') == identifier and 'result' in value, f'MCP {method} failed')
        return value['result']

    init = rpc(1, 'initialize', {'protocolVersion': '2025-11-25', 'capabilities': {},
                                 'clientInfo': {'name': 'release-smoke', 'version': '1'}})
    mcp_headers['MCP-Protocol-Version'] = init['protocolVersion']
    request('/mcp', headers=mcp_headers, status=202,
            payload={'jsonrpc': '2.0', 'method': 'notifications/initialized'})
    tool = rpc(2, 'tools/call', {'name': 'buscar_aprendizagens', 'arguments': {**rr_filters, 'limit': 5}})
    require(not tool.get('isError') and tool['structuredContent'] == search, 'REST/MCP results differ')
    report['mcp_protocol'] = init['protocolVersion']

    content('/admin', ['type="password"', 'Entrar na curadoria'])
    require(api('/api/admin/overview', status=401)['error']['code'] == 'authentication_required',
            'Anonymous admin request not gated')
    report['admin_anonymous'] = 401

    report['exports'] = []
    for fmt in ('json', 'csv'):
        job = check_edition(api('/api/v1/exportacoes', status=202, payload={**rr_filters, 'format': fmt}))
        path = '/api/v1/exportacoes/' + job['id']
        deadline = time.monotonic() + 120
        while True:
            state = check_edition(api(path))
            if state['status'] == 'succeeded':
                break
            require(state['status'] != 'failed' and time.monotonic() < deadline, f"{fmt}: {state['status']}")
            time.sleep(2)
        require(state['download_url'] == path + '/arquivo', 'Wrong download URL')
        headers, body = request(state['download_url'])
        digest = hashlib.sha256(body).hexdigest()
        require(headers.get('X-Data-Publication') == edition and digest == state['sha256'],
                f'{fmt}: download publication or digest mismatch')
        if fmt == 'json':
            bundle = json.loads(body)
            manifest = bundle['export_manifest']
            items = bundle['items']
        else:
            records = list(csv.DictReader(io.StringIO(body.decode('utf-8-sig'))))
            manifest = json.loads(next(r['payload_json'] for r in records if r['record_type'] == 'manifest'))
            items = [json.loads(r['payload_json']) for r in records if r['record_type'] == 'item']
        require(manifest['publication'] == edition and manifest['matched_item_count'] == 1
                and any(r['id'] == rr_id and r['code'] == 'EF06LE01' for r in items),
                f'{fmt}: incorrect export contents')
        report['exports'].append({'format': fmt, 'id': job['id'], 'sha256': digest, 'bytes': len(body)})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', required=True)
    parser.add_argument('--edition', required=True)
    args = parser.parse_args()
    report = {'started_at': datetime.now(timezone.utc).isoformat(), 'base_url': args.base_url,
              'edition': args.edition, 'passed': False}
    try:
        verify(args.base_url.rstrip('/'), args.edition, report)
        report['passed'] = True
    except Exception as exc:
        report['error'] = str(exc)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
