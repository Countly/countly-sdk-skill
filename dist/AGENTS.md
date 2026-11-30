# Countly analytics integration

When integrating Countly (adding analytics, events, sessions, user
properties, views, crashes, or login/logout identity), follow the guide
below. Design the data model before writing SDK calls.

---

# Countly Integration Guide for LLMs & AI Agents

# Countly Integration with a Proper Data Collection Model

Countly dashboards (Drill, Funnels, Retention, Cohorts, Flows, User Profiles)
are only as good as the data model behind them. Analytics data is
**retroactive-proof but not retro-fillable**: funnels and cohorts can be
defined later at no cost, but data you didn't collect is gone forever — and
data collected with wrong granularity (high-cardinality event keys, IDs in
segmentation values) actively poisons the dashboard. So the integration order
is always: **design the data model first, write SDK calls second.**

## Workflow

1. **Collect the questions.** Ask the user (or infer from the product) which
   questions the dashboard must answer. Write them down explicitly —
   e.g. "Where do users drop off during onboarding?", "Do paying users retain
   better?", "Which plan tier crashes most?"
2. **Map each question to a Countly feature and its required data**
   (table below). This yields the tracking plan: which events, which
   segmentation keys, which user properties, whether sessions/views/crashes
   are needed.
3. **Choose the identity strategy** (section below) — this is the hardest
   thing to change later.
4. **Write the tracking plan down** in `.countly/implementation-plan.json`,
   the file the Countly MCP server also uses: event keys, segmentation keys
   with their allowed values, user properties, who sets them and when. The
   format is in the “The tracking plan file” section below.
   Get the person's approval before you write code. If a Countly MCP server
   is connected, run its `plan_implementation` command instead: it writes the
   same file and keeps the plan on the server.
5. **Implement**: init → consent (if required) → identity → sessions →
   events/views/user properties → crashes. Per-SDK method names are in
   the “Countly SDK method cheat sheet” section below; raw HTTP API for
   server-side integrations is in the “Countly raw HTTP ingestion API (`/i`)” section below.
6. **Verify** against the checklist at the end.

## When Countly sources disagree

Use each source for what it knows best:

- **Server facts** (limits, the features the server has, SDK behavior
  settings, the app key): a connected Countly MCP server is right. The limits
  in this skill are defaults only.
- **The SDK version** the app uses: the app's own build files are right
  (Gradle files, `Package.resolved`, `pubspec.lock`, the npm lock file).
- **Steps and checks**: this skill is right.
- **Exact SDK calls**: the SDK documentation for the version in the app is
  right (see References).

## What powers what — question → data mapping

| Dashboard question | Feature | Data it needs |
|---|---|---|
| How many/active users, new vs returning, session length, top countries/devices/versions | Analytics overview | **Sessions** (begin/update/end) + metrics sent with begin_session |
| Where do users drop off in flow X? | Funnels | **Events** — one event per step (or one event + step segmentation), consistent per-user identity |
| Do users come back? (Day-N retention) | Retention | **Sessions** (session retention) or a specific **event** (event retention) |
| Which users did X but not Y? Target/segment them | Cohorts | **Events** + **custom user properties** |
| Ad-hoc: "signups from Germany on Android with plan=pro" | Drill | Events with rich **segmentation** + **user property** snapshot (captured automatically at event time) |
| What paths do users take? | Flows | **Events or views** in sequence |
| Which screens/pages are used, time-on-screen, bounces | Views analytics | **Views** with normalized names |
| Is the app stable? Which version/device crashes? | Crashes | Automatic crash handler + handled exceptions + breadcrumbs |
| Who is this user? (support lookups, tier breakdowns) | User Profiles | **user_details** predefined + custom properties |
| How do users rate us / NPS? | Feedback | Feedback widgets (server-configured, one SDK call) |

If a question maps to no collected data, the dashboard cannot answer it —
add the event/property now, not when someone asks.

## Identity strategy (decide first)

Countly identifies users by `device_id`; internally the user is
`sha1(app_key + device_id)`, so identity is per-app and merging is a real
server-side operation. Four documented strategies — pick one deliberately:

1. **Device-based (default)** — SDK-generated ID, no login concept. Fine for
   anonymous-only products.
2. **Known users only** — init Countly only after login, passing the stable
   user ID as device ID. No anonymous data at all.
