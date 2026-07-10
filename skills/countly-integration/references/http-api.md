# Countly raw HTTP ingestion API (`/i`)

For server-side/backend integrations, custom SDKs, or debugging what an SDK
sends. Full reference: https://support.countly.com → "Server API Reference"
and "SDK Development Guide".

## Basics

- Endpoint: `https://your.server.com/i` — GET with query string or POST
  `application/x-www-form-urlencoded`. Crash payloads and anything near
  ~2 KB should be POST.
- **Required on every request**: `app_key`, `device_id`.
- The server identifies the user as `sha1(app_key + device_id)` — identity
  is per-app; the same device_id in two apps is two users.
- Success = HTTP 2xx, JSON body with `"result"` (usually `"Success"`).
  Anything else: keep the request in a queue and retry in order (FIFO) —
  ingestion is otherwise fire-and-forget.
- Requests are deduplicated server-side (`prevent_duplicate_requests`), so
  make each request unique — include a fresh `timestamp` (ms).

## Recommended base params on every request

| Param | Meaning |
|---|---|
| `timestamp` | 13-digit ms UTC when the data happened (10-digit s accepted) |
| `hour` | local hour 0–23 |
| `dow` | day of week, 0=Sunday … 6=Saturday |
| `tz` | timezone offset in minutes (UTC+2 → `120`) |
| `sdk_name`, `sdk_version` | identify your integration |
| `av` | app version |

Without `timestamp`, the server stamps arrival time — fine for realtime,
wrong for batched/backfilled data.

## Sessions

```
/i?app_key=K&device_id=D&begin_session=1
   &metrics={"_os":"Android","_os_version":"14","_device":"Pixel 8",
             "_app_version":"1.2.0","_resolution":"1080x2400",
             "_locale":"en_US","_carrier":"...","_density":"XXHDPI",
             "_store":"com.android.vending","_browser":"...","_device_type":"..."}
/i?app_key=K&device_id=D&session_duration=60        # heartbeat, seconds since last
/i?app_key=K&device_id=D&end_session=1&session_duration=23
```

- Metrics are only processed with `begin_session`; `ip_address` (to override
  geolocation source) likewise only with `begin_session`.
- Sessions ending and re-beginning within the cooldown (15 s default) are
  stitched together; `ignore_cooldown=true` disables.
- `session_duration` values are capped by `session_duration_limit`
  (86400 s default); negative values are corrected to 30.

## Events

```
/i?app_key=K&device_id=D&events=[
  {"key":"Purchase","count":1,"sum":9.99,"dur":0,
   "segmentation":{"plan":"pro","method":"card"},
   "timestamp":1710000000000,"hour":14,"dow":2}
]
```

- `key` required; `count` int ≥1 (default 1); `sum` float (may be negative);
  `dur` float seconds ≥0; per-event `timestamp`/`hour`/`dow` optional.
- Segmentation values: string, int, double, bool, or arrays of those —
  anything else is dropped. Arrays are truncated to 10 elements server-side.
- Keys starting with `[CLY]_` are reserved for internal events
  (`[CLY]_view`, `[CLY]_session`, `[CLY]_crash`, `[CLY]_star_rating`,
  `[CLY]_nps`, `[CLY]_survey`, `[CLY]_push_action`, `[CLY]_action`,
  `[CLY]_consent`, `[CLY]_apm_*` …) — never use the prefix for custom events.

### Views over HTTP

A view is an internal event:

```json
[{"key":"[CLY]_view","count":1,
  "segmentation":{"name":"Checkout","visit":1,"segment":"Android","start":1}},
 {"key":"[CLY]_view","count":1,"dur":42,
  "segmentation":{"name":"Checkout"}}]
```

`visit:1` marks a view start (`start:1` only on the first view of the
session); a follow-up without `visit` carrying `dur` closes it. Reserved
segmentation keys: `name, visit, start, exit, bounce, dur, segment, view,
domain, platform` (+ on web `utm_*`, `referrer`).

