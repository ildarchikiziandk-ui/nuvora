"""Approved warm design, shared by every account; no subscription required."""
from services.prefs import _p
CSS = ['packs/z_design/design.css']
JS = ['packs/z_design/design.js', 'packs/z_design/pro.js']
PREFS = [_p('show_events', 'appearance', 'Праздники и ивенты', 'Показывать сезонные события и украшения. По умолчанию выключено.', False),_p('glass_auto', 'appearance', 'Облегчать стекло на слабых устройствах', 'Учитывает экономию трафика и системное уменьшение прозрачности.', True)]
SLOTS = {'settings_bottom':'pro/glass.html'}

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from database import get_db
from deps import current_user, redirect
from services import prefs

router = APIRouter()

def intensity(user):
    value=prefs.raw(user).get('_glass_intensity')
    if type(value) is int and 0<=value<=100:return value
    return {'off':0,'soft':25,'medium':50,'full':80}.get(prefs.raw(user).get('glass_level','soft'),25)

def client_values(user):
    result=prefs.client_values(user)
    result.update(_account_id=user.id if user else None,_glass_intensity=intensity(user))
    return result

from markupsafe import Markup

def glass_vars(user):
    value=intensity(user)/100
    return Markup(f'--nv-glass:{value};--nv-rim:{.18+value*.65};--nv-blur:0px')

GLOBALS={'design_intensity':intensity,'design_glass_vars':glass_vars,'pref_client':client_values}

@router.post('/design/glass')
def save_glass(request:Request,intensity:int=Form(...),db=Depends(get_db)):
    user=current_user(request,db)
    if not user:return redirect('/login')
    if not 0<=intensity<=100:raise HTTPException(400,'Интенсивность: от 0 до 100')
    values=prefs.raw(user);values['_glass_intensity']=intensity
    values['glass_level']='off' if intensity==0 else 'soft' if intensity<40 else 'medium' if intensity<70 else 'full'
    prefs.replace(user,values);db.commit();return redirect('/settings?section=appearance')

# The existing accent/icon renderer uses the new mark, preserving chosen accent colours.
from pathlib import Path
from functools import lru_cache
from packs import appearance
@lru_cache(maxsize=1)
def brand_mark():
    return (Path(__file__).resolve().parents[2]/'static/brand/nuvora-mark.png').read_bytes()
appearance.mark_bytes=brand_mark
