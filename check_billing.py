"""Run a read-only check of issued bills and statement transactions."""
import argparse
import json
from collections import Counter

import server

MAX_PAGES = 10


def read_pages(fetch, stage, stop_at_statement=False):
    records = []
    seen_cursors = set()
    cursor = None
    for page_count in range(1, MAX_PAGES + 1):
        try:
            page = fetch(after=cursor)
        except (ValueError, OverflowError):
            raise ValueError(f'{stage} request failed.') from None
        records.extend(page['records'])
        cursor = page['next_cursor']
        if cursor is None:
            return records, page_count, True
        if cursor in seen_cursors:
            raise ValueError(f'{stage} returned a repeated cursor.')
        seen_cursors.add(cursor)
        if stop_at_statement and any(row['billType'] == 'STATEMENT' for row in page['records']):
            break
    return records, page_count, False


def check_billing(month):
    bills, bill_pages, bills_complete = read_pages(
        lambda **kwargs: server.billing(month=month, **kwargs), 'Issued bills', stop_at_statement=True
    )
    bill_types = Counter(row['billType'] for row in bills)
    result = {
        'bill_pages_read': bill_pages,
        'bill_search_complete': bills_complete,
        'statements_seen': bill_types['STATEMENT'],
        'invoices_seen': bill_types['INVOICE'],
        'transaction_check': 'no_statement_found' if bills_complete else 'no_statement_in_pages_read',
    }
    statement = next((bill for bill in bills if bill['billType'] == 'STATEMENT'), None)
    if statement is None:
        return result

    rows, pages, complete = read_pages(
        lambda **kwargs: server.statement_transactions(statement['id'], **kwargs), 'Statement transactions'
    )
    result.update({
        'transaction_check': 'complete' if complete else 'page_limit_reached',
        'transaction_pages_read': pages,
        'transaction_rows_read': len(rows),
    })
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('month', metavar='YYYY-MM', help='UK calendar month of issue')
    args = parser.parse_args()
    try:
        result = check_billing(args.month)
    except (ValueError, KeyError, TypeError) as exc:
        message = str(exc) if isinstance(exc, ValueError) else 'Unexpected billing response.'
        parser.exit(1, f'{message}\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
