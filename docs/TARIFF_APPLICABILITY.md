# Check Kraken applicable rates

Run the packaged diagnostic from the directory containing the private deployment's Compose file. Use a UK date with known charging activity if you want to investigate whether returned intervals align with EV charging.

```sh
docker compose exec -T octopusmcp python check_applicable_rates.py 2026-11-08
```

With Docker alone, run the diagnostic inside the `octopusmcp` container. The shell saves the summary on the host and displays errors in the terminal.

```sh
docker exec octopusmcp python /app/check_applicable_rates.py 2026-11-08 \
  > applicable-rates-2026-11-08.json
```

The diagnostic uses the running container's configured account and key. It selects the account's sole electricity import supply point. Multiple meter serials at that point are supported because Kraken takes a supply-point identifier. If several import supply points exist, the diagnostic stops before the GraphQL token exchange.

The output reports counts for the first page of up to 100 rows, including distinct values, half-hour intervals, overlaps, rows outside the selected day, and how many minutes the returned intervals cover. If `has_more_pages` is true, coverage describes the first page only. An empty page confirms query access for the sample but leaves applicability unverified. A token-exchange error and an error from the subsequent query are reported separately.

The `minutes_with_multiple_distinct_values` count measures how long two or more different numeric values coincide within the selected UK day on the first page. Each minute counts once even when three rows overlap. Equal prices and rows that only touch at an endpoint contribute zero. A positive count leaves rate precedence unresolved.

The schema describes the response as rates applicable to an account and meter point over a time period. Verify the semantics against a known tariff change or charging period and corroborate the units and VAT basis with Octopus before using the values in a cost calculation. The aggregate output contains no meter identifiers, tokens, raw prices, or individual interval timestamps.

`minutes_by_distinct_value_count` breaks the whole UK day into durations by the number of distinct numeric values active at each instant. Key `0` means no valid candidate, `1` means one numeric candidate, and higher keys mean unresolved alternatives. Durations are minutes and can be fractional; their sum equals `minutes_in_day`, including on clock-change days. Equal numeric values count once even when several rows publish them. Zero-duration entries are omitted. These counts describe only the first page when `has_more_pages` is true. One candidate does not establish its units, VAT basis or billing applicability.

## Next verification

The operator supplied two updated aggregate summaries on 9 December 2026, one explicitly for 12 November 2026 and one without a confirmed date. Both returned four valid rows, no further pages, and two distinct values throughout all 1,440 minutes (`minutes_by_distinct_value_count: {"2": 1440}`). Neither summary had gaps or invalid rows. Charging/non-charging classification was not independently established, and the summaries do not disclose whether the actual price values matched between days. More date-only candidate counts cannot identify which value was billed.

To resolve that ambiguity, corroborate rate precedence, currency scale, VAT treatment and any dispatch relationship with documented Octopus semantics and an itemised bill for a known period. The existing `billing` and `statement_transactions` tools can supply account evidence, but their amounts and coverage need independent unit and tax verification before reconciliation. Keep that evidence private. Do not expose `applicableRates` as a resolved MCP price until these semantics are verified.

The new Intelligent tools passed authenticated live MCP calls on 9 December 2026, but both planned and completed dispatch lists were empty and smart control was reported unavailable. These results provide no dispatch intervals to resolve the rate ambiguity. See the [live validation note](ROADMAP.md#live-intelligent-validation-2026-12-09).

## Live check on 18 November 2026

An authenticated query for one UK day returned four rows on a single page. All four intersected the day and had valid bounds and values. There were two distinct values and zero 30-minute rows. The union of the returned intervals covered all 1,440 minutes, and three rows started before an earlier row ended.

## Follow-up overlap measurement

The operator reported four valid rows on a single page for one UK day. The diagnostic counted two distinct values and 1,440 minutes with multiple distinct values across a 1,440-minute day. Both values therefore covered every minute of the sample. The summary omitted the sample date.

Interval timing alone leaves both values as candidates throughout the day. Identifying the billed rate requires independent evidence, such as an itemised statement for a known period. The rate units, VAT basis and connection to EV dispatch also remain unverified.
