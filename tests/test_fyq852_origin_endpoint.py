from archeus.api import origin


def test_approved_denies_a_local_endpoint_with_no_port():
    registry = origin.CorePathRegistry([8731])
    context = origin.ConnectionContext(object(), ('127.0.0.1',), ('127.0.0.1', 54321), 'g1')
    evidence = origin.OriginEvidence(origin=origin.OriginClass.USER,
                                     path=origin.PathClass.DIRECT_LOCAL,
                                     identity='process:4124:100.0', process_binding=object(),
                                     accept_generation='g1', reason='attested')
    assert registry.approved(context, evidence) is False
