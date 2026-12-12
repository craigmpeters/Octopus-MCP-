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


def session_page(upstream, edges=None, more=False, cursor=None):
    responses, _ = upstream
    responses['IntelligentDevices']['devices'][0]['__typename'] = 'SmartFlexChargePoint'
    page = {'edges': [] if edges is None else edges,
            'pageInfo': {'hasNextPage': more, 'endCursor': cursor}}
    responses['ChargingSessions'] = {'devices': [{'id': 'charger', 'chargingSessions': page}]}
    return page


def test_session_energy_type_problems_and_timestamp_cursor(upstream):
    record = {'__typename': 'SmartFlexChargingSession', 'start': '2026-11-12T22:00Z',
              'end': '2026-11-12T23:00Z', 'energyAdded': {'value': '7.2', 'unit': 'KWH'},
              'chargingType': 'BOOST', 'stateOfChargeChange': None, 'stateOfChargeFinal': '80',
              'problems': [
                  {'__typename': 'SmartFlexChargingError', 'cause': 'COMMUNICATION_ERROR'},
                  {'__typename': 'SmartFlexChargingTruncation'},
              ]}
    session_page(upstream, [{'cursor': record['start'], 'node': record}], True, record['start'])
    result = server.intelligent_charging_sessions('charger', before='2026-12-01T00:00Z')
    assert result['records'][0]['energyAdded'] == record['energyAdded']
    assert result['records'][0]['chargingType'] == 'BOOST'
    assert result['records'][0]['problems'] == record['problems']
    assert result['next_cursor'] == record['start']
    request = upstream[1][-1]
    assert str(request.url) == server.GRAPHQL_API
    assert request.headers['Authorization'] == 'token'
    payload = json.loads(request.content)
    assert '... on SmartFlexChargingError { cause }' in payload['query']
    assert payload['query'].count('problems { ...ChargingProblemFields }') == 2
    assert payload['variables'] == {
        'account': 'account', 'device': 'charger', 'after': None, 'before': '2026-12-01T00:00Z'}


def test_empty_page_can_have_more_and_is_not_complete_history(upstream):
    session_page(upstream, more=True, cursor='2026-11-12T22:00Z')
    result = server.intelligent_charging_sessions('charger')
    assert result['status'] == 'empty'
    assert result['next_cursor'] == '2026-11-12T22:00Z'
    assert result['history_completeness'].startswith('unknown')


def test_null_session_energy_is_preserved(upstream):
    session_page(upstream, [{'cursor': '2026-11-12T22:00Z', 'node': {
        'start': '2026-11-12T22:00Z', 'end': '2026-11-12T23:00Z', 'energyAdded': None}}])
    assert server.intelligent_charging_sessions('charger')['records'][0]['energyAdded'] is None


@pytest.mark.parametrize('after,before', [('bad', None), ('2026-01-01', None),
    ('2026-01-02T00:00Z', '2026-01-01T00:00Z'), ('', None)])
def test_session_bounds_rejected_before_network(upstream, after, before):
    with pytest.raises(ValueError):
        server.intelligent_charging_sessions('charger', after=after, before=before)
    assert upstream[1] == []


@pytest.mark.parametrize('device', ['foreign', 'charger'])
def test_session_rejects_foreign_or_unsupported_registration(upstream, device):
    with pytest.raises(ValueError):
        server.intelligent_charging_sessions(device)
    assert len(upstream[1]) == 2


@pytest.mark.parametrize('page', [None, {}, {'edges': [], 'pageInfo': {'hasNextPage': True,
    'endCursor': None}}, {'edges': [], 'pageInfo': {'hasNextPage': True,
    'endCursor': '2026-01-01T00:00:00+00:00'}}])
def test_session_bad_page_or_nonadvancing_cursor_fails(upstream, page):
    session_page(upstream)
    upstream[0]['ChargingSessions']['devices'][0]['chargingSessions'] = page
    with pytest.raises(ValueError, match='incomplete charging-session'):
        server.intelligent_charging_sessions('charger', after='2026-01-01T00:00Z')


def test_session_null_connection_is_not_empty(upstream):
    session_page(upstream)
    upstream[0]['ChargingSessions'] = {'devices': []}
    with pytest.raises(ValueError, match='incomplete charging-session'):
        server.intelligent_charging_sessions('charger')


@pytest.mark.parametrize('cursor', ['2026-01-01T01:00:00+01:00', '2026-01-02T00:00Z'])
def test_session_continuation_must_precede_upper_bound(upstream, cursor):
    session_page(upstream, more=True, cursor=cursor)
    with pytest.raises(ValueError, match='incomplete charging-session'):
        server.intelligent_charging_sessions('charger', before='2026-01-01T00:00Z')


def test_session_query_error_is_sanitized(upstream):
    session_page(upstream)
    upstream[0]['ChargingSessions'] = {
        'data': upstream[0]['ChargingSessions'],
        'errors': [{'message': 'private upstream details'}],
    }
    with pytest.raises(ValueError, match='^Unable to retrieve Octopus GraphQL metadata$'):
        server.intelligent_charging_sessions('charger')


@pytest.mark.parametrize('start,end', [('bad', '2026-01-02T00:00Z'),
                                     ('2026-01-02T00:00Z', '2026-01-01T00:00Z')])
def test_session_invalid_intervals_fail(upstream, start, end):
    session_page(upstream, [{'cursor': '2026-01-01T00:00Z',
                            'node': {'start': start, 'end': end, 'energyAdded': None}}])
    with pytest.raises(ValueError, match='incomplete charging-session'):
        server.intelligent_charging_sessions('charger')


def test_session_target_identity_must_match(upstream):
    session_page(upstream)
    upstream[0]['ChargingSessions']['devices'][0]['id'] = 'foreign'
    with pytest.raises(ValueError, match='incomplete charging-session'):
        server.intelligent_charging_sessions('charger')
