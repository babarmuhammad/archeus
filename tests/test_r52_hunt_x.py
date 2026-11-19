"""R52 hunt X: the network and graph-page defects a second look found.

Three probes, each strict xfail until its fix lands:

* the gateway handler has no client socket timeout (failover's handler got one
  in b1a44bb3 for the same stall; the gateway was missed);
* gateway.target_error checks the host before IDNA maps the ideographic and
  fullwidth full stops to '.', so a spelled-out Anthropic host passes the
  refusal that exists for the plain one;
* connections.render_html fills its template with chained str.replace, so a
  project file whose name holds a placeholder token is rewritten inside the
  graph payload.
"""

import pytest

from claude_sessions import connections, gateway


@pytest.mark.xfail(strict=True, reason=(
    'gateway._Handler sets no client socket timeout, so a client that sends a '
    'partial request holds its handler thread forever (failover._Handler has '
    'timeout = 30 for the same stall)'))
def test_gateway_handler_has_a_client_socket_timeout():
    t = gateway._Handler.timeout
    assert isinstance(t, (int, float)) and not isinstance(t, bool) and 0 < t <= 120, (
        'gateway._Handler.timeout is %r' % (t,))


@pytest.mark.xfail(strict=True, reason=(
    'target_error compares the hostname before IDNA maps the ideographic and '
    'fullwidth full stops, so a spelled-out Anthropic host is accepted'))
def test_gateway_target_refuses_full_stop_variants_of_anthropic_hosts():
    for host in ('api。anthropic。com',
                 'api．anthropic．com',
                 'api｡anthropic。com',
                 'claude。ai'):
        url = 'https://%s/v1' % host
        assert 'refusing' in gateway.target_error(url), 'accepted: %r' % url


def _graph(label):
    root = {'id': 'root:', 'label': 'proj', 'parent': None, 'type': 'root',
            'own_files': 0, 'total_files': 1, 'repo': 'root', 'depth': 0, 'rank': 0}
    leaf = {'id': 'file:x', 'label': label, 'parent': 'root:', 'type': 'file',
            'own_files': 1, 'total_files': 0, 'repo': 'root', 'depth': 1, 'rank': 0}
    return {'nodes': [root, leaf], 'dep_edges': [],
            'meta': {'project_name': 'proj', 'counts': {}, 'languages': []}}


@pytest.mark.xfail(strict=True, reason=(
    'render_html substitutes its placeholders one after another, so the text '
    'of a graph node that names a placeholder is replaced inside the graph '
    'payload and the embedded JSON no longer matches the graph'))
def test_graph_page_keeps_a_node_named_like_a_placeholder():
    graph = _graph('__MEMORY_JSON__.py')
    html = connections.render_html(graph)
    assert connections._script_json(graph) + ',MEMDATA=' in html