3. **No anonymous data, but init early** — start SDK in temporary/offline ID
   mode; on login call `setID(userId)` (queued data gets re-stamped and
   flushed); on logout re-enter temporary mode.
4. **Anonymous → merge on login (most common for consumer apps)** — start
   with SDK-generated ID; on **first** login call `setID(userId)`. Because
   the previous ID was SDK-generated, the server **merges** the anonymous
   history into the known user. On **logout, do nothing** — leave the device
   ID as is. On a later login, compare: if the same user, do nothing; if a
   different account, call `setID(newUserId)` — the current ID is
   developer-supplied, so it switches **without** merging, which is exactly
   right for an account change.

Rules that prevent painful surprises:
- `setID` merges **only** when the current ID is SDK-generated. If the
  current ID is developer-supplied, it switches identity **without** merge —
  a new user is created, the session ends, timed events are dropped, and
  **consent is reset**.
- Merging is a costly server-side operation — design for **at most one merge
  per user** (the first login). Never reset to a fresh anonymous ID on
  logout: every logout→login cycle would mint a new anonymous user and force
  another merge.
- Use the same user ID across platforms if cross-device identity matters.
- Prefer an opaque customer/user ID over email as device_id — the identifier
  rides in every request and log, so email there is PII exposure. If the
  organization's privacy policy permits it, email is acceptable (it makes
  finding users in the dashboard easier); either way **normalize
  developer-supplied IDs before every `setID`** (lowercase, trim) —
  `Jane@X.com` and `jane@x.com` are two different users.

## Sessions

Sessions anchor retention, loyalty, session frequency/duration, and carry the
device metrics (OS, version, device, resolution, carrier, locale, app
version). **Always enable session tracking** unless the integration is a
stateless backend service.

- Mobile SDKs track sessions automatically (foreground/background). Web
  requires opting in: `Countly.track_sessions()`.
- The wire model is `begin_session=1` (+ metrics) → `session_duration=N`
  heartbeat every ~60 s → `end_session=1`. The server merges sessions that
  restart within the cooldown window (15 s default).
- Metrics are only accepted with `begin_session` — a mid-session app-version
  change shows up on the next session.
- Server caps a single reported duration (`session_duration_limit`,
  default 86400 s).
- Use manual session control only for non-standard lifecycles (kiosk apps,
  media players, server-side); otherwise automatic is correct.

## Events — the heart of the data model

An event is `{key, count, sum, dur, segmentation}`. Design rules, each of
which exists because of a hard server limit or a dashboard behavior:

**Few keys, rich segmentation.** The server allows 500 unique event keys per
app, but a good model uses 20–80. One `Purchase` event segmented by
`{category, paymentMethod, plan}` beats `PurchaseBook`/`PurchaseSub`/… —
funnels, drill and flows all work by filtering segmentation, and every extra
key clutters every event dropdown in the dashboard.

**Segmentation values must be low-cardinality.** Max 1,000 distinct values
per segmentation key before aggregated views degrade. Good values: enums,
booleans, bucketed numbers (`"1-10"`, `"11-50"`), normalized names. Never
put user IDs, emails, timestamps, raw URLs, session IDs, or free text in
segmentation — that data belongs in user properties, or nowhere.

**Name for humans.** Keys like `signup-completed`, `Subscription Upgraded` —
clear, consistent casing, under 30 characters, no `[CLY]_` prefix (reserved
for internal events). Pick one convention and state it in the tracking plan.

**Use the built-in numeric fields.** `sum` for monetary/numeric totals
(revenue: `{key:"Purchase", sum: 9.99}`), `dur` for durations, `count` for
batched occurrences. Don't smuggle numbers into segmentation strings — `sum`
and `dur` get proper aggregation and Drill math.

**Timed events** (`startEvent`/`endEvent`) measure durations with the start
timestamp preserved. They're cleared on identity change without merge — don't
span login boundaries with them.

**Milestones and state changes are events too.** "Completed onboarding",
"Trial expired", "Upgraded plan" — a transaction, an action, or a milestone
each deserve an event; UI minutiae (every button hover) do not. Start small
and add; deleting a bad event key later doesn't remove its historic cost.

## User properties

Sent as `user_details`. Two kinds:

- **Predefined**: `name, username, email, organization, phone, picture,
  gender, byear` — use these, they get first-class UI treatment. Setting a
  property to `""` deletes it.
