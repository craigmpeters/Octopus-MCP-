# Next task: read-only solar-generation telemetry

Status: optional adapter implemented with synthetic transport tests; entity mapping and live telemetry validation remain outstanding. The connected Home Assistant app required reauthentication during development, so no live entity was selected.

## Purpose

Provide measured solar-generation energy alongside existing Octopus import/export intervals so clients can explore self-consumption and battery scenarios. Generation, grid export and inferred self-consumption must remain distinct. The first increment should expose source data and quality information; clients calculate costs and simulations.

## Establish the source

Privately identify a generation energy entity with useful recorded history. Verify its integration, `device_class`, `state_class`, units, sampling and reset behaviour. Prefer a recorded energy counter (Wh or kWh) for the first increment. Instantaneous power in W/kW is not energy and needs a separately designed integration method. Do not infer entity identity from names or assume an inverter integration exists.

Confirm that the Docker host can reach the configured Home Assistant instance over the private network. Store its credential through deployment configuration, never in source or tool parameters. Home Assistant credential permissions need verification; do not describe a token as read-only unless the installation actually enforces that restriction. The adapter itself must issue read requests only.

## First adapter PR

The implementation is in `home_assistant.py`, registered as `solar_generation` in `server.py`. Configuration and response fields are documented in the [deployment guide](../README.md#read-home-assistant-solar-generation-history). It returns raw history and quality flags, not derived energy intervals.

- Keep Home Assistant optional: existing Octopus tools work without its configuration.
- Configure a fixed base URL and an explicit allowlist mapping the solar-generation role to entity IDs. Callers cannot supply hosts, arbitrary entity IDs or tokens. Reject redirects before forwarding credentials and sanitize transport failures.
- Return source entity metadata, original units and timestamps, fetch time, and explicit unavailable/unknown states. Do not expose unrelated entity attributes.
- Retrieve bounded history for up to 31 inclusive UK dates using half-open UTC boundaries. Account for actual Home Assistant history retention and limit requests/bytes; fail visibly on truncation instead of claiming complete history.
- Preserve irregular timestamps and unknown/unavailable readings. Do not manufacture half-hour observations or treat missing samples as zero. Report absent boundary samples and counter decreases/resets explicitly; deriving interval energy requires verified counter semantics.
- Expose no Home Assistant service calls, settings mutations or device controls.

## Acceptance and validation

Use synthetic history and a mocked HTTP transport to test destination/credential behaviour, allowlist rejection, disabled configuration, timeouts, malformed history, unavailable states, Wh/kWh metadata, irregular sampling, missing boundaries, counter resets and short/long UK days. Verify that the original Octopus suite still passes.

After review, deployment and connection refresh, privately compare one normal day's returned samples with the Home Assistant history for the mapped entity. Document only aggregate validation evidence and limitations. Validate solar generation before adding charger-energy telemetry. Do not claim solar self-consumption or battery savings from adapter tests alone.

## Dependencies still open

The entity mapping, units/history quality, private service address and protected deployment credential are not established. Design and synthetic testing can proceed without them; live verification requires this private configuration. Keep all real addresses, entity IDs, tokens and raw household history out of commits and PRs.
