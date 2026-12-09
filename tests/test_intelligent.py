import json

import httpx
import pytest

import server


@pytest.fixture
def upstream(monkeypatch):
    calls = []
    responses = {
        'IntelligentDevices': {'devices': [{'id': 'charger', 'deviceType': 'CHARGE_POINT',
                                          'status': {'currentState': 'LOST_CONNECTION'}}]},
        'PlannedDispatches': {'flexPlannedDispatches': []},
        'CompletedDispatches': {'completedDispatches': []},
    }

    def respond(request):
        calls.append(request)
        payload = json.loads(request.content)
        if 'ObtainToken' in payload['query']:
            return httpx.Response(200, json={'data': {'obtainKrakenToken': {'token': 'token'}}})
        name = payload['query'].split('(')[0].split()[-1]
        result = responses[name]
        return httpx.Response(200, json=result if 'errors' in result else {'data': result})

    client = httpx.Client
    monkeypatch.setattr(server.httpx, 'Client', lambda **kw: client(
        transport=httpx.MockTransport(respond), **kw))
    monkeypatch.setattr(server, 'KEY', 'key')
    monkeypatch.setattr(server, 'ACCOUNT', 'account')
    return responses, calls


def test_broken_connection_empty_dispatches_and_transport(upstream):
    _, calls = upstream
    result = server.intelligent_dispatches('charger')
    assert result['device']['status']['currentState'] == 'LOST_CONNECTION'
    assert result['state_freshness'] == 'unknown'
    assert result['planned'] == {'status': 'empty', 'scope': 'selected_device', 'records': []}
    assert result['completed']['scope'] == 'configured_account'
    assert result['billing_applicability'] == 'unverified'
    assert len(calls) == 4
    assert all(str(r.url) == server.GRAPHQL_API for r in calls)
    assert calls[0].headers.get('Authorization') is None
    assert all(r.headers['Authorization'] == 'token' for r in calls[1:])
    assert json.loads(calls[2].content)['variables'] == {'device': 'charger'}
    assert json.loads(calls[3].content)['variables'] == {'account': 'account'}
    assert all('mutation' not in json.loads(r.content)['query'] for r in calls[1:])


def test_foreign_device_never_queries_dispatches(upstream):
    _, calls = upstream
    with pytest.raises(ValueError, match='does not belong'):
        server.intelligent_dispatches('foreign')
    assert len(calls) == 2


def test_bad_input_before_network(upstream):
    _, calls = upstream
    with pytest.raises(ValueError):
        server.intelligent_dispatches(' ')
    assert calls == []


def test_empty_devices_and_unavailable_devices_differ(upstream):
    responses, _ = upstream
    responses['IntelligentDevices'] = {'devices': []}
    assert server.intelligent_devices()['status'] == 'empty'
    responses['IntelligentDevices'] = {'devices': None}
    with pytest.raises(ValueError):
        server.intelligent_devices()


def test_query_failure_preserves_other_section(upstream):
    responses, _ = upstream
    responses['PlannedDispatches'] = {'errors': [{'message': 'private upstream details'}]}
    responses['CompletedDispatches'] = {'completedDispatches': [
        {'start': '2026-11-12T23:00Z', 'end': '2026-11-13T00:00Z',
         'delta': '1.5', 'meta': {'source': 'smart-charge', 'location': 'AT_HOME'}},
    ]}
    result = server.intelligent_dispatches('charger')
    assert result['planned']['status'] == 'unavailable'
    assert result['completed']['status'] == 'ok'
    assert result['completed']['records'][0]['delta'] == '1.5'
    assert 'private upstream' not in str(result)


def test_planned_slots_preserve_energy_type_and_bounds(upstream):
    responses, _ = upstream
    slot = {'start': '2026-11-12T22:45:00+00:00', 'end': '2026-11-12T23:15:00+00:00',
            'type': 'SMART_CHARGE', 'energyAddedKwh': '2.50'}
    responses['PlannedDispatches'] = {'flexPlannedDispatches': [slot]}
    result = server.intelligent_dispatches('charger')
    assert result['planned']['records'] == [slot]
    assert result['planned']['scope'] == 'selected_device'
    assert result['completed_delay_hours'] == 12


def test_device_lookup_failure_does_not_query_dispatches(upstream):
    responses, calls = upstream
    responses['IntelligentDevices'] = {'errors': [{'message': 'private failure'}]}
    with pytest.raises(ValueError, match='Unable to retrieve Octopus GraphQL metadata'):
        server.intelligent_dispatches('charger')
    assert len(calls) == 2


@pytest.mark.parametrize('rows', [None, {}, [{'start': 'bad', 'end': None}],
                                     [{'start': '2026-01-01T00:00Z', 'end': '2025-01-01T00:00Z'}]])
def test_invalid_dispatch_data_is_not_reported_as_no_charging(upstream, rows):
    responses, _ = upstream
    responses['PlannedDispatches'] = {'flexPlannedDispatches': rows}
    assert server.intelligent_dispatches('charger')['planned']['status'] == 'unavailable'