- **Custom** (`custom: {...}`): default limit is **20 distinct custom
  properties per app** — treat it as a budget. A property earns its slot by
  being (a) stable or slowly changing and (b) useful for segmenting other
  data. `plan_tier`, `signup_source`, `company_size_bucket`: yes.
  `last_button_clicked`, `connection_type`: no — those are event segmentation.

Modifier operations (`increment`, `multiply`, `max`, `min`, `setOnce`,
`push`, `pushUnique`, `pull`) update server-side without read-modify-write —
use `increment` for lifetime counters (`total_purchases`), `max` for
high-water marks, `setOnce` for first-touch attribution, `pushUnique` for
tag lists (arrays keep max 50 elements). Call `save()`
(`Countly.userData.save()` on Web) after a set of changes; it sends them at
once. Current SDKs also send waiting changes before the next event or
session request; older SDKs, for example Web before 25.4.4, send nothing
until `save()`.

Every event automatically snapshots the user's properties at event time —
that's what makes "purchases by plan tier" work in Drill without adding
`plan` to every event. Keep properties current and events stay queryable.

## Views

Views feed page/screen analytics and Flows. The single most common
integration mistake: **unbounded view names**. `/order/1234` as a view name
exhausts the server's view limit and silently stops recording new views.
Normalize to route patterns: `/order/:id`, `Checkout`, `ProductDetail`.

- Web: `Countly.track_pageview()` auto-tracks; pass a name for SPAs or
  override `Countly.getViewName` to normalize URLs.
- Mobile: prefer **manual** `startView("Human Name")` over automatic
  activity/ViewController tracking — auto-collected class names
  (`MainActivityV2Fragment`) make dashboards unreadable.
- View segmentation exists but reserved keys (`name, visit, start, exit,
  bounce, dur, segment, view, domain, platform`) must not be overridden.

## Crashes

Enable automatic crash reporting at init (one config flag on mobile,
`Countly.track_errors()` on web). Then:

- Record **handled** exceptions in every significant catch block
  (`recordHandledException` / `log_error`) — nonfatal errors are where
  quality problems show up before they become crash spikes.
- Leave **breadcrumbs** (`addCrashBreadcrumb` / `add_log`) at navigation and
  state-change points; the last 100 are attached to the next crash.
- Add global crash segmentation for dimensions you'll triage by
  (e.g. `plan`, `ab_variant`).
- Upload symbol files (dSYM / ProGuard mapping / JS source maps) in CI so
  stack traces are readable.

## Consent (GDPR)

If the app needs consent, enable enforcement at init (`require_consent` /
`setRequiresConsent(true)`) — the SDK then collects nothing until per-feature
consent is given: `sessions, events, views, location, crashes, users,
attribution, push, star-rating, remote-config, apm, feedback, ...`.
The SDK does **not** persist consent choices — the app must store them and
re-provide on every init. Identity change without merge resets all consent.

## Server limits cheat sheet (defaults, configurable server-side)

| Limit | Default |
|---|---|
| Unique event keys per app | 500 |
| Segmentation keys per event | 100 |
| Unique values per segmentation key | 1,000 |
| Elements kept from an array segmentation value | 10 |
| Custom user properties | 20 |
| Elements in a custom-property array | 50 |
| Key length (event/view/segmentation/property) | 128 chars |
| String value length (SDK truncation) | 256 chars |
| Session duration per report | 86,400 s |
| SDK event queue flush threshold | 100 events |

Hitting a limit is silent from the app's perspective — the server drops or
aggregates the excess. Design under the limits; don't plan to raise them.

## Verification checklist

Before calling the integration done, verify with the SDK's debug logging on
and the Countly dashboard (or `/i` responses — 2xx JSON with `"result"`):

- [ ] Sessions appear (Analytics → Overview shows the test device; session
      duration grows with the heartbeat).
- [ ] Every event in the tracking plan fires with the exact planned key and
      segmentation (Events → All Events; check segmentation dropdowns show
      the expected values, and nothing high-cardinality).
- [ ] Login flow: anonymous activity merges into the known user (User
      Profiles shows one user, not two, after login).
- [ ] Logout leaves the device ID unchanged (strategy 4) or re-enters
      temporary mode (strategy 3) — no fresh anonymous ID; logging into a
      *different* account switches identity without merging the two
      accounts' data.
- [ ] View names are bounded (no IDs/query strings in Analytics → Views).
- [ ] A forced test crash and a handled exception both appear in Crashes,
      symbolicated, with breadcrumbs.
