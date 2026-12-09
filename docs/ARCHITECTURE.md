# Octopus MCP architecture

Octopus MCP serves one configured Octopus Energy account. Clients retrieve interval readings, meter metadata and published prices for analysis in ChatGPT or Jupyter. The Python process has no application database. Tool results, including household identifiers and usage, travel back to the client and are subject to its retention settings.

## Running system

```mermaid
flowchart LR
    Client[ChatGPT] --> Tunnel[OpenAI Secure MCP Tunnel]
    Tunnel --> Host["Host loopback · port 8765"]
    Local[Local MCP client] --> Host
    Host --> Service["FastMCP /mcp · container port 8000"]
    Service -->|Account, consumption, products and rates| REST[Octopus REST API]
    Service -->|Token exchange, gas units, billing and Intelligent data| Kraken[Kraken GraphQL API]
    Service -->|Optional allowlisted state and history GETs| HA[Home Assistant REST API]
```

The tunnel is configured separately by the operator. Compose publishes the container's `0.0.0.0:8000` listener on `127.0.0.1:8765`. FastMCP serves stateless Streamable HTTP with JSON responses. The application has no caller authentication. Any caller with network access to the listener can use the configured account, including peers that can reach the container directly. Meter ownership checks limit the selected meter to that account. The deployment guide covers tunnel setup and verification. [README](../README.md)

### Tool surface

Twelve synchronous tools are registered in [server.py](../server.py). The optional Home Assistant adapter lives in [home_assistant.py](../home_assistant.py); the Octopus domain logic and adapters remain in the server.

| Tool | Data flow and result |
| --- | --- |
| `solar_generation` | Reads one server-configured Home Assistant solar energy entity and bounded history for UK dates. Returns raw samples and quality flags; no calculated interval energy. |
| `intelligent_devices` | Queries configured-account Kraken device registrations and reported integration state; freshness remains unknown. |
| `intelligent_dispatches` | Validates device ownership, then independently reads device-specific planned dispatches and account-wide completed dispatches (12-hour delay). Empty and unavailable sections differ. No billing rate is inferred. |
| `billing` | Lists configured-account bills by calendar month of issue. With an import meter point, retrieves charge lines for a UK month or a legacy day query. |
| `statement_transactions` | Reads one cursor page of transactions from an issued statement under the configured account. |
| `list_meters` | Reads account properties and groups meter candidates and agreements by supply point. Returns the compatible flat meter list alongside selection metadata. |
| `consumption` | Matches fuel, point and serial against the account inventory before fetching readings. Returns sorted half-hours, coverage gaps, overlapping agreements and measurement metadata. |
| `tariff_products` | Pages through published products at a timezone-aware instant. Household eligibility is unknown. |
| `tariff_product` | Retrieves one product and its regional variants. |
| `tariff_rates` | Retrieves published standard unit rates and standing charges for electricity or gas, with source URLs, the UTC request window and units. Clients use the export agreement when pricing export readings. |
| `tariff_dual_rates` | Retrieves electricity day, night and standing-charge records. |
| `tariff_ev_rates` | Retrieves four published electricity rate bands and standing charges, with source URLs and empty categories. |

Consumption and rate requests accept up to 31 inclusive UK dates. Local midnight boundaries in `Europe/London` define a half-open UTC window. Consumption excludes out-of-window readings, rejects duplicate or misaligned half-hours and represents gaps explicitly. A UK day can contain 46, 48 or 50 half-hours. Agreement validity and physical meter installation dates are separate facts. Multiple serials can remain ambiguous even when one agreement is active.

Electricity consumption is in kWh. Gas readings retain the reported unit where available. A failed metadata lookup returns readings with a unit status of `lookup_failed`, while an absent meter unit yields `unavailable_for_meter`. Clients combine usage and prices, preserving VAT basis, validity periods, payment method, and the distinction between pence/kWh and pence/day. Published bands alone cannot establish switching hours or account-specific EV dispatch.

### Credentials, requests and failures

The process reads `OCTOPUS_ACCOUNT_NUMBER` and `OCTOPUS_API_KEY` at startup. REST GETs use HTTP Basic authentication against the Octopus API. For gas metadata, billing and Intelligent data, the service posts the key to the fixed Kraken GraphQL token endpoint, then sends the returned token in the Authorization header to that same endpoint. This token exchange supports read-only energy queries.

Each tool call reuses one HTTPX client for its REST requests, including the account lookup for consumption and all rate categories for a tariff. REST pagination permits up to 20 pages per collection and 40 requests per call. The client streams uncompressed JSON and permits up to 2 MiB per response and 8 MiB across the call. It checks a 45-second REST budget before requests and as headers and body chunks arrive. Each request starts with an HTTPX operation timeout of at most 30 seconds, reduced to the remaining budget. A blocking operation can run until its configured timeout before the next budget check. Gas metadata uses separate GraphQL requests with 30-second HTTPX operation timeouts.

HTTPX disables redirect following. Consumption, product catalogue and rate tools share a validator that requires each page to be a JSON object with a results list, which can be empty. Malformed pages, repeated continuations and exhausted REST budgets fail the entire tool call. REST transport, status and JSON errors produce short tool errors without request URLs or response bodies.

REST GETs resolve pagination links against the REST API base and validate the HTTPS origin before sending Basic credentials. The Kraken host is accessed only through the fixed GraphQL endpoint. Treat request URLs as sensitive because paths can contain account numbers, meter points and serials. [Contributor guide](../AGENTS.md)

### Packaging and release

The Python 3.12 image runs under UID/GID 65534. Compose sets a read-only filesystem, drops Linux capabilities and enables no-new-privileges. CI runs pytest on pushes and pull requests. Container PR builds targeting main build the image locally on the runner. Pushes to main and manual workflow runs publish linux/amd64 images to GHCR tagged with the commit SHA and latest. Updating the running Docker host is a separate operator action. [Container workflow](../.github/workflows/container.yml) · [Compose configuration](../compose.yaml)

## Target design

Extract modules incrementally as changes create a reason to do so. Keep tool registration in the server, isolate transport and credential handling in a client, and group meter selection, interval coverage, UK time windows, tariff discovery and rate normalization by responsibility. Share normalized models where callers need stable contracts. Future adapter work includes bounded retries for transient failures.

The optional Home Assistant adapter currently supplies one allowlisted solar-energy history source, pending private configuration and live validation. It uses a separately configured base URL and bearer token, disables redirects and bounds history responses. Unlike the Octopus REST adapter, its limits are two GETs, 2 MiB per response and 4 MiB total, fewer than 20,000 samples and a 45-second request budget. Unsupported metadata, counter decreases and missing boundaries remain explicit; history completeness is unknown. Charger and battery telemetry remain future work. Keep measured and inferred quantities distinct. Pricing and battery simulation belong in clients. Device control requires its own authorization and safety design. The roadmap tracks live verification and feature status. [Decisions](DECISIONS.md) · [Roadmap](ROADMAP.md)
