from types import SimpleNamespace

import pytest

from packs.v3.calls import card_data
from services import i18n


@pytest.mark.parametrize('out', [False, True])
@pytest.mark.parametrize('video', [False, True])
@pytest.mark.parametrize('status', ['ended', 'missed', 'declined', 'busy', 'ringing'])
def test_call_card_localizes_system_text(out, video, status):
    call = SimpleNamespace(caller_id=1, answered_at=None, ended_at=None, video=video, status=status)
    user = SimpleNamespace(id=1 if out else 2)
    token = i18n.LANG.set('en')
    try:
        data = card_data(None, call, user)
        assert data['title'] == ('Outgoing' if out else 'Incoming') + (' video call' if video else ' call')
        assert not i18n.CYR.search(data['label'])
    finally:
        i18n.LANG.reset(token)
    token = i18n.LANG.set('ru')
    try:
        assert card_data(None, call, user)['title'] == ('Исходящий' if out else 'Входящий') + (' видеозвонок' if video else ' звонок')
    finally:
        i18n.LANG.reset(token)
