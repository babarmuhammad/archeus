"""`/mission` takes its @project reference wherever it stands in the text, and an ambiguous
project name is reported as ambiguous, not as missing (fyq1144, Qwen T-2569 F5 and F6)."""

import pytest

from archeus.core.application.conversation import post_message
from archeus.core.domain import entities
from v1.integration.test_intent import brain, make  # noqa: F401  (fixture)
from v1.integration.test_slash_create import _project


def test_a_project_reference_in_the_middle_of_the_text_names_the_project(make):
    r = make([brain()])
    r.run(_project, name='Alpha')
    r.say('/mission Add @Alpha login')
    (alpha,) = r.all(entities.Project)
    assert [(m.title, m.project_id) for m in r.all(entities.Mission)] == [('Add login', alpha.id)]


def test_two_project_references_are_refused_and_write_nothing(make):
    r = make([brain()])
    r.run(_project, name='Alpha')
    r.run(_project, name='Beta')
    with pytest.raises(ValueError, match='Nothing sent'):
        r.run(post_message, text='/mission Add @Alpha x @Beta')
    assert r.all(entities.Message) == [] and r.all(entities.Mission) == []


def test_an_ambiguous_project_name_is_reported_as_ambiguous(make):
    r = make([brain()])
    r.run(_project, name='web')
    r.run(_project, name='web')
    with pytest.raises(ValueError, match='More than one project'):
        r.run(post_message, text='/mission Add x @web')
    assert r.all(entities.Message) == [] and r.all(entities.Mission) == []


def test_an_ambiguous_project_name_is_chosen_by_its_id(make):
    r = make([brain()])
    r.run(_project, name='web')
    r.run(_project, name='web')
    first, second = r.all(entities.Project)
    r.say('/mission Add x @' + second.id)
    assert [m.project_id for m in r.all(entities.Mission)] == [second.id]


def test_an_at_word_that_names_no_project_stays_in_the_text(make):
    r = make([brain()])
    r.run(_project, name='Alpha')
    r.say('/mission Bump @types/node in @Alpha now')
    (alpha,) = r.all(entities.Project)
    assert [(m.title, m.project_id) for m in r.all(entities.Mission)] == [
        ('Bump @types/node in now', alpha.id)]


def test_a_trailing_at_name_that_names_no_project_is_refused(make):
    r = make([brain()])
    with pytest.raises(ValueError, match='No project named "Nope"'):
        r.run(post_message, text='/mission Add x @Nope')
    assert r.all(entities.Message) == [] and r.all(entities.Mission) == []