- [ ] User properties appear on the profile; an event fired after a property
      change carries the new value in Drill.
- [ ] If consent is enforced: nothing is sent before consent; each feature
      starts flowing when its consent is granted.

## References

- the “Countly SDK method cheat sheet” section below — exact init/method
  names per SDK (Web/JS, Android, iOS, Flutter, React Native). Read the
  section for the platform being integrated before writing code.
- the “Countly raw HTTP ingestion API (`/i`)” section below — raw `/i` HTTP API
  (params, wire formats for events/user_details/crash/consent, bulk
  endpoint). Read for server-side/backend integrations or when debugging
  what the SDK sends.
- the “The tracking plan file” section below —
  the format of the tracking plan in `.countly/implementation-plan.json`.
- SDK docs: https://github.com/Countly/countly-sdk-documentation, a daily
  Markdown copy of the help center that assistants can read. Read the raw
  files from
  `https://raw.githubusercontent.com/Countly/countly-sdk-documentation/master/`,
  in this order:
  1. the feature guide in `sdk-hub/integrating-features/` (push
     notifications, journeys, remote config, A/B testing, feedback widgets);
  2. the short code for every SDK in `sdk-hub/quick-access/`;
  3. for details, the SDK page: `sdk-hub/sdk-specs/<sdk>.md` for the current
     version, or `archive/<major>/<sdk>-<version>.md` for an older one. Read
     the SDK version in the app first. When a page has a folder of the same
     name, read the `README.md` in it and open only the part you need.

  Use the `.md` files, not the `.html` files. People can open the same
  article on https://support.countly.com through the `url` line at the top
  of each file. Other guides, such as the Server API Reference, "Designing
  Events" and the Integration Strategy series, are on
  https://support.countly.com.



---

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


---

# The tracking plan file

Write the tracking plan to `.countly/implementation-plan.json` in the app's
repository. A connected Countly MCP server writes and reads the same file
through its `plan_implementation` command; when one is connected, follow the
format the server gives. Without a server, write at least the parts below.

```json
{
  "version": 2,
  "app": { "name": "Acme Shop", "platforms": ["ios", "android"] },
  "questions": [
    { "id": "q1", "question": "Where do users drop off between signup and first order?",
      "capability": "funnel", "events": ["signup_completed", "order_placed"] }
  ],
  "identity": { "strategy": "anonymous_then_merge", "user_id": "internal customer id, lowercased" },
  "analytics": {
    "sessions": true,
    "views": { "naming": "route pattern", "examples": ["/product/:id", "Checkout"] },
    "events": [
      { "key": "order_placed", "status": "new",
        "description": "Customer completed checkout and payment succeeded",
        "segments": [
          { "name": "payment_method", "type": "string", "required": true, "values": ["card", "wallet", "cod"] },
          { "name": "first_order", "type": "boolean" }
        ],
        "sum": "order total in the store currency",
        "cardinality_estimate": 6,
        "sites": [ { "file": "src/checkout/confirm.ts", "where": "after payment succeeds" } ] }
    ],
    "user_properties": [
      { "key": "orders_count", "type": "number", "set_via": "increment", "description": "Lifetime orders" }
    ],
    "crashes": true,
    "consent": { "required": true, "features": ["sessions", "events", "views", "crashes", "users"] }
  }
}
```

- `questions`: the dashboard questions from step 1 of the workflow, each with
  the Countly feature that answers it (`capability`: funnel, retention, drill,
  cohort, views, flows, formula, journey) and the events it needs.
- `identity.strategy`: a short name for the identity strategy you chose, for
  example `anonymous_then_merge`.
- `status` of an event: `new` (to add), `existing` (already sent; listed
  because a question uses it), `modified` (gains segments).
- `segments`: every segmentation key with its type, and its allowed values
  when they are a fixed list.
- `cardinality_estimate`: the number of distinct segment-value combinations
  you expect. Flag anything above a few hundred.
- `sites`: where in the code the event is sent, so a reviewer can find it.

Show the person a short summary of the plan (questions, events with their
segments, identity), not the raw JSON, and get their approval before you
write code.


---

# Countly SDK method cheat sheet

