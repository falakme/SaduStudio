# Automatic matching

The production image loads `gunicorn.conf.py` with gevent. Each worker checks
SQLite on startup and every 30 seconds. One worker takes the write lock and
runs the next due pass. The transaction commits assignments and the next
deadline together. A failed pass leaves the deadline due. After downtime a
worker processes all outstanding requests on startup. The interval is 55
minutes to leave time for polling and retries within the hour.

For local scheduler testing from the repository root use an isolated directory.

```sh
SADU_DATA_DIR="$(mktemp -d)" gunicorn --config gunicorn.conf.py --worker-class gevent --bind 127.0.0.1:3001 app:app
```

The Flask development server alone does not run scheduled jobs. Watch the
Gunicorn error log for failed passes. In SQLite, `SELECT due - unixepoch()
FROM matching_clock` reports seconds to the next pass. A sustained negative
value or no row after startup warrants investigation.

Submission, decline, availability updates and skill changes also run matching
in the triggering transaction. Matching processes open requests in creation
order, breaking ties by insertion order. Every eligible registered weaver with
enough hours gets an offer. An unanswered offer reserves hours for 24 hours.
An expired reservation yields for an hour before the same weaver can receive
that request again. A decline excludes that weaver for this design cycle.
Pausing releases open requests while preserving accepted work.

Acceptance rechecks the current offer token, eligibility, expiry and capacity
under the write lock. A unique partial index permits only one accepted or
complete offer per order. Acceptance releases competing reservations. Customers
receive status changes through Updates. Repeated checks with unchanged status
do not send additional notifications.

Operations can expand **Matching activity** on an order to see the latest
30 checks, including counts of new and outstanding offers. Order history
records acceptance and cancellation. No customer action is required to retry.
