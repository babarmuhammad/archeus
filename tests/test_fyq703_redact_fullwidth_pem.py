import json

import pytest

from archeus.core.redact import redact
from archeus.harnesses import base

FW = '－'
HEAD = FW * 5 + 'BEGIN PRIVATE KEY' + FW * 5
END = FW * 5 + 'END PRIVATE KEY' + FW * 5
BODY = ['QUJDREVGR0hJSktMTU5PUFFSU1RVVldYWVo=', 'MDEyMzQ1Njc4OWFiY2RlZmdoaWprbG1ub3A=']


def test_fullwidth_marked_key_in_one_string_is_masked():
    out = redact('\n'.join([HEAD, *BODY, END]))
    assert BODY[0] not in out and BODY[1] not in out


@pytest.mark.parametrize('channel', ['stderr', 'json'])
def test_fullwidth_marked_key_split_over_reads_keeps_body_out(tmp_path, channel):
    path = tmp_path / 'stream.jsonl'
    if channel == 'stderr':
        first = [HEAD]
        rest = [*BODY, END]
    else:
        first = [json.dumps({'type': 'a', 'text': HEAD})]
        rest = [json.dumps({'type': 'a', 'text': BODY[0]}),
                json.dumps({'type': 'a', 'text': BODY[1]}),
                json.dumps({'type': 'a', 'text': END})]
    path.write_text('\n'.join(first) + '\n', encoding='utf-8')
    events, offset = base.read_stream(str(path))
    with open(path, 'a', encoding='utf-8') as f:
        f.write('\n'.join(rest) + '\n')
    events2, _ = base.read_stream(str(path), offset)
    seen = ' '.join(str(e) for e in events2)
    assert BODY[0] not in seen and BODY[1] not in seen
    full, _ = base.read_stream(str(path))
    everything = ' '.join(str(e) for e in events + full)
    assert BODY[0] not in everything and BODY[1] not in everything


def test_fullwidth_marked_key_read_from_a_mid_stream_offset_keeps_body_out(tmp_path):
    path = tmp_path / 'stream.jsonl'
    head = HEAD + '\n'
    path.write_text(head + '\n'.join([*BODY, END]) + '\n', encoding='utf-8')
    events, _ = base.read_stream(str(path), len(head.encode('utf-8')))
    seen = ' '.join(str(e) for e in events)
    assert BODY[0] not in seen and BODY[1] not in seen
