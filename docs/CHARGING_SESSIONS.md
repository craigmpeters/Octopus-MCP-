# Octopus charging-session investigation

## Verified public schema (2026-12-09)

The fixed Kraken endpoint `https://api.oegb-kraken.energy/v1/graphql/` exposes `chargingSessions` on `SmartFlexVehicle` and `SmartFlexChargePoint`, under `devices(accountNumber: String!, deviceId: String)`. Public introspection describes it as history of charging sessions for a SmartFlex device. Its arguments are `before`/`after` (DateTime), `first`/`last` (Int), and optional `sessionTypes` (`PUBLIC`, `SMART`, `BOOST`). The implementation requests `first: 100` without a type filter.

`DeviceChargingSessionConnection` exposes edges with DateTime cursors and `DateTimePageInfo`. The implemented query uses `hasNextPage` and `endCursor` for forward continuation. This is different from the billing connection's string cursor. Public schema descriptions do not establish retention, boundary inclusivity, ordering of equal timestamps or complete retrieval of sessions overlapping a date window. The tool therefore exposes upstream timestamp bounds and cursors directly, without claiming UK-date coverage.

The `DeviceChargingSession` interface exposes start/end, optional state-of-charge change/final values described as between 0 and 100, `energyAdded` and `cost`. `Energy` contains a nullable decimal `value` and an explicit non-null `unit`. Preserve both; never assume kWh or substitute zero for null. `SmartFlexChargingSession` adds `type` (`SMART`/`BOOST`) and `problems`. `PublicChargingSession` does not have these smart-specific fields.

Money has a documented minor-unit amount, but costs, tax treatment and statement reconciliation are outside this increment; the query does not fetch `cost`. Neither session type nor energy establishes a household billed rate.

The exact implemented GraphQL query was sent without credentials using synthetic account/device strings. It reached the expected authorization error with no schema validation errors. This verifies query syntax and field compatibility, not authenticated access or real data.

## Implemented boundary

`intelligent_charging_sessions` validates timestamp input before network access, discovers account-owned devices, rejects unsupported registrations, and reads one page. Returned device identity must match. Invalid intervals, malformed connections and continuations outside the supplied bounds fail visibly. Successful empty pages remain empty and may have a continuation. It preserves source units and null values and performs no pricing or session-energy allocation. [Usage](../README.md#read-octopus-charging-session-history)

## Charging problem details (2026-12-12)

Public introspection lists two possible types for `SmartFlexChargingProblem`. The query requests `__typename` for each problem and `SmartFlexChargingError.cause` for errors. Kraken can report possible causes such as `COMMUNICATION_ERROR`, `NO_CHARGING`, `POWER_DISCREPANCY` or `THIRD_PARTY_CHARGING_INTERFERENCE`. Truncation entries report their type name. Customer access to the error cause field remains unverified. [Error causes](https://developer.oegb-kraken.energy/graphql/reference/enums/smartflexchargingerrorcause/)

## Authenticated history check (2026-12-12)

The deployed history tool returned a non-empty page with explicit kWh units and charging problem type names. A bounded query succeeded and omitted a session that began before the lower cursor and overlapped the query window. This observes filtering for one sample. Retention, timestamp ties and general boundary inclusivity remain unverified.

## Live verification still needed

After deployment and MCP refresh, query an account-owned charger or vehicle with a known error entry and check whether Kraken returns its `cause`. Follow any continuation with the same registration and upper bound. Compare non-empty results with independently known charging history if available. Verify timestamp order, boundary behaviour and repeated-timestamp handling before claiming historical completeness.

Record only aggregate evidence and limitations in Git. Keep device IDs, raw sessions, charging patterns and credentials private. No Home Assistant or other external adapter is needed.
