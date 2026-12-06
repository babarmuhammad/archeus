"""OWNER pin (T-fyq861 triage): the noise filter in transcript._message drops a message whose only
text block starts with '<', so a real pasted snippet vanishes from the pager and the markdown
export. The fix (match the reminder tags exactly) changes what the filter keeps, which is a policy
call, so this states the expected behaviour as a strict xfail and leaves the code as it is.
Recommendation: match '<system-reminder' (and the other injected tags) by prefix, not any '<'."""

import pytest

from claude_sessions import transcript


@pytest.mark.xfail(strict=True, reason="OWNER: transcript._message drops any text block starting with '<', "
                   "so a message whose only text is an HTML/XML snippet is lost; decide the tag list")
def test_a_message_whose_only_text_is_an_xml_snippet_is_kept():
    obj = {'type': 'user', 'message': {'role': 'user', 'content': '<b>bold</b> is the snippet'}}
    assert transcript._message(obj) is not None
