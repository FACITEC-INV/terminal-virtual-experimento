"""Diagnose the original synchronization GET request without sending readings."""
import json
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from main import ROOT, load_config, confined


def main():
    c = load_config(ROOT / 'config.json')
    token = ''
    for line in (ROOT / '.env').read_text(encoding='utf-8-sig').splitlines():
        if line.startswith('DEVICE_TOKEN='):
            token = line.split('=', 1)[1].strip().strip('"').strip("'")
    if not token:
        raise SystemExit('DEVICE_TOKEN is empty')
    url = c['base_url'].rstrip('/') + c['url_consulta'] + '/' + c['dispositivo_id']
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    opener = urllib.request.build_opener(NoRedirect)
    def safe_text(value):
        text = str(value).replace(token, '[REDACTED]')
        text = re.sub(r'(?i)Bearer\s+\S+', 'Bearer [REDACTED]', text)
        text = re.sub(r'[A-Za-z0-9_-]{20,}(?:\.[A-Za-z0-9_-]+)*', '[REDACTED]', text)
        return text[:500]
    results = []
    for authenticated in (False, True):
        headers = {'Authorization': 'Bearer ' + token} if authenticated else {}
        record = {'timestamp': datetime.now(timezone.utc).isoformat(), 'url': url,
                  'authenticated': authenticated}
        started = time.perf_counter()
        try:
            request = urllib.request.Request(url, headers=headers, method='GET')
            try:
                response = opener.open(request, timeout=30)
            except urllib.error.HTTPError as error:
                response = error
            with response:
                record['http_status'] = response.code
                record['content_type'] = response.headers.get('Content-Type')
                raw = response.read(1024*1024)
            try:
                body = json.loads(raw)
            except (ValueError, UnicodeError):
                body = None
            record['json_object'] = isinstance(body, dict)
            if isinstance(body, dict):
                record['success'] = body.get('success')
                for key in ('message', 'mensaje', 'error'):
                    value = body.get(key)
                    if isinstance(value, (str, int, bool)):
                        record[key] = safe_text(value)
                data = body.get('response')
                if isinstance(data, dict):
                    record['response'] = {key: safe_text(data[key]) for key in
                        ('ultimaConexion', 'intervaloActualizacion', 'dispositivoId') if key in data}
            record['handshake_ok'] = (record['http_status'] == 200 and isinstance(body, dict)
                                      and body.get('success') is True and isinstance(body.get('response'), dict))
        except Exception as error:
            record['exception'] = type(error).__name__
        record['latency_ms'] = (time.perf_counter()-started)*1000
        results.append(record)
        print(json.dumps(record, ensure_ascii=False))
    directory = confined(c['results']) / ('handshake_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ'))
    directory.mkdir(parents=True)
    (directory / 'handshake.json').write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding='utf-8')
    print('Diagnostics:', directory)


if __name__ == '__main__':
    main()
