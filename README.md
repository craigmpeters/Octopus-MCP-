# Personal Octopus Energy MCP — first version

A personal, read-only MCP server: list meters and tariff agreements, fetch electricity/gas consumption, and fetch standard unit rates and standing charges. It does not control charging or change account settings. Data is fetched directly from Octopus; no database or account data is deliberately stored by this app. ChatGPT may retain tool results according to your settings.

## 1. Set up on your Docker host

Use the repository's `compose.yaml` as a template. It names both the Compose service and the Docker container `octopusmcp`. On OpenMediaVault, create or edit the stack in **Services → Compose → Files**. On other Docker hosts, copy the file to a private directory. The Compose file pulls `ghcr.io/craigmpeters/octopus-mcp:latest` (linux/amd64), so you do not need the source code or a local build.

The GitHub Actions workflow builds the image on pull requests and publishes it on pushes to `main`. The image will only exist after the first successful publish. New GitHub Container Registry packages may be private: if it is private, make the package public in GitHub Packages settings, or authenticate on the Docker host with `docker login ghcr.io` using a personal access token with `read:packages`. Do not put the token in the Compose file.

1. Edit the `environment` section in your local Compose file and replace the example account number and API key with your own. Octopus provides keys under its account dashboard's Developer settings: https://octopus.energy/help-and-faqs/articles/how-do-i-access-the-octopus-api/ . Keep the configured file private (for example, `chmod 600 compose.yaml`), never commit it to GitHub or paste your key into ChatGPT. Docker administrators can inspect container environment variables.
2. In the OMV Compose **Files** tab, select the stack and click **Pull**, then **Up**. From a Docker terminal, the equivalents are `docker compose pull` and `docker compose up -d`.
3. Check startup in **Services → Compose → Containers → Logs** or with `docker compose logs --tail=30`. With the repository's port mapping, the endpoint is `http://127.0.0.1:8765/mcp` on the Docker host. The port is bound to loopback only.

## 2. Connect securely to ChatGPT

This server deliberately implements **no HTTP authentication**. Keep it on localhost; do not publish it through an unauthenticated Cloudflare tunnel or change the Docker binding to 0.0.0.0. Anyone reaching it can read your account data.

For personal use, OpenAI's Secure MCP Tunnel can carry requests to your private server without opening it to the public. Create an OpenAI tunnel and run its tunnel-client on the same Docker host (or use host networking appropriately) pointing at `http://127.0.0.1:8765/mcp`; follow the current instructions at https://developers.openai.com/api/docs/guides/secure-mcp-tunnels . Tunnel availability, Platform organisation, permissions and account support must be checked during setup. Protect the tunnel credentials. Do not assume a Cloudflare Access login works as ChatGPT MCP OAuth.

In ChatGPT on the web: Plugins > + > Add custom MCP server > Connection: Tunnel, select the tunnel, and configure the connection (the private server itself has no authentication). Create and install the plugin. Then open a new chat and select it with @. See https://developers.openai.com/api/docs/guides/custom-mcp-server . If Secure MCP Tunnel is unavailable to your account, an authenticated OAuth 2.1 gateway is needed before using a public HTTPS endpoint; this project does not implement that gateway. Do not expose this server anonymously.

## 3. Try it

- "List my Octopus meters and tariff agreements."
- "Show my electricity consumption yesterday, including the intervals with the most usage. Flag missing periods."
- "Compare my electricity use this week so far against the same days last week."
- "Find the standard unit rates and standing charge for my tariff for the last week."
- "List products available at 2025-01-01T00:00:00Z, then show the regional variants for a product."
- "Use `tariff_ev_rates` to show the published household and device rates for my four-rate Intelligent Octopus agreement."

`tariff_products` lists published products at a timezone-qualified timestamp; `tariff_product` retrieves the product's regional variants. Publication does not establish eligibility, and these tools do not compare costs. Product data may omit restricted tariffs or eligibility criteria; verify region, meter, payment method and product-specific requirements separately.

