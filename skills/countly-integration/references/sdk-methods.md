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
