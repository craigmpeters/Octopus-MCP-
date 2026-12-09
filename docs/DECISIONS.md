# Architecture Decision Record (ADR) Index

These decisions are accepted as **project design targets**, not claims of completed implementation. Revisit them when new evidence appears.

## ADR-001 — GitHub documentation is the durable project context
**Status:** Accepted (2026-11-17)

Use versioned documentation in `docs/` to carry vision, decisions and roadmap between ChatGPT, Codex and contributors. Update docs in the same PR as relevant implementation changes.

## ADR-002 — Private, read-only-first MCP
**Status:** Accepted (2026-11-17)

Keep the MCP service private behind the Secure MCP Tunnel, not publicly exposed without proper authentication. Read-only account, meter, tariff and telemetry access is the default. Device control is out of scope until separately designed and explicitly approved.

## ADR-003 — MCP provides data for client-side analysis
**Status:** Accepted (2026-11-17). Replaces the earlier decision to put pricing and simulation in the MCP service.

Expose source readings, tariff agreements, published rates and applicable time windows through MCP. Preserve provenance, units, VAT basis, validity dates and data gaps. The server can validate and normalize records for reuse. ChatGPT, Jupyter or another client can combine the inputs for pricing, comparison and simulations, with the calculation assumptions made explicit.

## ADR-004 — Octopus is billing data; Home Assistant is optional telemetry
**Status:** Superseded by ADR-009 (2026-12-09)

Octopus provides account, import/export, gas and tariff data. Home Assistant can supplement solar generation, EV charger and future battery measurements if configured. Do not infer device-level energy consumption from whole-home import readings.

## ADR-005 — Meter, direction, date and units must be explicit
**Status:** Accepted (2026-11-17)

Treat electricity import, electricity export and gas independently. Preserve physical meter history and tariff agreement history; flag ambiguous current meter selection. Use UTC intervals with Europe/London local reporting and handle DST. Never treat missing readings as zero or silently assume gas kWh.

## ADR-006 — Honest tariff comparison and eligibility
**Status:** Accepted (2026-11-17)

Expose eligibility evidence separately from published rates. Client comparisons should distinguish historical replay from forecasts, account for standing charges, VAT, export, regional variation and verified EV adjustments, and label incomplete estimates.

## ADR-007 — Small PRs, CI and controlled releases
**Status:** Accepted (2026-11-17)

Keep compatibility with existing MCP tools where practical. Add automated tests and CI checks for data retrieval and validation. PR creation is not authorization to merge, publish a production image or deploy to OpenMediaVault.

## ADR-008 — Battery is simulated before integrated
**Status:** Accepted (2026-11-17)

Because the home battery is planned, first model candidate capacities, efficiency, charge/discharge power, solar surplus, tariff arbitrage and installed cost. Do not imply the battery already exists or present simulated savings as guaranteed.

## ADR-009 — Octopus-only service
**Status:** Accepted (2026-12-09), following the owner's explicit scope clarification. Supersedes ADR-004.

The service connects only to Octopus APIs for account, meter, tariff, billing, device and charging data. Do not add Home Assistant or other telemetry adapters, credentials, entity mappings or validation dependencies. PR #30's Home Assistant adapter was closed without merging or deployment. Existing live Octopus checks remain valid without Home Assistant.

Clients can combine separately obtained data outside this service. Where Octopus does not supply solar generation, device energy or other simulation inputs, report the limitation and leave the values unknown. Do not infer device-level energy from whole-home readings or treat missing data as zero.
