"""Owner preview and an explicit launch checklist. No claim of automatic legal compliance."""
from fastapi import APIRouter,Depends,HTTPException,Request
from database import get_db
from deps import current_user,render
from services import legal,translation_provider,nuvora_search
from packs.v3 import site
router=APIRouter()
MENU=[]  # Owner-only entry is linked from the admin panel.

def checks():
    op=legal.operator()
    try:search=bool(nuvora_search.endpoint())
    except ValueError:search=False
    try:
        from services import jurisdictions
        countries=sorted(jurisdictions.COUNTRIES)
    except ImportError:countries=[]
    return [
      ('operator',bool(op.get('name') and op.get('email')),'Данные и контакт оператора настроены'),
      ('translation',translation_provider.is_local() and translation_provider.configured(),'Локальный переводчик настроен; качество проверяется отдельно'),
      ('search',search,'Подключён внешний поисковый источник'),
      ('regions','US' in countries and all(c in countries for c in ('DE','FR','IE')),'Регистрация и согласия для ЕС/США проверены на сервере'),
      ('legal',site.get('global_legal_reviewed') is True,'Юридические документы, основания обработки и международная передача проверены'),
      ('languages',site.get('global_languages_reviewed') is True,'Языковые версии интерфейса и документов проверены человеком'),
      ('safety',site.get('global_safety_reviewed') is True,'Возрастные меры, жалобы, блокировки и процедуры реагирования проверены'),
      ('billing',site.get('global_billing_reviewed') is True,'Оплата, цены и возвраты для иностранных пользователей проверены'),
    ]

@router.get('/admin/global-readiness')
def readiness(request:Request,db=Depends(get_db)):
    user=current_user(request,db)
    if not user or not user.is_owner:raise HTTPException(404)
    return render(request,db,'global_launch/readiness.html',checks=checks())

@router.get('/global')
def announcement(request:Request,db=Depends(get_db)):
    user=current_user(request,db)
    if not site.get('global_announcement_public') and not (user and user.is_owner):raise HTTPException(404)
    return render(request,db,'global_launch/announcement.html',preview=not site.get('global_announcement_public'))
