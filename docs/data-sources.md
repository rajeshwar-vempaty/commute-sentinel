# Data Sources

Verified against official documentation (August 2026). Distinguishes verified facts from implementation assumptions.

## 511 SF Bay — GTFS-Realtime Transit

| Field | Value | Status |
|-------|-------|--------|
| Docs | https://511.org/open-data/transit | Verified |
| Trip Updates | `GET https://api.511.org/transit/tripupdates?api_key={key}&agency={id}` | Verified |
| Vehicle Positions | `GET https://api.511.org/transit/vehiclepositions?api_key={key}&agency={id}` | Verified |
| Service Alerts | `GET https://api.511.org/transit/servicealerts?api_key={key}&agency={id}` | Verified |
| Static GTFS | `GET https://api.511.org/transit/datafeeds?api_key={key}&operator_id={id}` | Verified |
| Auth | Query param `api_key` | Verified |
| Format | Trip Updates / Vehicle Positions: Protocol Buffers. Service Alerts: protobuf/XML/JSON | Verified |
| Regional feed | `agency=RG` consolidates regional GTFS-RT | Verified |
| Rate limit | 60 requests / 3600 seconds per token (shared across 511 endpoints) | Verified |

**MVP decision:** Poll regional Trip Updates and Service Alerts with `agency=RG`. Defer Vehicle Positions unless needed.

## 511 SF Bay — Traffic Events

| Field | Value | Status |
|-------|-------|--------|
| Docs | https://511.org/open-data/traffic , Traffic_2026.pdf v1.7 | Verified |
| Endpoint | `GET https://api.511.org/traffic/events?api_key={key}` | Verified |
| Format | JSON (default) Open511 events | Verified |
| Coverage | Freeways and state highways, 9-county Bay Area | Verified |
| Rate limit | Shared 60/hour token | Verified |

## 511 SF Bay — WZDx

| Field | Value | Status |
|-------|-------|--------|
| Endpoint | `GET https://api.511.org/traffic/wzdx?api_key={key}` | Verified |
| Format | GeoJSON WZDx | Verified |
| Optional filters | `includeAllDefinedEnums`, `allActiveAndFutureEvents` | Verified |

## National Weather Service

| Field | Value | Status |
|-------|-------|--------|
| Docs | https://www.weather.gov/documentation/services-web-api | Verified |
| Base | `https://api.weather.gov` | Verified |
| Points | `GET /points/{lat},{lon}` | Verified |
| Hourly forecast | Follow `properties.forecastHourly` from points | Verified |
| Alerts | `GET /alerts/active?point={lat},{lon}` | Verified |
| Auth | Required `User-Agent` with app identity + contact email | Verified |
| Rate limit | Not public; retry ~5s on limit | Verified |

## OpenTripPlanner

| Field | Value | Status |
|-------|-------|--------|
| Version pin | `opentripplanner/opentripplanner:2.9.0` | Verified stable release |
| GraphQL | `POST http://{host}:8080/otp/gtfs/v1` | Verified |
| Journey query | `planConnection` | Verified |
| Java | OTP 2.9 docs require Java 25+ (image bundles JVM) | Verified |
| MVP | Deterministic stub until OTP Compose profile enabled | Assumption |

## MCP Python SDK

| Field | Value | Status |
|-------|-------|--------|
| Package | `mcp>=2,<3` | Verified |
| Server class | `MCPServer` (v1 `FastMCP` renamed) | Verified |
| Transports | stdio (primary), Streamable HTTP | Verified |

## Source capability matrix

| Source | Delay | Cancel | Alerts | Geometry | Used in risk MVP |
|--------|-------|--------|--------|----------|------------------|
| 511 Trip Updates | Yes | Yes | No | No | Primary |
| 511 Service Alerts | Indirect | Indirect | Yes | No | Primary |
| 511 Traffic | Indirect | No | Yes | Yes | Secondary |
| 511 WZDx | Indirect | No | Yes | Yes | Secondary |
| NWS Forecast | Precip | No | No | Grid | Secondary |
| NWS Alerts | Weather risk | No | Yes | Yes | Secondary |
| OTP | Alternatives | N/A | N/A | Legs | When risk high |
