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