## User details

```
/i?app_key=K&device_id=D&user_details={
  "name":"Jane Doe","username":"jane","email":"jane@x.com",
  "organization":"ACME","phone":"...","picture":"https://...",
  "gender":"F","byear":1990,
  "custom":{
    "plan":"pro",
    "$inc":{"total_purchases":1},
    "$max":{"high_score":300},
    "$setOnce":{"signup_source":"organic"},
    "$addToSet":{"tags":"beta"},
    "$push":{"badges":"gold"},
    "$pull":{"tags":"alpha"}
  }
}
```

- Operators: `$inc, $mul, $min, $max, $setOnce, $push, $addToSet, $pull`.
- Plain keys in `custom` are direct sets. Setting a predefined field or
  custom property to `""`/`null` unsets it.
- Server limits: 20 distinct custom properties (default), arrays keep the
  last 50 elements, keys sanitized (`$` stripped, `.` → `:`).

## Crash

Always POST:

```
crash={"_error":"<stack trace>","_name":"NullPointerException in Checkout",
  "_nonfatal":false,"_logs":"breadcrumb1\nbreadcrumb2",
  "_custom":{"plan":"pro"},
  "_os":"Android","_os_version":"14","_app_version":"1.2.0",
  "_device":"Pixel 8","_manufacture":"Google","_resolution":"1080x2400",
  "_run":934,"_background":false,"_ram_current":1024,"_ram_total":4096,
  "_disk_current":100,"_disk_total":512,"_bat":85,"_orientation":"portrait",
  "_root":false,"_online":true,"_muted":false}
```

- Minimum accepted: `_error`, `_app_version`, `_os`.
- `_nonfatal:true` = handled exception. Crash grouping is
  `sha1(os + error + app + nonfatal)` — keep stack traces stable (no
  timestamps/addresses in the error text) or every crash becomes its own group.
- Platform extras: `_native_cpp` (Android NDK), `_binary_images`,
  `_build_uuid`, `_executable_name`, `_architecture`, `_app_build`,
  `_plcrash` (iOS), `_javascript:true` + `_not_os_specific:true` (web/JS).

## Consent

Full-state snapshot on every change:

```
/i?app_key=K&device_id=D&consent={"sessions":true,"events":true,"views":true,
  "location":false,"crashes":true,"users":true,"push":false,
  "star-rating":true,"remote-config":true,"apm":false,"feedback":true}
```

## Identity merge

```
/i?app_key=K&device_id=stableUserId&old_device_id=oldAnonymousId&timestamp=...
```

Merges the old user's history into the new identity server-side (the doc
with the earlier last-seen survives as the base; properties merge). Send it
once at **first** login; it's an expensive operation — never on every
request, and never as part of a logout flow (on logout keep using the same
device_id; a later login as a different user just starts sending the new
device_id, without `old_device_id`).

## Bulk endpoint (server-to-server batching)

```
POST /i/bulk
requests=[
  {"device_id":"D1","begin_session":1,"metrics":{...},"timestamp":...},
  {"device_id":"D1","events":[...],"timestamp":...},
  {"device_id":"D2","app_key":"OTHER_KEY","events":[...]}
]
&app_key=K
```

Each item is a complete `/i` payload; `device_id` per item is required,
`app_key`/`ip_address`/`country_code`/`city` may be set per item or
inherited from the top level.

## Checksums

If the app has a "salt for checksum" configured, every request must append
`checksum256=SHA256(payloadWithoutChecksumParam + salt)` (or legacy SHA-1
`checksum`) or it is rejected.

## Server limits recap

Defaults from server config (Management → Settings; per-app overrides
possible): 500 unique event keys, 100 segmentation keys/event, 1,000 unique
values/segmentation key, 1,000 metric values, 20 custom user properties,
array segmentation truncated to 10 elements, session duration cap 86,400 s.
Excess is dropped/aggregated silently — design under the limits.
