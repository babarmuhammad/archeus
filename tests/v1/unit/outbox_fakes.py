"""One fake for both outbox readers: `page_after` answered from a test's `events_after`."""


def page_of(events_after):
    def page_after(conn, cursor, *, limit):
        page = events_after(conn, cursor, limit=limit)
        return page, page[-1].seq if page else cursor, len(page) == limit
    return page_after