`tariff_dual_rates` retrieves day and night rates and standing charges for a dual-register electricity tariff. Verify the meter's register allocation and switching times separately; the rates alone cannot allocate half-hour consumption or establish billed costs.

`tariff_ev_rates` retrieves published household day and night unit rates, EV device peak and off-peak unit rates, and standing charges for four-rate electricity tariffs such as newer Intelligent Octopus Go variants. Use `tariff_product` to find a code under `four_rate_ev_electricity_tariffs`, then request up to 31 inclusive UK calendar dates. The tool returns source URLs, original Octopus VAT values, payment methods, and rate validity dates. Rate validity dates describe the published price period. Daily switching times, account-specific EV dispatches, and the price applied to a particular reading require separate data. Older Intelligent Octopus products can publish time windows under `tariff_rates` instead.

Use the MCP responses as inputs to calculations in ChatGPT or Jupyter. The server provides readings, rates, and their provenance for reuse.

Use the supply-point direction and meter-selection status returned by `list_meters`. If a supply point has multiple meter candidates, the account API does not provide enough physical meter validity data to identify the current one safely. Meter data can be late or incomplete. Data uses London calendar dates, including daylight saving transitions. Consumption responses identify agreements overlapping the requested dates. Electricity consumption is reported in kWh. Gas units are resolved for the selected meter using Kraken GraphQL `consumptionUnits`; SMETS1 data is documented as kWh and SMETS2 as m³. If the unit lookup fails or omits a historical meter, the unit remains explicitly unknown. No gas conversion is applied. Standard tariff rates do not fully model Intelligent Octopus dispatch or other special rates: costs are estimates, not bills. The API does not identify separate car consumption from the household meter. This version does not retrieve EV dispatch slots or real-time usage.

### Read Intelligent Octopus devices and dispatches

Call `intelligent_devices` to list device registrations, make/model, device type, simulation flag and Kraken's reported `status.currentState`. Then pass a returned `id` to `intelligent_dispatches(device_id=...)`. The server checks that the device belongs to the configured account before requesting dispatches. Re-registering a device changes its registration ID.

`planned.records` contains device-specific `start`, `end`, `type` and `energyAddedKwh` values. `completed.records` contains **account-wide** `start`, `end`, `delta` and `meta` (source/location) values; these cannot be attributed to the selected charger from this response. Kraken describes completed dispatches as 12 hours behind, in reverse time order. `delta` is energy in kWh, with a negative value for import. Keep this sign and distinguish planned energy from completed dispatch energy and whole-house meter readings.

Each dispatch section reports `ok`, `empty` or `unavailable`. Null data, query errors or invalid intervals produce `unavailable` with null records; successful empty lists remain `empty`. One failed dispatch query does not discard a successful result from the other. Device discovery failures remain tool errors. These queries have an upstream-defined time horizon and no date or pagination parameters; they cannot establish complete historical charging coverage.

`retrieved_at` is the fetch time, not the last successful charger connection. State freshness remains unknown. A broken charger integration can leave registrations visible while dispatch data is empty, unavailable or stale. Neither an empty list nor a reported integration state proves that no charging occurred.

These tools supply read-only evidence for Intelligent Octopus Go analysis. Dispatches do not establish the household's ordinary off-peak schedule, which rate was billed, or eligibility for a discount. Preserve dispatch types and source/location metadata, and corroborate applicability against tariff terms and bills. No charger settings or controls are exposed.

After deployment and refreshing the ChatGPT connection, try: “Use `intelligent_devices`, then show planned and completed dispatches for my charger. Distinguish account-wide records and flag unavailable data.” An empty result can validate access while leaving charging activity unverified.

### Read Octopus charging-session history

Call `intelligent_charging_sessions(device_id=...)` with a vehicle or charge-point registration from `intelligent_devices`. The tool checks membership in the configured account before reading one page of up to 100 sessions. Electricity-meter registrations do not support session history.

