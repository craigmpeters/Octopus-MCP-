import json

import httpx
import pytest

import home_assistant as ha
import server


def row(at, value='10', **attributes):
    return {'entity_id': 'sensor.test_solar', 'state': value, 'last_updated': at,
            'attributes': {'unit_of_measurement': 'kWh', 'device_class': 'energy',
                           'state_class': 'total_increasing', **attributes}}


@pytest.fixture
def upstream(monkeypatch):
    monkeypatch.setenv('HOME_ASSISTANT_URL', 'https://ha.example.test/private')
    monkeypatch.setenv('HOME_ASSISTANT_TOKEN', 'synthetic-token')
    monkeypatch.setenv('HOME_ASSISTANT_SOLAR_ENTITY', 'sensor.test_solar')
    calls = []
    responses = [row('2026-01-02T12:00Z'), [[
        row('2025-12-31T23:30Z'), row('2026-01-01T00:00Z'),
        row('2026-01-01T12:00Z', '11'), row('2026-01-02T00:00Z', '12'),
    ]]]

    def respond(request):
        calls.append(request)
        response = responses[len(calls) - 1]
        if isinstance(response, Exception):
            raise response
        return response if isinstance(response, httpx.Response) else httpx.Response(200, json=response)

    client = httpx.Client
    monkeypatch.setattr(ha.httpx, 'Client', lambda **kw: client(
        transport=httpx.MockTransport(respond), **kw))
    return responses, calls


def test_bounded_allowlisted_reads_and_boundary_samples(upstream):
    _, calls = upstream
    result = server.solar_generation('2026-01-01', '2026-01-01')
    assert len(calls) == 2
    assert all(r.method == 'GET' and r.headers['Authorization'] == 'Bearer synthetic-token' for r in calls)
    assert calls[0].url == 'https://ha.example.test/private/api/states/sensor.test_solar'
    assert calls[1].url.path == '/private/api/history/period/2026-01-01T00:00:00+00:00'
    assert dict(calls[1].url.params) == {'filter_entity_id': 'sensor.test_solar',
                                       'end_time': '2026-01-02T00:00:00+00:00'}
    assert len(result['records']) == 2
    assert result['initial_sample_before_window']['state'] == '10'
    assert result['end_boundary_sample']['state'] == '12'
    assert result['quality']['missing_start_boundary'] is False
    assert result['quality']['missing_end_boundary'] is False
    assert result['quality']['history_completeness'].startswith('unknown')
    assert 'synthetic-token' not in json.dumps(result)


def test_unconfigured_is_optional_and_does_not_request(upstream, monkeypatch):
    for key in ('HOME_ASSISTANT_URL', 'HOME_ASSISTANT_TOKEN', 'HOME_ASSISTANT_SOLAR_ENTITY'):
        monkeypatch.delenv(key)
    assert server.solar_generation('2026-01-01', '2026-01-01')['status'] == 'not_configured'
    assert upstream[1] == []


@pytest.mark.parametrize('key,value', [
    ('HOME_ASSISTANT_URL', 'https://user:password@ha.example.test'),
    ('HOME_ASSISTANT_URL', 'https://ha.example.test/?secret=x'),
    ('HOME_ASSISTANT_URL', 'file:///private'), ('HOME_ASSISTANT_TOKEN', ''),
    ('HOME_ASSISTANT_SOLAR_ENTITY', 'sensor.one,sensor.two'),
    ('HOME_ASSISTANT_SOLAR_ENTITY', '../secrets'),
])
def test_configuration_rejected_before_network(upstream, monkeypatch, key, value):
    monkeypatch.setenv(key, value)
    with pytest.raises(ValueError, match='Configure a Home Assistant'):
        server.solar_generation('2026-01-01', '2026-01-01')
    assert upstream[1] == []


