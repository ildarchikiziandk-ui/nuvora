from fastapi import APIRouter,Depends,Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from database import get_db
from deps import render
from services import nuvora_search,ratelimit

router=APIRouter()

@router.get('/find')
async def find(request:Request,db:Session=Depends(get_db)):
    q=nuvora_search.clean_query(request.query_params.get('q',''))
    return render(request,db,'discover/search.html',sidebar=False,query=q,search_about=False,browser_home=False)

@router.get('/browser')
def browser(request:Request,db:Session=Depends(get_db)):
    return render(request,db,'discover/search.html',sidebar=False,query='',search_about=False,browser_home=True)

@router.get('/find/about')
def about(request:Request,db:Session=Depends(get_db)):
    return render(request,db,'discover/about.html',sidebar=False)

@router.get('/opensearch.xml')
def opensearch(request:Request):
    from fastapi.responses import Response
    from html import escape
    import config
    origin=config.SITE_URL.rstrip('/')
    return Response('<?xml version="1.0" encoding="UTF-8"?><OpenSearchDescription xmlns="http://a9.com/-/spec/opensearch/1.1/"><ShortName>Nuvora Search</ShortName><Description>Поиск Nuvora</Description><InputEncoding>UTF-8</InputEncoding><Url type="text/html" template="'+escape(origin,quote=True)+'/find?q={searchTerms}"/></OpenSearchDescription>',media_type='application/opensearchdescription+xml')

@router.get('/api/nuvora-search')
async def query(request:Request):
    q=nuvora_search.clean_query(request.query_params.get('q',''))
    try:page=max(1,min(20,int(request.query_params.get('page','1'))))
    except ValueError:return JSONResponse({'error':'Некорректная страница'},status_code=400)
    if q and not ratelimit.hit('nuvora-search:'+(request.client.host if request.client else 'unknown'),25,60):
        return JSONResponse({'error':'Слишком много запросов. Попробуй через минуту.'},status_code=429,headers={'Retry-After':'60','Cache-Control':'no-store'})
    from services import i18n
    data=await nuvora_search.search(q,page,request.query_params.get('mode','all'),request.query_params.get('lang') or i18n.current())
    return JSONResponse(data,headers={'Cache-Control':'no-store','Referrer-Policy':'no-referrer'})
