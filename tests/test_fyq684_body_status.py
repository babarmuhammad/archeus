"""fyq684: a 2xx answer whose body cannot be read still tells the caller Core answered."""
import io

from archeus.cli.tui import client as C


class _Unreadable(io.BytesIO):
    def read(self, *_a):
        raise ValueError('torn body')


class _Answer(_Unreadable):
    status = 200


def test_a_mutating_answer_with_an_unreadable_body_keeps_the_status_core_sent():
    try:
        C._body(_Answer(b''), mutating=True)
    except C.CoreError as e:
        assert e.status == 200 and e.code == 'network' and e.detail['answered'] is True
    else:
        raise AssertionError('no CoreError')