def test_unknown_samples_resets_and_metadata_are_explicit(upstream):
    responses, _ = upstream
    responses[1] = [[row('2026-01-01T01:00Z', '10', unit_of_measurement='Wh'),
                     row('2026-01-01T02:00Z', '2', unit_of_measurement='Wh'),
                     row('2026-01-01T03:00Z', 'unavailable'),
                     row('2026-01-01T04:00Z', 'unknown'),
                     row('2026-01-01T05:00Z', '5', unit_of_measurement='W', device_class='power')]]
    result = server.solar_generation('2026-01-01', '2026-01-01')
    assert result['quality']['counter_decreases_or_resets'] == 1
    assert result['quality']['unavailable_or_nonnumeric_samples'] == 2
    assert result['quality']['unsupported_energy_metadata_samples'] == 1
    assert result['quality']['missing_start_boundary']
    assert result['quality']['missing_end_boundary']
    assert result['records'][0]['unit_of_measurement'] == 'Wh'


@pytest.mark.parametrize('body', [[], [[]]])
def test_empty_history_never_becomes_zero_generation(upstream, body):
    upstream[0][1] = body
    result = server.solar_generation('2026-01-01', '2026-01-01')
    assert result['status'] == 'empty'
    assert result['records'] == []
    assert result['quality']['missing_start_boundary']


@pytest.mark.parametrize('body', [{}, [None], [[{'entity_id': 'sensor.foreign'}]],
                                 [[row('bad')]], [[row('2026-01-03T00:00Z')]]])
def test_malformed_and_foreign_history_fails(upstream, body):
    upstream[0][1] = body
    with pytest.raises(ValueError, match='Home Assistant'):
        server.solar_generation('2026-01-01', '2026-01-01')


@pytest.mark.parametrize('response', [
    httpx.Response(302, headers={'Location': 'https://foreign.test/'}),
    httpx.Response(401, text='private credential error'), httpx.Response(500),
    httpx.Response(200, text='not json'),
    httpx.ConnectError('private service URL'),
])
def test_errors_are_sanitized_and_redirect_not_followed(upstream, response):
    upstream[0][0] = response
    with pytest.raises(ValueError) as error:
        server.solar_generation('2026-01-01', '2026-01-01')
    assert 'private' not in str(error.value)
    assert 'foreign.test' not in str(error.value)
    assert len(upstream[1]) == 1


def test_byte_and_sample_limits(upstream, monkeypatch):
    monkeypatch.setattr(ha, 'RESPONSE_LIMIT', 5)
    with pytest.raises(ValueError, match='response limit'):
        server.solar_generation('2026-01-01', '2026-01-01')


def test_sample_limit_fails_whole_result(upstream, monkeypatch):
    monkeypatch.setattr(ha, 'SAMPLE_LIMIT', 4)
    with pytest.raises(ValueError, match='sample limit'):
        server.solar_generation('2026-01-01', '2026-01-01')


def test_total_budget_across_both_reads(upstream, monkeypatch):
    monkeypatch.setattr(ha, 'TOTAL_LIMIT', 400)
    with pytest.raises(ValueError, match='response limit'):
        server.solar_generation('2026-01-01', '2026-01-01')
    assert len(upstream[1]) == 2


def test_time_budget(upstream, monkeypatch):
    clock = iter([0, 46])
    monkeypatch.setattr(ha, 'monotonic', lambda: next(clock))
    with pytest.raises(ValueError, match='request budget'):
        server.solar_generation('2026-01-01', '2026-01-01')
    assert upstream[1] == []


def test_duplicates_and_unrelated_attributes(upstream):
    upstream[0][1] = [[row('2026-01-01T02:00Z', private_attribute='must-not-return'),
                       row('2026-01-01T02:00Z')]]
    result = server.solar_generation('2026-01-01', '2026-01-01')
    assert result['quality']['duplicate_timestamps'] == 1
    assert 'must-not-return' not in json.dumps(result)


@pytest.mark.parametrize('day,hours', [('2025-03-30', 23), ('2025-10-26', 25)])
def test_dst_window(upstream, day, hours):
    upstream[0][1] = []
    result = server.solar_generation(day, day)
    assert (ha.timestamp(result['period_to']) - ha.timestamp(result['period_from'])).total_seconds() == hours * 3600


def test_invalid_dates_before_network(upstream):
    with pytest.raises(ValueError):
        server.solar_generation('2026-01-01', '2026-02-02')
    assert upstream[1] == []
