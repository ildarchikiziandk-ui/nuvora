from urllib.parse import quote

from cryptography.fernet import InvalidToken
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy import or_, select
from starlette.datastructures import UploadFile

from database import get_db
from .content import text, visible, yes
from .files import convert, file_cipher, may_read
from .models import Checklist, Choice, Favorite, Member, PersonalItem, PhotoComment, PrivateFile
from .web import ROOT, audit, commit, entry_for, fail, member_for, page, redirect, validated_form

router = APIRouter()
RSVP = {"yes": "Я еду", "maybe": "Возможно поеду", "no": "Не участвую"}


@router.post(ROOT + "/choice/{entry_id}")
async def choose(request: Request, entry_id: int, db=Depends(get_db)):
    member = member_for(request, db)
    if isinstance(member, Response):
        return member
    form = await validated_form(request)
    row = entry_for(db, member, entry_id, lock=True)
    if row.kind not in {"excursions", "polls"} or row.status == "cancelled" or member.child:
        raise HTTPException(404)
    try:
        target = member
        if form.get("participant"):
            if row.kind != "excursions" or member.role not in {"admin", "organizer"}:
                raise HTTPException(404)
            target = db.get(Member, int(form["participant"]))
            if not target or target.blocked or target.removed or (row.family_id and target.family_id != row.family_id):
                raise ValueError("Участник не входит в эту поездку.")
        if row.kind == "polls":
            options = row.data["options"].splitlines()
            selected = form.getlist("value")
            if yes(row.data.get("closed")):
                raise ValueError("Голосование завершено.")
            if not selected or len(set(selected)) != len(selected) or any(val not in options for val in selected):
                raise ValueError("Выберите допустимые варианты.")
            if len(selected) > 1 and not yes(row.data.get("multiple")):
                raise ValueError("Разрешён только один вариант.")
            value = selected
        else:
            if row.day and not target.starts <= row.day <= target.ends:
                raise ValueError("Экскурсия проходит вне вашего периода участия.")
            value = form.get("value")
            if value not in RSVP:
                raise ValueError("Выберите статус участия.")
        choice = db.get(Choice, (entry_id, target.id)) or Choice(entry_id=entry_id, member_id=target.id)
        choice.value = value
        db.add(choice)
        if target.id != member.id:
            audit(db, member, "Обновлена запись участника на экскурсию", f"{entry_id}/{target.id}")
        commit(db)
    except (ValueError, KeyError) as exc:
        db.rollback()
        return fail(request, member, str(exc))
    return redirect(ROOT + f"/item/{row.id}")


def choice_details(db, member, row):
    all_choices = db.execute(select(Choice.value, Member.name, Member.child, Member.id).join(Member, Member.id == Choice.member_id).where(
        Choice.entry_id == row.id, Member.removed.is_(False), Member.blocked.is_(False),
    )).all()
    own = next((choice for choice, _, _, ident in all_choices if ident == member.id), None)
    if row.kind == "polls":
        options = row.data.get("options", "").splitlines()
        return {"mine": own or [], "options": options, "votes": {opt: sum(opt in choice for choice, *_ in all_choices) for opt in options},
                "voters": len(all_choices)}
    registered = [(name, child) for choice, name, child, _ in all_choices if choice == "yes"]
    adults = sum(not child for _, child in registered)
    unit = row.data.get("rubles_per_person")
    eligible = []
    if member.role in {"admin", "organizer"}:
        query = select(Member.id, Member.name, Member.child).where(Member.blocked.is_(False), Member.removed.is_(False))
        if row.day:
            query = query.where(Member.starts <= row.day, Member.ends >= row.day)
        if row.family_id:
            query = query.where(Member.family_id == row.family_id)
        eligible = db.execute(query.order_by(Member.name)).all()
    return {"mine": own, "rsvp": RSVP, "registered": registered, "adults": adults, "eligible": eligible,
            "children": len(registered) - adults, "estimate": len(registered) * int(unit) if unit else None}


def checklist_query(member):
    query = select(Checklist)
    return query.where(or_(Checklist.member_id == member.id, Checklist.family_id == member.family_id)
                       if member.family_id else Checklist.member_id == member.id)


@router.get(ROOT + "/checklists")
def checklists(request: Request, db=Depends(get_db)):
    member = member_for(request, db, "checklists")
    if isinstance(member, Response):
        return member
    rows = db.scalars(checklist_query(member).order_by(Checklist.family_id.asc().nulls_first(), Checklist.category, Checklist.id)).all()
    people = db.scalars(select(Member).where(Member.family_id == member.family_id, Member.removed.is_(False))).all() if member.family_id else []
    return page(request, "checklists", member, "checklists", rows=rows, people={p.id: p.name for p in people})


