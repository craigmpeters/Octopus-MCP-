# Roadmap

This roadmap is prioritized, not a claim of completed features. Each phase should be a separately reviewable PR or small series of PRs.

## Scope and next task — P0 Intelligent charging diagnostics

**Priority: P0 — immediate next development work, ahead of other roadmap phases. Status: charging-session history in review; capability investigation ongoing.**

This service connects only to Octopus APIs. Home Assistant adapters, credentials and validation dependencies remain out of scope under [ADR-009](DECISIONS.md#adr-009--octopus-only-service). Keep the MCP read-only and leave financial calculations to clients.

### P0 — API discovery and charging diagnostics

- [ ] Verify customer credential access to Kraken `SmartFlexChargePoint.chargingSessions`, `ocppConnection`, `ocppDetails`, and device alerts/status/capabilities/preferences/re-authentication fields. Check actual schema arguments, pagination, time bounds, units, permissions and failure semantics before implementation. Public schema visibility does not establish customer access.
- [ ] Review and validate `intelligent_charging_sessions` (PR #32). The implementation retrieves one page of up to 100 sessions with upstream energy units, timestamp cursors and charging-problem type names. Authenticated access, retention and timestamp boundary behavior still need verification. Review customer availability of detailed error and truncation causes before requesting them. [Charging-session investigation](CHARGING_SESSIONS.md)
- [ ] Add `intelligent_device_diagnostics` for supported OCPP connectivity, device alerts, charging preferences, power output and freshness. Do not claim command acknowledgement or live connectivity unless directly supported.
- [ ] Investigate Octopus `smartMeterTelemetry` for near-real-time demand; add `live_meter_demand` if available, with sample time, age, units and source. Whole-home demand is not device-level energy.
- [ ] Validate privately using read-only customer credentials; record redacted capability results, including unsupported/unauthorized/empty/stale distinctions. Add synthetic tests for partial GraphQL responses, permissions, pagination, missing telemetry and account/device isolation.

Public Kraken introspection on 12 December 2026 listed device status, alerts, preferences, capabilities, re-authentication state and charger power output in kW. The public schema did not list fields named `ocppConnection` or `ocppDetails`. Check those capabilities in an authorized customer context before relying on them. The documented charger power output field does not specify a sample timestamp or identify it as live measured output.

The same schema listed `smartMeterTelemetry(deviceId: String!, start: DateTime, end: DateTime, grouping: TelemetryGrouping)`. It requires the smart meter's ESME or GSME device ID and retrieves data collected by its associated consumer access device (CAD). With only the ID it returns the latest available data. The documented `demand` is in W and `readAt` is the start of the interval for grouped responses. Customer access, CAD availability and sample freshness remain unverified. [Kraken query reference](https://developer.oegb-kraken.energy/graphql/reference/queries/)

### P1 — History and tariff evidence

- [ ] Investigate locally persisted Octopus-only dispatch snapshots (SQLite with a private persistent volume, configurable retention/polling, deduplication, rate-limit backoff and explicit observation gaps). Add `intelligent_dispatch_history` with separate planned, observed, completed and cancelled/unknown states; do not infer execution from snapshots.
- [ ] Continue existing `applicableRates` investigation in [TARIFF_APPLICABILITY.md](TARIFF_APPLICABILITY.md); evaluate `agreementRates`, `gbrCostOfUsage` and `costOfUsage` for account-specific rate/billing evidence. Expose half-hourly inputs with household vs EV applicability, provenance, VAT/units, coverage and verification status; preserve client-side calculation policy.
- [ ] Add a read-only `intelligent_charging_diagnose` summary correlating dispatch intent, session evidence, device state, meter demand and rate evidence. Unknowns remain null; distinguish measured, planned, inferred and billed data.
- [ ] Consider `api_health` for freshness, upstream errors and rate-limit information.

**Acceptance:** a client can investigate an active boost with no observed charging, retrieve historical sessions over explicit dates, and distinguish standard tariff bands from verified EV discounts; unsupported capabilities are explicitly reported. Preserve existing tool contracts; review CI and privately validate before marking complete.

### Motivation and live evidence (2026-12-12)

Authenticated MCP returned a non-empty planned BOOST dispatch while device state was BOOSTING. Completed dispatches remained empty (documented 12-hour lag and unknown historical coverage); daily billing lines were empty for 7–11 December. Consumption returned all 192 half-hour intervals for 7–10 December and none for 11 December. These observations establish neither physical charge delivery nor discounted billing. Four published EV/household rate bands were available. No household identifiers or raw responses are retained here.

References: [UK Kraken GraphQL reference](https://developer.oegb-kraken.energy/graphql/reference/), [queries](https://developer.oegb-kraken.energy/graphql/reference/queries/), [SmartFlexChargePoint](https://developer.oegb-kraken.energy/graphql/reference/objects/smartflexchargepoint/), [charging error causes](https://developer.oegb-kraken.energy/graphql/reference/enums/smartflexchargingerrorcause/).

## Phase 0 — Baseline and deployment validation
**Status:** Existing minimal implementation; live validation incomplete.

- Verify `list_meters` and existing MCP connectivity.
- Confirm private tunnel and container restart/health behaviour.
- Verify Octopus responses without recording secrets or private identifiers.
- Preserve the existing `list_meters`, `consumption` and `tariff_rates` tools.

## Phase 1 — PR #2: Meter reliability and consumption validation
**Priority:** Critical. **Status:** In progress. Consumption validation, coverage reporting and meter discovery have passed targeted live checks. Consumption responses include date-relevant agreements and resolve gas units through Kraken GraphQL `consumptionUnits`, falling back to an explicit unknown state for lookup failures or omitted historical meters. Physical meter validity dates remain unavailable.

- Identify electricity import, electricity export and gas separately, including historical meters and date-relevant agreements.
- Report ambiguous current meter candidates instead of guessing.
- Validate account ownership, intervals, duplicates, gaps, pagination and API errors.
- Correctly handle 48/46/50 half-hour UK days and gas unit metadata.
- Add mocked import/export/gas/DST tests and GitHub Actions test gate.
- **Done when:** each fuel/direction can be queried independently, completeness is explicit, tests pass and read-only live validation has been performed.

Live sampling across both ambiguous import and gas candidates found complete readings on one candidate for selected 2025–2026 dates, but no readings on either candidate for selected 2023–2024 dates. Consumption availability therefore does not establish historical installation dates and must not be used to label a candidate as the current physical meter.

## Phase 2 — Tariff data for comparison
**Priority:** High. **Status:** In progress. Catalogue discovery and published dual-register rates passed live checks through MCP.

- Retrieve products, regional tariff variants, account agreements and relevant rate structures.
- Distinguish tariff existence from household eligibility; identify missing eligibility information.
- Expose VAT basis, day/night and time-of-use rates, and verified EV dispatch data with their sources and time bounds.
- **Done when:** clients can retrieve the usage, price and applicability data needed for an auditable comparison with gaps and limitations visible. Clients calculate costs and savings.

`tariff_products` and `tariff_product` expose published catalogue discovery and regional variants. `tariff_dual_rates` exposes day/night rates and standing charges. For products listed under `four_rate_ev_electricity_tariffs`, `tariff_ev_rates` retrieves separate household and EV rate bands from the published endpoints. A current four-rate Intelligent Octopus product returned those bands even though its standard endpoint returned no unit rates. Household eligibility, switching schedules, and account-specific EV dispatch applicability still require separate evidence.

The private deployment successfully queried Kraken's `applicableRates` for its electricity import supply point. The one-day sample had four rows, two distinct values and three overlapping rows. A follow-up diagnostic found both distinct values present for all 1,440 minutes of its sampled day. Rate precedence, units, VAT basis and EV dispatch applicability still need verification before exposing these rates through MCP. [Diagnostic and live result](TARIFF_APPLICABILITY.md)

## Phase 3 — PR #4: Solar and EV insights
**Priority:** High. **Status:** In progress. Separate electricity import and export readings and the export tariff's published rate passed a live check.

`intelligent_devices` and `intelligent_dispatches` add read-only Kraken device discovery and dispatch retrieval. The public schema verified on 9 December 2026 exposes `devices(accountNumber: String!)`, `flexPlannedDispatches(deviceId: String!)` and `completedDispatches(accountNumber: String!)`. Completed dispatches are account-wide and documented as 12 hours behind; `delta` is kWh with negative import. Mocked transport tests cover account/device boundaries and unavailable data. Authenticated calls through the refreshed MCP connection passed on 9 December 2026; see the validation note below. Dispatches do not resolve billed-rate precedence or the ordinary off-peak schedule.

- Provide separate import and export readings and verified export rates for client calculations.
- Retrieve additional solar or EV evidence only where Octopus exposes it through verified read-only APIs.
- Leave generation and self-consumption unknown when Octopus lacks source data; clients may combine separately obtained inputs outside this service.
- Add EV charging energy from verified Octopus session/device/dispatch data where supported.
- **Done when:** solar and EV cost analyses distinguish measured values from inferred/estimated values.

A live MCP check for 8–14 November 2026 returned 336 complete import readings and 336 complete export readings from separate requests. The export agreement covered the sample window and matched the product's published regional variant. Exactly one published standard unit rate covered every export reading. This check covered one agreement and verified the published prices used for an estimate. [Export estimate workflow](../README.md#estimate-export-credit)

## Phase 4 — Data for client-side battery simulation
**Priority:** Medium. **Status:** Planned.

- Identify source data for battery capacities, usable energy, power limits, efficiency, degradation and installed cost.
- Make usage, generation, import and export rate inputs available for simulations in Jupyter or another client.
- **Done when:** a client can retrieve traceable inputs for representative battery scenarios.

## Phase 5 — Recommendations and automation
**Priority:** Later. **Status:** Exploratory.

- Suggest cheapest charging windows, tariff switching opportunities and solar/battery strategies.
- Add data-quality alerts and bill-audit checks where supported.
- Device control and connections to non-Octopus services are out of scope.

## Open questions / dependencies

- Which EV model is present, and does Octopus expose useful charging-session energy? Charge-point registration discovery has passed; retain identifying details privately.
- Does Octopus expose any generation data beyond grid-export readings? If not, leave generation unknown in this service.
- Which Octopus tariff(s), regional tariff codes and export arrangements apply?
- When the charger connection is restored, do non-empty planned/completed dispatches match independently known charging activity? Authenticated query access has passed, but charging data and billed applicability remain unverified.
- What battery candidates, installed prices and usable capacities should be modelled?

## Rules for claiming completion

Do not mark a phase complete because code was drafted. Require code review, passing CI, clear documentation, and (where relevant) live read-only verification with real data. Do not commit live API responses or private household identifiers.

### Live Intelligent validation (2026-12-09)

After the operator reported deploying PR #28 and refreshing the connection, both new tools were called through the private MCP connection. Device discovery returned device registrations, including a charge point. Its reported state was `SMART_CONTROL_NOT_AVAILABLE`; freshness remained unknown. The selected charge point's planned-dispatch query and the account-wide completed-dispatch query both succeeded with empty lists, rather than unavailable/error results.

This validates authenticated discovery, ownership selection and both query paths through MCP. It does not validate non-empty dispatch records, historical completeness, actual charger connectivity or any billing-rate interpretation. Completed results carry the schema's 12-hour delay. The running container's image ID was not independently checked. No device identifiers or raw household responses are retained in this note.

### Live validation note (2026-11-17)

Single-day import, export and gas requests returned 48 intervals on a normal day and 50 on the autumn clock-change day. A seven-day request failed duplicate detection for all three, so daily requests were used as a workaround.

A subsequent seven-day electricity API diagnostic found 64 overlapping intervals with `order_by=period` and zero with the default ordering. The implementation switched to default upstream ordering and sorts the results locally. The cause of the overlapping pages remains unknown.

### Live multi-day validation (2026-11-18)

Through the private MCP connection, a seven-day `consumption` request for 8–14 November 2026 was compared with seven single-day requests for the same UK dates and meter. For import and gas, one of the two discovered candidates returned readings on the first day and was used for the comparison. The export point had one candidate. Physical meter validity remains unknown.

| Supply | Seven-day intervals | Daily intervals combined | Gaps | Duplicates | Out of order |
| --- | ---: | ---: | ---: | ---: | ---: |
| Electricity import | 336 | 336 | 0 | 0 | 0 |
| Electricity export | 336 | 336 | 0 | 0 | 0 |
| Gas | 336 | 336 | 0 | 0 | 0 |

All seven daily responses returned 48 readings for each supply. Interval timestamps and reported consumption values matched between weekly and daily requests, and every response reported complete coverage. This multi-day check covered one candidate per supply and a week of 48-interval days.

The operator reported deploying PR #16 before the checks. The image for merge commit `432e8bb2025ec4d5cbd9785d8d1a45cbdecc3a26` was published successfully. The running container's image ID was unavailable through MCP. [Publish run](https://github.com/craigmpeters/Octopus-MCP-/actions/runs/44371895087)