Exact API names per SDK, written for the 26.1.x SDKs (the iOS user profile
calls need iOS SDK 26.1.2 or later). When versions matter, read the SDK page
for the app's version in https://github.com/Countly/countly-sdk-documentation:
`sdk-hub/sdk-specs/<sdk>.md` for the current version, `archive/<major>/` for
older ones.
App Key comes from Management → Applications on the Countly server — it is
NOT the API key. Server URL is the scheme+host of the Countly server.

## Web / JavaScript

```js
Countly.init({
  app_key: "YOUR_APP_KEY",
  url: "https://your.server.com",
  // require_consent: true,        // GDPR enforcement
  // remote_config: true,
  // offline_mode: true,           // temporary-ID strategy
});

// Sessions (opt-in on web!)
Countly.track_sessions();

// Events
Countly.add_event({ key: "Purchase", count: 1, sum: 9.99,
                    segmentation: { plan: "pro", method: "card" } });
Countly.start_event("Checkout");            // timed
Countly.end_event("Checkout");              // or end_event({key, segmentation,...})
Countly.cancel_event("Checkout");

// Views (auto-uses location.path; pass name/normalize for SPAs)
Countly.track_pageview();                    // or track_pageview("Checkout")
Countly.getViewName = (name) => name.replace(/\/order\/\d+/, "/order/:id");

// User profile
Countly.user_details({ name: "Jane", email: "jane@x.com",
                       custom: { plan: "pro" } });
Countly.userData.set("plan", "pro");
Countly.userData.increment("logins");        // set_once, increment_by, multiply,
Countly.userData.max("high_score", 300);     // max, min, push, push_unique, pull
Countly.userData.save();                     // sends queued modifiers now (25.4.4+: also before the next event or session)

// Identity
Countly.get_device_id(); Countly.get_device_id_type();
Countly.set_id("stableUserId");              // merges only if current ID is SDK-generated
Countly.enable_offline_mode();
Countly.disable_offline_mode("stableUserId");

// Crashes
Countly.track_errors({ app_area: "checkout" });   // automatic, with global segments
Countly.log_error(err, { step: "payment" });      // handled exception
Countly.add_log("user tapped pay");               // breadcrumb

// Consent (with require_consent: true)
Countly.add_consent(["sessions", "events", "views", "crashes", "users"]);
Countly.remove_consent(["location"]);

// Feedback widgets
Countly.feedback.showNPS();  // showSurvey(), showRating(); optional nameIDorTag arg
```

Async mode: push calls onto `Countly.q`, e.g.
`Countly.q.push(['add_event', {key: "x"}])`.

## Android (Java/Kotlin)

Needs `INTERNET` + `ACCESS_NETWORK_STATE`. Init in `Application.onCreate`;
if not using an Application subclass, call `Countly.sharedInstance()
.onStart(activity)` / `.onStop()` in every activity.

```java
CountlyConfig config = new CountlyConfig(appContext, APP_KEY, SERVER_URL);
config.crashes.enableCrashReporting();
// config.setRequiresConsent(true);
// config.enableTemporaryDeviceIdMode();          // offline strategy
// config.views.enableAutomaticViewTracking();    // prefer manual views
Countly.sharedInstance().init(config);

// Events
Countly.sharedInstance().events().recordEvent("Purchase", segMap, 1, 9.99);
Countly.sharedInstance().events().startEvent("Checkout");
Countly.sharedInstance().events().endEvent("Checkout");   // or (key, seg, count, sum)
Countly.sharedInstance().events().recordPastEvent(key, seg, count, sum, dur, tsMs);

// Views
Countly.sharedInstance().views().startView("ProductDetail", seg);
Countly.sharedInstance().views().startAutoStoppedView("Home");  // ends when next starts
Countly.sharedInstance().views().stopViewWithName("ProductDetail");
Countly.sharedInstance().views().setGlobalViewSegmentation(seg);

// User profile
Countly.sharedInstance().userProfile().setProperty("plan", "pro");
Countly.sharedInstance().userProfile().setProperties(map);  // predefined + custom
Countly.sharedInstance().userProfile().increment("logins"); // incrementBy, multiply,
Countly.sharedInstance().userProfile().saveMax("score", 300); // saveMin, setOnce,
Countly.sharedInstance().userProfile().pushUnique("tags", "beta"); // push, pull
Countly.sharedInstance().userProfile().save();

// Identity
Countly.sharedInstance().deviceId().getID();  // getType()
Countly.sharedInstance().deviceId().setID("stableUserId");
Countly.sharedInstance().deviceId().enableTemporaryIdMode();

// Crashes
Countly.sharedInstance().crashes().recordHandledException(e, seg);
Countly.sharedInstance().crashes().addCrashBreadcrumb("opened checkout");
config.crashes.setCustomCrashSegmentation(globalSeg);

// Consent
Countly.sharedInstance().consent().giveConsent(new String[]{"sessions","events"});
```