@router.post(ROOT + "/checklists")
async def checklist_save(request: Request, db=Depends(get_db)):
    member = member_for(request, db, "checklists")
    if isinstance(member, Response):
        return member
    form = await validated_form(request)
    try:
        ident = int(form.get("id") or 0)
        if ident:
            row = db.scalar(checklist_query(member).where(Checklist.id == ident))
            if not row:
                raise HTTPException(404)
            if form.get("remove"):
                if row.member_id != member.id:
                    raise HTTPException(404)
                db.delete(row)
            else:
                row.done = yes(form.get("done"))
        else:
            family_id = member.family_id if yes(form.get("family")) else None
            if family_id and member.child:
                raise HTTPException(404)
            responsible = None
            if family_id and form.get("responsible"):
                responsible = db.get(Member, int(form["responsible"]))
                if not responsible or responsible.removed or responsible.family_id != family_id:
                    raise ValueError("Выберите участника своей семьи.")
            db.add(Checklist(member_id=member.id, family_id=family_id, responsible_id=responsible.id if responsible else None,
                             title=text(form.get("title", ""), 200, True), category=text(form.get("category", ""), 50) or "Своё"))
        commit(db)
    except (ValueError, TypeError) as exc:
        db.rollback()
        return fail(request, member, str(exc))
    return redirect(ROOT + "/checklists")


@router.post(ROOT + "/personal/{kind}")
async def personal(request: Request, kind: str, db=Depends(get_db)):
    section = {"note": "profile", "shopping": "shopping", "alert": "announcements"}.get(kind)
    if not section:
        raise HTTPException(404)
    member = member_for(request, db, section)
    if isinstance(member, Response):
        return member
    form = await validated_form(request)
    try:
        ident = int(form.get("id") or 0)
        if ident:
            item = db.get(PersonalItem, ident)
            if not item or item.member_id != member.id or item.kind != kind:
                raise HTTPException(404)
            if form.get("remove"):
                db.delete(item)
            else:
                item.done = yes(form.get("done"))
        else:
            db.add(PersonalItem(member_id=member.id, kind=kind, title=text(form.get("title", ""), 180, True),
                                data={k: text(form.get(k, ""), 1000) for k in ("body", "quantity", "cost", "store", "recipient")}))
        commit(db)
    except (ValueError, TypeError) as exc:
        db.rollback()
        return fail(request, member, str(exc))
    return redirect(ROOT + "/" + section)


@router.post(ROOT + "/favorite/{kind}/{ident}")
async def favorite(request: Request, kind: str, ident: int, db=Depends(get_db)):
    member = member_for(request, db)
    if isinstance(member, Response):
        return member
    form = await validated_form(request)
    if kind == "photo":
        item = db.get(PrivateFile, ident)
        if not item or item.kind != "photo" or not may_read(member, item):
            raise HTTPException(404)
        destination = f"{ROOT}/photo/{ident}"
    elif kind == "restaurant":
        entry_for(db, member, ident, "restaurants")
        destination = f"{ROOT}/item/{ident}"
    else:
        raise HTTPException(404)
    row = db.get(Favorite, (member.id, kind, ident))
    if form.get("remove") and row:
        db.delete(row)
    else:
        if form.get("rating") not in {None, "", "1", "2", "3", "4", "5"}:
            return fail(request, member, "Укажите оценку от 1 до 5.")
        row = row or Favorite(member_id=member.id, kind=kind, object_id=ident)
        if form.get("rating"):
            row.rating = int(form["rating"])
        db.add(row)
    try:
        commit(db)
    except ValueError as exc:
        return fail(request, member, str(exc))
    return redirect(destination)


@router.get(ROOT + "/gallery")
@router.get(ROOT + "/documents")
def file_list(request: Request, album: str = "", favorite_only: bool = False, db=Depends(get_db)):
    section = request.url.path.rsplit("/", 1)[-1]
    member = member_for(request, db, section)
    if isinstance(member, Response):
        return member
    kind = "photo" if section == "gallery" else "document"
    photos = db.scalars(select(PrivateFile).where(PrivateFile.kind == kind).order_by(PrivateFile.id.desc())).all()
    visible = [photo for photo in photos if may_read(member, photo)]
    favorites = set(db.scalars(select(Favorite.object_id).where(Favorite.member_id == member.id, Favorite.kind == "photo")))
    albums = sorted({item.album for item in visible if item.album})
    rows = [item for item in visible if (not album or item.album == album) and (not favorite_only or item.id in favorites)]
    return page(request, "files", member, section, rows=rows, albums=albums, kind=kind)


