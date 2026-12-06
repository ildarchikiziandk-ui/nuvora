import json
import pytest
from packs.online import engine,Room
from database import SessionLocal


def test_gomoku_win_and_input_immutability():
    s=engine.initial('gomoku')
    for i in (0,15,1,16,2,17,3,18):s=engine.move(s,i)
    old=json.dumps(s);done=engine.move(s,4)
    assert done['winner']==1 and json.dumps(s)==old
    with pytest.raises(ValueError):engine.move(done,5)
    with pytest.raises(ValueError):engine.move(s,True)


def test_reversi_flips_and_rejects_nonflipping_move():
    s=engine.initial('reversi');n=engine.move(s,19)
    assert n['board'][27]==1 and n['board'].count(1)==4
    with pytest.raises(ValueError):engine.move(s,0)


def test_nim_last_move_wins():
    s=engine.initial('nim')
    for i,n in ((0,3),(1,5),(2,7)):s=engine.move(s,i,n)
    assert s['winner']==1


def test_dots_closure_keeps_turn_and_scores_once():
    s=engine.initial('dots')
    for i in (0,3,12):s=engine.move(s,i)
    n=engine.move(s,13)
    assert n['scores']==[0,1] and n['turn']==2 and n['cells'][0]==2
    with pytest.raises(ValueError):engine.move(n,13)


def test_room_authorization_and_stale_move(alice,bob,anon):
    result=alice.post('/play/create',data={'kind':'nim'},follow_redirects=False)
    assert result.status_code==303
    room=result.headers['location'];assert room.startswith('/play/')
    assert anon.get(room+'/state').status_code==401
    assert bob.get(room+'/state').status_code==403
    assert bob.post(room+'/join',follow_redirects=False).status_code==303
    state=alice.get(room+'/state').json()
    assert state['ready'] and state['role']==1
    assert bob.post(room+'/move',json={'version':state['version'],'index':0}).status_code==403
    assert alice.post(room+'/move',json={'version':state['version'],'index':0}).status_code==200
    assert alice.post(room+'/move',json={'version':state['version'],'index':0}).status_code in (403,409)
    state=bob.get(room+'/state').json()
    assert bob.post(room+'/move',json={'version':state['version']-1,'index':1}).status_code==409
    assert bob.post(room+'/move',json={'version':state['version'],'index':1,'amount':99}).status_code==400


def test_full_room_cannot_be_taken(alice,bob,owner):
    room=alice.post('/play/create',data={'kind':'dots'},follow_redirects=False).headers['location']
    bob.post(room+'/join')
    assert owner.post(room+'/join',follow_redirects=False).status_code==409
    assert owner.get(room+'/state').status_code==403


def test_deleted_player_rooms_do_not_survive_identity_reuse(alice,bob):
    room=alice.post('/play/create',data={'kind':'nim'},follow_redirects=False).headers['location']
    bob.post(room+'/join')
    with SessionLocal() as db:
        import models
        user=db.query(models.User).filter_by(username='bob').one();db.delete(user);db.commit()
        assert db.get(Room,room.rsplit('/',1)[1]) is None