Optional `after` and `before` accept timezone-aware ISO timestamps, not UK calendar dates. Kraken uses DateTime cursors here, unlike billing's opaque string cursors. For another page, pass `next_cursor` as `after`, keeping `device_id` and `before` unchanged. An empty page can still have a continuation. When supplied, `after` must precede the continuation and `before` must follow it. Preserve edge cursors and avoid double counting when combining pages; timestamp collisions and upstream boundary inclusivity have not been verified. These inputs do not promise all sessions overlapping a calendar-date window.

Each record preserves session start/end, upstream session kind, `energyAdded.value` and its explicit `unit`, state-of-charge change/final values, and smart-session `chargingType` (`SMART` or `BOOST`). Entries in `problems` include the upstream `__typename`. A `SmartFlexChargingError` entry also includes Kraken's reported `cause` code. Public-session records may omit smart-specific fields. Null energy means unknown. Values retain their source units. [Kraken error causes](https://developer.oegb-kraken.energy/graphql/reference/enums/smartflexchargingerrorcause/)

The result contains one page only; history retention and completeness remain unknown even after the final page. A broken charger integration may yield no useful history. Null/malformed connections and query failures are errors, distinct from successful empty history. Session energy is separate from planned dispatch energy and household import readings. Session costs are not fetched, and these records do not establish billed rates or off-peak eligibility.

After deployment and refreshing the connection, try asking for one page of charging-session history with any reported error causes, missing energy and continuation. Authenticated history has returned sessions and problem type names. Detailed error causes still need an authenticated check. [Schema investigation](docs/CHARGING_SESSIONS.md)

### Check monthly billing

Ask `billing` for a `month` in `YYYY-MM` format, for example `{"month": "2026-10"}`. The tool lists bills issued to the configured Octopus account from 1 through 31 October inclusive. Each document retains its own coverage dates, which can cross calendar months. The search includes statements and invoices issued mid-month. An Electroverse bill can appear if Kraken exposes it as a billing document on this account. Documents billed separately by another provider are outside this search.

For electricity import charge lines, add a `meter_point` from `list_meters` to the monthly request. This requests monthly grouping from the start of the UK month and returns upstream lines intersecting that month. Inspect the actual intervals before summing charges across months. Each row retains the entire upstream amount and quantity. If several agreements overlap the month, request each returned `agreement_id` separately. Existing calls using `day` and `meter_point` still request half-hour grouping for a single day.

For another page, use `next_cursor` as `after` with the same month and filters. For meter queries also supply the selected agreement ID. An empty page can have a continuation. An empty document search means Kraken returned no issued bills for that window after all pages were checked.

Kraken supplies `netAmount`, `numberOfUnits` and `settlementUnit`. Its schema does not specify the currency scale for this amount or identify a final statement in these rows. Confirm the units, tax treatment and statement reconciliation before using a line to infer a billed unit rate.

### Look up statement transactions

Pass the `id` of a `STATEMENT` from `billing(month=...)` to `statement_transactions(statement_id=...)`. Follow each `next_cursor` as `after` with the same statement ID until the cursor is null. A successful empty page can still have a continuation.

To find EV charging entries, search each transaction’s `title`, `note`, and `reasonCode` for “Electroverse” and “Electric Juice”, ignoring case. Report the transaction kind, posting date, statement issue date, and available net, tax, or gross amount in minor currency units. Payments may have only a net amount. Check `isReversed` when Kraken supplies it. A posting date can differ from the charging session date.

### Check billing from the Docker host

Run `docker exec octopusmcp python /app/check_billing.py YYYY-MM` with a month when you expect an issued statement. The check uses the container's existing Octopus configuration and calls Kraken directly. It reports bill and transaction counts without printing account numbers, statement IDs, amounts, or transaction descriptions.

The check follows up to ten bill pages to find the first statement in Kraken's response order, then follows up to ten transaction pages for that statement. `bill_search_complete` tells you whether the bill search reached its last page. `transaction_check` reports whether the transaction lookup completed, hit its page limit, or had no statement to query. An empty transaction result can still confirm that the lookup succeeded. Use the ChatGPT connection separately to verify the Secure MCP Tunnel.