@router.post(ROOT + "/files/upload/{kind}")
async def upload_file(request: Request, kind: str, db=Depends(get_db)):
    if kind not in {"document", "photo"}:
        raise HTTPException(404)
    section = "documents" if kind == "document" else "gallery"
    member = member_for(request, db, section)
    if isinstance(member, Response):
        return member
    form = await validated_form(request)
    try:
        upload = form.get("file")
        if not isinstance(upload, UploadFile):
            raise ValueError("Выберите файл.")
        encrypted, media_type = await convert(upload, kind)
        album = text(form.get("album", ""), 100) or ("Общий" if kind == "photo" else "")
        if kind == "photo" and yes(form.get("personal")):
            album = "Личный"
        row = PrivateFile(member_id=member.id, family_id=member.family_id if kind == "document" else None,
                          kind=kind, title=text(form.get("title", ""), 160, True), album=album,
                          caption=text(form.get("caption", ""), 1000), media_type=media_type, encrypted=encrypted,
                          downloadable=kind == "document" or yes(form.get("downloadable")))
        db.add(row)
        db.flush()
        audit(db, member, "Добавлен закрытый файл", row.id)
        commit(db)
    except (ValueError, TypeError) as exc:
        db.rollback()
        return fail(request, member, str(exc))
    return redirect(ROOT + "/" + section)


def get_file(db, member, ident):
    row = db.get(PrivateFile, ident)
    if not row or not may_read(member, row):
        raise HTTPException(404)
    return row


@router.get(ROOT + "/files/{ident}")
def download(request: Request, ident: int, save: bool = False, db=Depends(get_db)):
    member = member_for(request, db, api=True)
    row = get_file(db, member, ident)
    if row.kind == "photo" and (save and not row.downloadable and row.member_id != member.id and member.role != "admin"):
        raise HTTPException(404)
    attachment = save or row.kind != "photo"
    ext = "pdf" if row.media_type == "application/pdf" else "webp"
    disposition = f"{'attachment' if attachment else 'inline'}; filename*=UTF-8''{quote(row.title, safe='')}.{ext}"
    try:
        data = file_cipher().decrypt(row.encrypted)
    except InvalidToken:
        raise HTTPException(503) from None
    return Response(data, media_type=row.media_type, headers={"Content-Disposition": disposition})


@router.post(ROOT + "/files/{ident}/remove")
async def remove_file(request: Request, ident: int, db=Depends(get_db)):
    member = member_for(request, db)
    if isinstance(member, Response):
        return member
    await validated_form(request)
    row = get_file(db, member, ident)
    if row.member_id != member.id and member.role != "admin":
        raise HTTPException(404)
    section = {"photo": "gallery", "document": "documents", "receipt": "budget"}[row.kind]
    if row.kind == "photo":
        db.query(PhotoComment).filter(PhotoComment.file_id == row.id).delete(synchronize_session=False)
        db.query(Favorite).filter(Favorite.kind == "photo", Favorite.object_id == row.id).delete(synchronize_session=False)
    audit(db, member, "Удалён закрытый файл", row.id)
    db.delete(row)
    commit(db)
    return redirect(ROOT + "/" + section)


@router.get(ROOT + "/photo/{ident}")
def photo(request: Request, ident: int, db=Depends(get_db)):
    member = member_for(request, db, "gallery")
    if isinstance(member, Response):
        return member
    row = get_file(db, member, ident)
    if row.kind != "photo":
        raise HTTPException(404)
    comments = db.execute(select(PhotoComment.body, Member.name).join(Member, Member.id == PhotoComment.member_id).where(
        PhotoComment.file_id == ident,
    ).order_by(PhotoComment.id)).all()
    return page(request, "photo", member, "gallery", photo=row, comments=comments,
                favorite=db.get(Favorite, (member.id, "photo", ident)))


@router.post(ROOT + "/photo/{ident}")
async def comment(request: Request, ident: int, db=Depends(get_db)):
    member = member_for(request, db, "gallery")
    if isinstance(member, Response):
        return member
    form = await validated_form(request)
    row = get_file(db, member, ident)
    if row.kind != "photo":
        raise HTTPException(404)
    try:
        db.add(PhotoComment(file_id=ident, member_id=member.id, body=text(form.get("body", ""), 1000, True)))
        commit(db)
    except ValueError as exc:
        return fail(request, member, str(exc))
    return redirect(f"{ROOT}/photo/{ident}")


@router.post(ROOT + "/announcements/read")
async def read_announcements(request: Request, db=Depends(get_db)):
    member = member_for(request, db, "announcements")
    if isinstance(member, Response):
        return member
    await validated_form(request)
    rows = visible(db, member, "announcements")
    for row in rows:
        favorite = db.get(Favorite, (member.id, "announcement", row.id))
        if not favorite:
            db.add(Favorite(member_id=member.id, kind="announcement", object_id=row.id, rating=row.version))
        else:
            favorite.rating = row.version
    try:
        commit(db)
    except ValueError as exc:
        return fail(request, member, str(exc))
    return redirect(ROOT + "/announcements")
