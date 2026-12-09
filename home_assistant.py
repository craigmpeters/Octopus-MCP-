"""Optional, allowlisted Home Assistant solar history; no service-call interface."""
import json
import os
import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from time import monotonic

import httpx

RESPONSE_LIMIT = 2 * 1024 * 1024
TOTAL_LIMIT = 4 * 1024 * 1024
SAMPLE_LIMIT = 20000
TIME_LIMIT = 45


def configuration():
    values = [os.getenv(key, '').strip() for key in (
        'HOME_ASSISTANT_URL', 'HOME_ASSISTANT_TOKEN', 'HOME_ASSISTANT_SOLAR_ENTITY')]
    if not any(values):
        return None
    base, token, entity = values
    try:
        url = httpx.URL(base)
        if (not all(values) or url.scheme not in ('http', 'https') or not url.host
                or url.userinfo or url.query or url.fragment
                or not re.fullmatch(r'sensor\.[a-z0-9_]+', entity)):
            raise ValueError
    except (ValueError, httpx.InvalidURL):
        raise ValueError('Configure a Home Assistant base URL, token and solar sensor entity on the server.') from None
    return base.rstrip('/'), token, entity


class HistoryClient:
    def __init__(self, base, token):
        self.base = base
        self.client = httpx.Client(headers={'Authorization': f'Bearer {token}',
                                            'Accept-Encoding': 'identity'}, follow_redirects=False)
        self.deadline = monotonic() + TIME_LIMIT
        self.total = 0

    def close(self):
        self.client.close()

    def remaining(self):
        remaining = self.deadline - monotonic()
        if remaining <= 0:
            raise ValueError('Home Assistant request budget exceeded.')
        return min(30, remaining)

    def get(self, path, params=None):
        # Paths are constructed internally; callers cannot supply URLs or entities.
        body = bytearray()
        try:
            with self.client.stream('GET', self.base + path, params=params,
                                    timeout=self.remaining()) as response:
                self.remaining()
                if response.status_code != 200:
                    raise ValueError('Home Assistant read failed; check configuration, access and recorded history.')
                if response.headers.get('Content-Encoding', 'identity').lower() != 'identity':
                    raise ValueError('Home Assistant returned unsupported content encoding.')
                for chunk in response.iter_bytes():
                    self.remaining()
                    self.total += len(chunk)
                    if len(body) + len(chunk) > RESPONSE_LIMIT or self.total > TOTAL_LIMIT:
                        raise ValueError('Home Assistant history exceeds the response limit; narrow the dates.')
                    body.extend(chunk)
            return json.loads(body)
        except (httpx.RequestError, httpx.InvalidURL, ValueError, RecursionError) as exc:
            if isinstance(exc, ValueError) and str(exc).startswith('Home Assistant '):
                raise ValueError(str(exc)) from None
            raise ValueError('Unable to retrieve valid Home Assistant data.') from None


def timestamp(value):
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if parsed.tzinfo is None:
            raise ValueError
        return parsed.astimezone(timezone.utc)
    except (AttributeError, TypeError, ValueError):
        raise ValueError('Home Assistant returned an invalid sample timestamp.') from None


def sample(row, entity):
    if (not isinstance(row, dict) or row.get('entity_id') != entity
            or not isinstance(row.get('state'), str) or not isinstance(row.get('attributes'), dict)):
        raise ValueError('Home Assistant returned invalid solar sensor data.')
    attributes = row['attributes']
    if any(attributes.get(key) is not None and not isinstance(attributes[key], str)
           for key in ('unit_of_measurement', 'device_class', 'state_class')):
        raise ValueError('Home Assistant returned invalid solar sensor metadata.')
    observed = timestamp(row.get('last_updated') or row.get('last_changed'))
    return {'timestamp': observed.isoformat(), 'state': row['state'],
            **{key: attributes.get(key) for key in ('unit_of_measurement', 'device_class', 'state_class')}}


def numeric_value(record):
    try:
        value = Decimal(record['state'])
        return value if value.is_finite() else None
    except InvalidOperation:
        return None


def solar_history(start, end):
    settings = configuration()
    if settings is None:
        return {'status': 'not_configured', 'source': 'Home Assistant', 'records': None}
    base, token, entity = settings
    client = HistoryClient(base, token)
    try:
        current = sample(client.get('/api/states/' + entity), entity)
        history = client.get('/api/history/period/' + start.isoformat(), {
            'filter_entity_id': entity, 'end_time': end.isoformat(),
        })
    finally:
        client.close()
    if (not isinstance(history, list) or len(history) > 1
            or (history and not isinstance(history[0], list))):
        raise ValueError('Home Assistant returned invalid solar history.')
    rows = history[0] if history else []
    if len(rows) >= SAMPLE_LIMIT:
        raise ValueError('Home Assistant history exceeds the sample limit; narrow the dates.')
    records = sorted([sample(row, entity) for row in rows], key=lambda row: row['timestamp'])
    initial = boundary = None
    selected = []
    for record in records:
        when = timestamp(record['timestamp'])
        if when < start:
            initial = record
        elif when == end:
            boundary = record
        elif when < end:
            selected.append(record)
        else:
            raise ValueError('Home Assistant returned history beyond the requested window.')
    evidence = ([initial] if initial else []) + selected + ([boundary] if boundary else [])
    unavailable = sum(numeric_value(row) is None for row in evidence)
    unsupported = sum(row['unit_of_measurement'] not in ('Wh', 'kWh')
                      or row['device_class'] != 'energy'
                      or row['state_class'] not in ('total', 'total_increasing') for row in evidence)
    decreases = 0
    for previous, following in zip(evidence, evidence[1:]):
        left, right = numeric_value(previous), numeric_value(following)
        if (left is not None and right is not None
                and previous['unit_of_measurement'] == following['unit_of_measurement'] and right < left):
            decreases += 1
    return {'status': 'ok' if evidence else 'empty', 'source': 'Home Assistant recorded history',
            'entity_id': entity, 'retrieved_at': datetime.now(timezone.utc).isoformat(),
            'period_from': start.isoformat(), 'period_to': end.isoformat(),
            'current': current, 'initial_sample_before_window': initial,
            'end_boundary_sample': boundary, 'records': selected,
            'quality': {'history_completeness': 'unknown; recorder retention and sampling are not established',
                        'missing_start_boundary': not any(timestamp(row['timestamp']) == start for row in evidence),
                        'missing_end_boundary': boundary is None,
                        'unavailable_or_nonnumeric_samples': unavailable,
                        'unsupported_energy_metadata_samples': unsupported,
                        'counter_decreases_or_resets': decreases,
                        'metadata_changes': sum(
                            any(left[key] != right[key] for key in (
                                'unit_of_measurement', 'device_class', 'state_class'))
                            for left, right in zip(evidence, evidence[1:])),
                        'duplicate_timestamps': len(evidence) - len({row['timestamp'] for row in evidence})},
            'energy_basis': 'Raw counter samples; no interpolation, conversion or interval energy calculation.'}
