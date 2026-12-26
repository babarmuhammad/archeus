"""The stream's first opening leaves no gap (p15 §13.3): what is committed while it opens is
handed on, and what was read before it opened is read again."""
import queue

from archeus.cli.tui import client as C
from archeus.cli.tui import sync as S
from v1.tui.test_client import _drain


def test_a_change_made_while_the_stream_opens_is_handed_on(core):
    c, made, q = C.Core(core.port, core.token), [], queue.Queue()
    opened = c.events

    def events(last_id=None):
        if not made:
            made.append(core.client().create_mission(title='t', objective='o'))
        return opened(last_id)
    c.events = events
    s = C.Stream(c, q)
    s.start()
    try:
        _drain(q, lambda got: any(k == 'frame' and f['event'] == 'mission.created'
                                  for k, f in got))
    finally:
        s.stop()


def _signals(core):
    q = queue.Queue()
    s = C.Stream(core, q)
    core.stream = s
    s.run()
    return [v for k, v in q.queue if k == 'signal']


class _Core:
    """Refuses the first opening, then opens; `asked` is the cursor of each."""
    asked = ()

    def rediscover(self):
        pass

    def get(self, path):
        return {}, 7

    def events(self, last_id=None):
        self.asked += (last_id,)
        if len(self.asked) == 1:
            raise OSError('no answer')
        yield {'event': C.OPENED}
        self.stream.stop()
        yield {'event': 'heartbeat'}


def test_reads_made_before_the_first_opening_are_read_again_even_after_a_failed_try():
    c = _Core()
    got = _signals(c)
    assert c.asked == ('7', '7')
    assert got == ['stream_lost', 'resync', 'stream_open']
    state = S.initial(0)
    for sig in ('resync', 'stream_open'):
        state = S.next_state(state, sig, 0)
    assert (state['conn'], state['gen']) == ('live', S.initial(0)['gen'] + 1)
