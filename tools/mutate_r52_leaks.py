"""The R52 leak-fix mutation suite: remove each close added by the unclosed-handle
sweep part 2 and require the probes in tests/test_r52_leaks_2.py to fail.

    py tools/mutate_r52_leaks.py            every mutation
    py tools/mutate_r52_leaks.py L01 L05    only these

Same runner as tools/mutate_p11.py (see tools/mutate_r52.py for the shape).
It edits sources: run it with nothing else running against the tree.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mutate_p11  # noqa: E402  (its runner)

GW = 'claude_sessions/gateway.py'
PE = 'claude_sessions/plan_execute.py'
AUDIT = 'tools/audit_site.py'
DRIFT = 'tools/claude_tool_drift.py'
PROBES = 'tests/test_r52_leaks_2.py::'

MUTATIONS = [
    ('L01', 'a refused upstream call leaves its HTTPError response open', [(GW,
     r"""        except urllib.error.HTTPError as e:
            e.close()
            raise
""",
     r"""        except urllib.error.HTTPError as e:
            raise
""")],
     [PROBES + 'test_once_closes_the_upstream_error_response']),
    ('L02', 'a client gone during the stream headers leaves the upstream response open', [(GW,
     r"""        except BaseException:
            resp.close()
            raise
""",
     r"""        except BaseException:
            raise
""")],
     [PROBES + 'test_stream_closes_the_upstream_response_when_the_client_is_gone']),
    ('L03', 'the endpoint check leaves its 2xx response open', [(PE,
     r"""        with urllib.request.urlopen(base + '/v1/models', timeout=5):
            pass
""",
     r"""        urllib.request.urlopen(base + '/v1/models', timeout=5)
""")],
     [PROBES + 'test_endpoint_check_closes_the_response_when_the_port_answers']),
    ('L04', 'the endpoint check leaves the HTTPError body open', [(PE,
     r"""            e.fp.close()
""",
     r"""            pass
""")],
     [PROBES + 'test_endpoint_check_closes_the_response_on_an_http_status']),
    ('L05', 'the readiness probe leaves its response open', [(AUDIT,
     r"""            with urllib.request.urlopen(base + '/', timeout=1) as r:
                r.read(1)
""",
     r"""            urllib.request.urlopen(base + '/', timeout=1).read(1)
""")],
     [PROBES + 'test_serve_www_closes_the_probe_response_once_it_answers',
      PROBES + 'test_serve_www_closes_the_probe_response_when_its_read_fails']),
    ('L06', 'the dead socket is bound outside the try that closes it', [(DRIFT,
     r"""        dead = socket.socket()
        try:
            dead.bind(('127.0.0.1', 0))             # bound, never listening: refused
            port = dead.getsockname()[1]
""",
     r"""        dead = socket.socket()
        dead.bind(('127.0.0.1', 0))                 # bound, never listening: refused
        try:
            port = dead.getsockname()[1]
""")],
     [PROBES + 'test_tool_drift_closes_the_dead_socket_when_bind_fails']),
    ('L07', 'a failed pinger start or translator build leaves the upstream response open', [(GW,
     r"""        except BaseException:
            done.set()
            resp.close()
            raise
""",
     r"""        except BaseException:
            done.set()
            raise
""")],
     ['tests/test_r52_leaks_4.py::test_stream_closes_the_upstream_response_when_the_pinger_cannot_start',
      'tests/test_r52_leaks_4.py::test_stream_closes_the_upstream_response_when_the_translator_cannot_build']),
    ('L08', 'a client gone before the relay headers leaves the upstream connection open', [('claude_sessions/failover.py',
     r"""            self.end_headers()
            if conn.sock is not None:
                conn.sock.settimeout(_IDLE_TIMEOUT)     # long turns stay open; a dead stream does not
        except Exception:
            conn.close()
            raise
""",
     r"""            self.end_headers()
            if conn.sock is not None:
                conn.sock.settimeout(_IDLE_TIMEOUT)     # long turns stay open; a dead stream does not
        except Exception:
            raise
""")],
     ['tests/test_r52_leaks_5.py::test_relay_closes_the_upstream_when_the_client_is_gone_before_the_headers']),
]


if __name__ == '__main__':
    mutate_p11.MUTATIONS = MUTATIONS
    sys.exit(mutate_p11.run(sys.argv[1:]))
