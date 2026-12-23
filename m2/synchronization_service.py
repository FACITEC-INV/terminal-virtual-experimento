import json
import time
import urllib.error
import urllib.request
from utils.experimental_logger import now


def post(url, token, payload, timeout):
    request = urllib.request.Request(url, data=payload.encode('utf-8'),
        headers={'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'}, method='POST')
    # Never follow redirects carrying credentials to another origin.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    try:
        response = urllib.request.build_opener(NoRedirect).open(request, timeout=timeout)
    except urllib.error.HTTPError as error:
        response = error
    with response:
        status = response.code
        raw = response.read(1024 * 1024)
    try:
        body = json.loads(raw)
    except (ValueError, UnicodeError):
        body = None
    return status, body


class Synchronization:
    def __init__(self, config, db, logger, token, env_path):
        self.config, self.db, self.logger = config, db, logger
        self.token, self.env_path = token, env_path

    def once(self):
        c = self.config
        batch, created = self.db.batch(c['dispositivo_id'], c['batch_limit'])
        if not batch:
            return
        identifier = batch['id']
        if created:
            self.logger.event('batch_created', batch=identifier)
        readings = json.loads(batch['payload'])['lecturas']
        attempt = self.db.attempt(identifier)
        self.logger.event('send' if attempt == 1 else 'retry', batch=identifier, attempt=attempt)
        started = now()
        record = dict(attempt_timestamp=started, device=c['dispositivo_id'], batch=identifier,
                      attempt=attempt, count=len(readings), first=readings[0]['fecha'], last=readings[-1]['fecha'],
                      http_start=started, http_response='', latency_ms=None, http_status=None,
                      response='', result='failed', local_update='pending', error='')
        clock = time.perf_counter()
        status = None
        try:
            status, body = post(c['base_url'].rstrip('/') + c['url_envio'], self.token, batch['payload'], c['timeout_seconds'])
            record['latency_ms'] = (time.perf_counter() - clock) * 1000
            record['http_response'] = now()
            record['http_status'] = status
            # Whitelist response fields: arbitrary server text may contain credentials.
            record['response'] = json.dumps({'success': body.get('success') is True}) if isinstance(body, dict) else 'non-object-or-invalid-json'
            if status in (200, 201) and isinstance(body, dict) and body.get('success') is True:
                self.logger.event('confirmation_received', batch=identifier)
                self.db.confirm(identifier, record['http_response'])
                record.update(result='success', local_update='confirmed')
            else:
                record['error'] = 'HTTP_or_confirmation_rejected'
                detail = body.get('response') if isinstance(body, dict) else None
                if (status == 500 and isinstance(detail, str) and 'JSON parse error' in detail
                        and 'java.time.LocalDateTime' in detail and 'DateTimeParseException' in detail):
                    self.db.reject_date_format(identifier)
                    record.update(error='LocalDateTime_parse_rejected', local_update='requeued_after_explicit_parse_rejection')
                    self.logger.event('batch_rejected_date_format', batch=identifier)
        except Exception as error:
            if record['latency_ms'] is None:
                record['latency_ms'] = (time.perf_counter() - clock) * 1000
            record['error'] = type(error).__name__  # no URLs, headers or exception messages
        self.logger.sync(record)
        self.logger.event(record['result'], batch=identifier, error=record['error'])
        if status == 401:
            self.refresh()

    def refresh(self):
        try:
            status, body = post(self.config['base_url'].rstrip('/') + self.config['refresh_endpoint'], self.token,
                                json.dumps({'dispositivoId': self.config['dispositivo_id']}), self.config['timeout_seconds'])
            token = body.get('response') if isinstance(body, dict) else None
            if status == 200 and body.get('success') is True and isinstance(token, str) and token.strip():
                temporary = self.env_path.with_suffix('.tmp')
                temporary.write_text('DEVICE_TOKEN=' + token.strip() + '\n', encoding='utf-8')
                temporary.replace(self.env_path)
                self.token = token.strip()
                self.logger.event('token_refreshed')
            else:
                self.logger.event('token_refresh_rejected', http_status=status)
        except Exception as error:
            self.logger.event('token_refresh_failed', error=type(error).__name__)
