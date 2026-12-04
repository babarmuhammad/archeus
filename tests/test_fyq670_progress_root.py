from claude_sessions import memory


class _ScanEndedMidCall:
    """Reports one lock root to len(), then none to iteration: another thread finished the scan."""

    def __len__(self):
        return 1

    def __iter__(self):
        return iter(())

    def __contains__(self, item):
        return False


def test_progress_without_a_path_is_silent_when_the_only_scan_ends_mid_call(monkeypatch):
    monkeypatch.setattr(memory, '_scan_lock_roots', _ScanEndedMidCall())
    memory._report_progress('memory 3/9')
