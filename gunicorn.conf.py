"""Run a lightweight scheduler in each gevent worker. SQLite elects one per pass."""


def post_worker_init(worker):
    import gevent
    from app import app, db
    import store

    def poll():
        while True:
            try:
                with app.app_context():
                    store.scheduled_matching(db())
            except Exception:
                # A failed transaction leaves the durable job due for retry.
                worker.log.exception("Matching pass failed")
            gevent.sleep(30)

    gevent.spawn(poll)
