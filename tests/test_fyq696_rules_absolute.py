from archeus.core.policy import rules as R


def test_absolute_root_pattern_does_not_contain_a_relative_path():
    assert R.inside('any/relative', '/**') is False
    assert R.inside('any/relative', '\**') is False
