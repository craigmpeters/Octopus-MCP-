import pytest

import check_billing


def test_check_follows_empty_pages_and_only_reports_counts(monkeypatch):
    def bills(month, after):
        assert month == '2026-11'
        if after is None:
            return {'records': [], 'next_cursor': 'more'}
        assert after == 'more'
        return {'records': [{'billType': 'STATEMENT', 'id': 'private-id'}], 'next_cursor': 'unused'}

    def transactions(statement_id, after):
        assert statement_id == 'private-id'
        if after is None:
            return {'records': [{'title': 'private-title'}], 'next_cursor': 'more'}
        assert after == 'more'
        return {'records': [], 'next_cursor': None}

    monkeypatch.setattr(check_billing.server, 'billing', bills)
    monkeypatch.setattr(check_billing.server, 'statement_transactions', transactions)
    assert check_billing.check_billing('2026-11') == {
        'bill_pages_read': 2, 'bill_search_complete': False, 'statements_seen': 1,
        'invoices_seen': 0, 'transaction_check': 'complete', 'transaction_pages_read': 2,
        'transaction_rows_read': 1,
    }


@pytest.mark.parametrize('cursor,expected', [
    (None, 'no_statement_found'),
    ('more', 'no_statement_in_pages_read'),
])
def test_check_distinguishes_complete_and_limited_bill_search(monkeypatch, cursor, expected):
    monkeypatch.setattr(check_billing, 'MAX_PAGES', 1)
    monkeypatch.setattr(check_billing.server, 'billing', lambda **kw: {
        'records': [{'billType': 'INVOICE'}], 'next_cursor': cursor,
    })
    monkeypatch.setattr(check_billing.server, 'statement_transactions',
                        lambda **kw: pytest.fail('no statement to query'))
    result = check_billing.check_billing('2026-11')
    assert result['invoices_seen'] == 1
    assert result['transaction_check'] == expected
    assert result['bill_search_complete'] == (cursor is None)


def test_repeated_cursor_is_reported_without_its_value():
    with pytest.raises(ValueError, match=r'^Statement transactions returned a repeated cursor\.$'):
        check_billing.read_pages(lambda **kw: {'records': [], 'next_cursor': 'private-cursor'},
                                 'Statement transactions')


def test_upstream_failure_is_sanitized():
    def fail(**kwargs):
        raise ValueError('private payload')

    with pytest.raises(ValueError, match=r'^Issued bills request failed\.$'):
        check_billing.read_pages(fail, 'Issued bills')