## iOS / watchOS / tvOS / macOS (Swift/ObjC)

Start on the **main thread**, as early as possible in
`application:didFinishLaunching`.

```swift
let config = CountlyConfig()
config.appKey = "YOUR_APP_KEY"
config.host = "https://your.server.com"
config.features = [.crashReporting]
// config.requiresConsent = true
// config.manualSessionHandling = true
Countly.sharedInstance().start(with: config)

// Events
Countly.sharedInstance().recordEvent("Purchase", segmentation: seg, count: 1, sum: 9.99)
Countly.sharedInstance().startEvent("Checkout")
Countly.sharedInstance().endEvent("Checkout")

// Views
Countly.sharedInstance().views().startView("ProductDetail", segmentation: seg)
Countly.sharedInstance().views().stopView(withName: "ProductDetail")

// User profile (then save)
Countly.sharedInstance().userProfile().setProperty("name", value: "Jane")
Countly.sharedInstance().userProfile().setProperty("plan", value: "pro")
Countly.sharedInstance().userProfile().save()

// Identity
Countly.sharedInstance().setID("stableUserId")

// Crashes
Countly.sharedInstance().recordException(exception)
Countly.sharedInstance().recordError("name", stackTrace: Thread.callStackSymbols)
Countly.sharedInstance().recordCrashLog("breadcrumb")
```

Upload dSYMs for symbolication (build-phase script in docs).

## Flutter

```dart
CountlyConfig config = CountlyConfig(SERVER_URL, APP_KEY)
  ..enableCrashReporting();
await Countly.initWithConfig(config);

await Countly.instance.events.recordEvent("Purchase",
    segmentation: {"plan": "pro"}, count: 1, sum: 9.99);
await Countly.instance.views.startView("ProductDetail");
await Countly.instance.views.stopViewWithName("ProductDetail");
await Countly.instance.userProfile.setProperty("plan", "pro");
await Countly.instance.userProfile.save();
await Countly.instance.deviceId.setID("stableUserId");
await Countly.logException("handled issue", true, {"step": "payment"});
```

## React Native

```js
const config = new CountlyConfig(SERVER_URL, APP_KEY);
config.enableCrashReporting();
await Countly.initWithConfig(config);

Countly.events.recordEvent("Purchase", { plan: "pro" }, 1, 9.99);
Countly.events.startEvent("Checkout"); Countly.events.endEvent("Checkout");
// Views: startView / stopViewWithName on the views interface
Countly.userData.setProperty("plan", "pro");
Countly.userData.increment("logins");   // setOnce, incrementBy, multiply, saveMax,
                                        // saveMin, pushValue, pushUniqueValue, pullValue
Countly.deviceId.setID("stableUserId");
Countly.sessions.beginSession();        // only in manual session mode
```

## Cross-SDK behavior worth remembering

- **`setID` semantics**: current ID SDK-generated → server merge; current ID
  developer-supplied or temporary → identity switch **without** merge (ends
  session, drops timed events, resets consent).
- **Logout: do nothing.** Don't reset to a fresh anonymous ID — that mints a
  new user and forces another expensive merge at next login. Handle account
  changes at the next login instead: same user → no call; different user →
  `setID(newUserId)` (switches without merge, correctly keeping the two
  accounts separate). Normalize developer-supplied IDs (lowercase, trim)
  before every `setID`.
- **Event queue**: events batch and flush at 100 by default (feedback/push
  internal events flush immediately). For "event didn't show up" debugging,
  remember the queue.
- **User profile modifiers** accumulate client-side; they're flushed on
  `save()` and automatically before session/event requests (mobile, and Web
  25.4.4 and later). On Web before 25.4.4, `userData.save()` is mandatory.
- **SDK truncation defaults**: keys 128 chars, string values 256 chars, max
  100 segmentation entries per map, 100 breadcrumbs.
- Enable SDK debug logging during integration
  (`debug: true` on Web, `config.setLoggingEnabled(true)` Android,
  `config.enableDebug = true` iOS) and watch for `"result":"Success"`.
