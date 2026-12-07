import json
import re
from datetime import datetime,timedelta

import models
from database import SessionLocal
from packs.v3 import games
from packs.v3.common import today
from packs.zz_chat import EnglishWordGame
from services import gamification,prefs
from tests.test_translation import J


def test_english_wordle_has_english_letters_and_rejects_unknown_words(alice):
    alice.get('/lang/en?next=/games/word',follow_redirects=False)
    page=alice.get('/games/word').text
    assert 'data-language="en"' in page and 'data-k="q"' in page
    keys=re.findall(r'data-k="([^"]+)"',page)
    assert all(not re.search('[А-Яа-яЁё]',key) for key in keys)
    for value in ('zzzzz','слово','four','12345'):
        response=alice.post('/games/word/guess',json={'word':value},headers=J)
        assert response.status_code==400
        assert not re.search('[А-Яа-яЁё]',response.json()['error'])
    with SessionLocal() as db:
        assert db.query(EnglishWordGame).count()==0
    response=alice.post('/games/word/guess',json={'word':'APPLE'},headers=J)
    assert response.json()['ok'] and response.json()['rows'][0]['word']=='apple'


def test_daily_language_progress_is_separate_and_reward_is_not_duplicated(alice,monkeypatch):
    rewards=[]
    monkeypatch.setattr(gamification,'add_points',lambda *args,**kw:rewards.append(args[2]))
    with SessionLocal() as db:
        user=db.query(models.User).filter_by(username='alice').one();day=today(user)
    for language in ('en','ru'):
        alice.get(f'/lang/{language}?next=/games/word',follow_redirects=False)
        answer=games.word_of(day,language)
        result=alice.post('/games/word/guess',json={'word':answer,'language':language},headers=J).json()
        assert result['solved'] and result['answer']==answer
    assert len(rewards)==1
    with SessionLocal() as db:
        assert db.query(EnglishWordGame).filter_by(solved=True).count()==1
        assert db.query(games.m.WordGame).filter_by(solved=True).count()==1


def test_english_offline_wordle_data_is_localized_and_includes_license(alice):
    alice.get('/lang/en?next=/games/offline',follow_redirects=False)
    html=alice.get('/games/offline').text
    data=json.loads(re.search(r'<script type="application/json" id="og-data">(.*?)</script>',html,re.S).group(1))
    assert data['language']=='en'
    assert len(data['words5'])>100 and len(data['validWords5'])>10000
    assert all(re.fullmatch('[a-z]{5}',word) for word in data['words5'])
    assert ''.join(data['kb'])=='qwertyuiopasdfghjklzxcvbnm'
    assert 'Permission is hereby granted' in data['dictionary_license']


def test_chat_presence_recovers_offline_and_respects_privacy(alice,bob,monkeypatch):
    alice.get('/lang/en?next=/messages/bob',follow_redirects=False)
    with SessionLocal() as db:
        user=db.query(models.User).filter_by(username='bob').one()
        user.last_seen=datetime.utcnow()-timedelta(days=2);db.commit()
    result=alice.get('/messages/poll/bob?after=0').json()
    assert not result['online'] and result['status'].startswith('Last seen ')
    bob.post('/messages/typing/alice',headers=J)
    with SessionLocal() as db:
        db.query(models.User).filter_by(username='bob').one().last_seen=datetime.utcnow();db.commit()
    result=alice.get('/messages/poll/bob?after=0').json()
    assert result['typing'] and result['online']
    original=prefs.get
    monkeypatch.setattr(prefs,'get',lambda user,key:False if user.username=='bob' and key=='typing_status' else original(user,key))
    assert not alice.get('/messages/poll/bob?after=0').json()['typing']
    with SessionLocal() as db:
        db.query(models.User).filter_by(username='bob').one().show_online=False;db.commit()
    result=alice.get('/messages/poll/bob?after=0').json()
    assert result['status']=='@bob' and not result['online']


def test_english_progress_is_removed_with_account(alice):
    with SessionLocal() as db:
        user=db.query(models.User).filter_by(username='alice').one()
        db.add(EnglishWordGame(user_id=user.id,day=today(user),guesses='["apple"]'))
        db.commit()
        db.delete(user);db.commit()
        assert db.query(EnglishWordGame).count()==0
