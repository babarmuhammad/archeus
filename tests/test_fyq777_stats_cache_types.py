from claude_sessions import sessions


def _stats(**over):
    st = dict(sessions._EMPTY_STATS, count=2, title='t')
    st.update(over)
    return st


def test_a_cached_entry_with_a_string_timestamp_is_not_a_hit():
    assert sessions._cached_types_ok(_stats(first_ts=1.0, last_ts=2.0))
    assert not sessions._cached_types_ok(_stats(first_ts='2026-12-06T10:00:00Z', last_ts=2.0))


def test_a_cached_entry_with_a_string_model_list_or_error_count_is_not_a_hit():
    assert not sessions._cached_types_ok(_stats(models='opus'))
    assert not sessions._cached_types_ok(_stats(api_errors='3'))
    assert not sessions._cached_types_ok(_stats(preview=None))