## Estimate export credit

1. Use `list_meters` to find the electricity export supply point, then call `consumption` for its meter and the desired UK dates. Check `coverage` before calculating a total. Keep any import readings separate.
2. Use `applicable_agreements` to identify the export tariff code for each part of the window. For a code like `E-1R-EXAMPLE-A`, use `EXAMPLE` as the candidate product code. Confirm the exact tariff code in the product's regional variants with `tariff_product`, then call `tariff_rates` with `fuel: electricity` and the same date window. The response includes the upstream endpoints, UTC period, units, and empty rate categories.
3. In your client, match each full UTC reading interval to its export agreement and one published unit-rate row. Treat `valid_to` as exclusive and a null bound as open-ended. If several rate rows match, use the applicable payment method when it is known. A null payment method is unspecified. Report any missing or unresolved intervals separately.
4. Multiply exported kWh by the matched pence-per-kWh rate and divide the sum by 100 to estimate the credit in pounds. Use the published VAT field appropriate to the estimate and check statement treatment with Octopus. Standing charges are separate daily amounts. Exported kWh measures energy sent to the grid. Solar generation and self-consumption require separate telemetry.

## Deploy and refresh new MCP tools

When a release adds or changes tools, update the running server, then refresh the tool list in ChatGPT.

1. After the PR is merged, wait for **Build and publish container** to succeed on `main` in GitHub Actions. The workflow builds on pull requests and publishes on pushes to `main`. Each published image has a `latest` tag and a tag for its Git commit. If your OMV stack uses a pinned tag, edit its `image:` line to use the new commit tag before pulling.
2. In **OMV → Services → Compose → Files**, select the Octopus MCP stack. Click **Pull**, then **Up**. Compose recreates the container when the image changes, so there is no need to take the stack down first.
3. In **ChatGPT on the web → Plugins**, open the existing Octopus Energy connection and click **Refresh** to load its updated tool list. [OpenAI's refresh instructions](https://developers.openai.com/apps-sdk/deploy/connect-chatgpt#refresh-metadata)
4. Start a new conversation, select Octopus Energy with `@`, and ask it to call a newly added tool. For tariff discovery, try “Use `tariff_products` to list products available at `2026-11-17T00:00:00Z`.” A successful call to an older tool confirms connectivity only.

If a new tool is missing, open **OMV → Services → Compose → Containers**, select the `octopusmcp` container, and click **Inspect**. Compare its top-level `Image` field to the `Id` shown under **Services → Compose → Images → Inspect** for the repository and tag you just pulled. The registry manifest digest and the Docker image ID are different identifiers. Share only the `Image` field if you need help, since the full container Inspect output can contain credentials.

If the image ID matches, use **Logs** on that same container while making a read-only request from ChatGPT. For example, request standard rates for public tariff `E-1R-AGILE-24-10-01-A` on a specific date, then look for the matching tariff code and date near the bottom of the logs. A matching request confirms the tunnel reaches that container. If the new tool still does not appear, check the ChatGPT connection's refresh and the tool list in a new conversation. If the request is missing from the container's logs, check the tunnel target and its `/mcp` path.

## Container publishing

The workflow also tags each published image with its Git commit SHA. For reproducible deployments, replace `latest` in `compose.yaml` with the desired commit SHA. Publishing uses the repository's `GITHUB_TOKEN` and `packages: write` permission; check the Actions run if publishing fails. The image is currently built for linux/amd64, suitable for the Dell PowerEdge R230.

## Status

After the Phase 2 deployment on OpenMediaVault and a ChatGPT connection refresh, all three discovery tools passed a live test through the Secure MCP Tunnel. The checks covered the published product list, regional tariff variants, and day and night rates and standing charges for a sample dual-register tariff. If a tool fails, share the error with account identifiers and secrets removed. To revoke a leaked key, use your Octopus developer settings.
