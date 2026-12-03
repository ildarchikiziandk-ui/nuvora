from collections import defaultdict
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy import select
from starlette.datastructures import UploadFile

from database import get_db
from .content import iso_date, text, visible
from .files import convert
from .models import Choice, Expense, Family, Member, PrivateFile, Share, Trip
from .web import ROOT, audit, commit, entry_for, fail, member_for, page, redirect, validated_form

router = APIRouter()
CURRENCIES = ("RUB", "USD", "LKR")
CATEGORIES = ("Проживание", "Транспорт", "Питание", "Экскурсии", "СПА", "Связь",
              "Покупки", "Сувениры", "Страховка", "Дополнительные расходы", "Резерв")


def amount(value, scale=Decimal("100")):
    try:
        result = Decimal(str(value).replace(",", "."))
        if not result.is_finite() or not 0 < result <= Decimal("100000000"):
            raise ValueError
        return int((result * scale).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    except (InvalidOperation, ValueError):
        raise ValueError("Введите положительную сумму или курс.") from None


def allocate(total, weights):
    weight = sum(weights.values())
    if not weight:
        raise ValueError("Выберите семьи или участников для распределения.")
    shares = {key: total * value // weight for key, value in weights.items()}
    ranked = sorted(weights, key=lambda key: (-(total * weights[key] % weight), key))
    for key in ranked[:total - sum(shares.values())]:
        shares[key] += 1
    return shares


def budget_context(db, member):
    query = select(Expense, Share, Member.name, Member.family_id).join(Share, Expense.id == Share.expense_id).join(Member, Member.id == Expense.payer_id)
    if member.role != "admin":
        query = query.where(Share.family_id == member.family_id)
    rows = db.execute(query.order_by(Expense.day.desc(), Expense.id.desc(), Share.family_id)).all()
    grouped, daily, balances = defaultdict(int), defaultdict(int), defaultdict(int)
    expenses = {}
    for expense, share, payer, payer_family in rows:
        grouped[expense.category] += share.rubles
        daily[expense.day] += share.rubles
        if payer_family != share.family_id:
            balances[(share.family_id, payer_family)] += share.rubles
        if expense.id not in expenses:
            expenses[expense.id] = {"row": expense, "payer": payer, "amount": 0,
                                    "removable": member.role == "admin" or (
                                        expense.payer_id == member.id and share.rubles == expense.rubles
                                    )}
        expenses[expense.id]["amount"] += share.rubles
    family_query = select(Family)
    if member.role != "admin":
        family_query = family_query.where(Family.id == member.family_id)
    families = db.scalars(family_query.order_by(Family.id)).all()
    family_names = {family.id: family.name for family in db.scalars(select(Family)).all()}
    total = sum(grouped.values())
    planned = sum((f.scenarios[1] if f.scenarios else f.nightly * (f.ends - f.starts).days) * 100 for f in families)
    reservations = [({key: family_names.get(key, "Участник без семьи") for key in pair}, pair, value)
                    for pair, value in balances.items()]
    receipts = db.scalars(select(PrivateFile).where(
        PrivateFile.kind == "receipt", PrivateFile.expense_id.in_(expenses.keys()),
    )).all() if expenses else []
    return {"expenses": expenses.values(), "total": total, "grouped": grouped, "daily": daily,
            "balances": reservations, "planned": planned, "families": families, "categories": CATEGORIES,
            "excursions": visible(db, member, "excursions") if member.role == "admin" else [],
            "payers": db.scalars(select(Member).where(Member.child.is_(False), Member.removed.is_(False),
                                                       Member.family_id.is_not(None)).order_by(Member.name)).all() if member.role == "admin" else [],
            "currencies": CURRENCIES, "trip": db.get(Trip, 1),
            "receipts": {receipt.expense_id: receipt for receipt in receipts
                         if member.role == "admin" or receipt.family_id == member.family_id}}


@router.get(ROOT + "/budget")
def budget(request: Request, db=Depends(get_db)):
    member = member_for(request, db, "budget")
    if isinstance(member, Response):
        return member
    return page(request, "budget", member, "budget", **budget_context(db, member))


@router.post(ROOT + "/budget/rates")
async def rates(request: Request, db=Depends(get_db)):
    member = member_for(request, db, "budget")
    if isinstance(member, Response):
        return member
    if member.role != "admin":
        raise HTTPException(404)
    form = await validated_form(request)
    trip = db.get(Trip, 1)
    if not trip:
        raise HTTPException(409)
    try:
        trip.rates = {currency: str(Decimal(amount(form.get(currency, ""), Decimal("1000000"))) / 1_000_000)
                      for currency in ("USD", "LKR")}
        if any(Decimal(rate) <= 0 for rate in trip.rates.values()):
            raise ValueError("Курс слишком мал.")
        trip.rates_checked = iso_date(form.get("checked", ""))
        audit(db, member, "Обновлены курсы валют", 1)
        commit(db)
    except (ValueError, TypeError) as exc:
        db.rollback()
        return fail(request, member, str(exc))
    return redirect(ROOT + "/budget")


@router.post(ROOT + "/budget")
async def add_expense(request: Request, db=Depends(get_db)):
    member = member_for(request, db, "budget")
    if isinstance(member, Response):
        return member
    form = await validated_form(request)
    try:
        category = form.get("category")
        currency = form.get("currency")
        if category not in CATEGORIES or currency not in CURRENCIES:
            raise ValueError("Укажите категорию и валюту.")
        title = text(form.get("title", ""), 160, True)
        day = iso_date(form.get("day", ""))
        cents = amount(form.get("amount", ""))
        trip = db.get(Trip, 1)
        rate = "1" if currency == "RUB" else (trip.rates.get(currency) if trip else None)
        if not rate:
            raise ValueError("Администратор ещё не внёс курс этой валюты.")
        rubles = int((Decimal(cents) * Decimal(rate)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        if not 0 < rubles <= 2_000_000_000 or cents > 2_000_000_000:
            raise ValueError("Сумма вне диапазона.")
        upload = form.get("receipt")
        receipt = await convert(upload, "receipt") if isinstance(upload, UploadFile) and upload.filename else None
        mode = form.get("mode", "private")
        excursion = None
        payer = member
        if member.role == "admin" and form.get("payer_id"):
            payer = db.get(Member, int(form["payer_id"]))
            if not payer or payer.removed or payer.child:
                raise ValueError("Укажите действующего взрослого плательщика.")
        if mode == "private":
            if not payer.family_id:
                raise ValueError("Для личного расхода назначьте плательщика из семьи.")
            shares = {payer.family_id: rubles}
        else:
            if member.role != "admin":
                raise HTTPException(404)
            if mode in {"people", "families"}:
                excursion = entry_for(db, member, int(form.get("excursion_id") or 0), "excursions", lock=True)
                registered = db.execute(select(Member.family_id, Choice.value).join(Choice, Choice.member_id == Member.id).where(
                    Choice.entry_id == excursion.id, Member.removed.is_(False), Member.blocked.is_(False),
                    Member.family_id.is_not(None),
                )).all()
                weights = defaultdict(int)
                for family_id, choice in registered:
                    if choice == "yes" and str(family_id) not in form.getlist("exclude"):
                        weights[family_id] = 1 if mode == "families" else weights[family_id] + 1
                shares = allocate(rubles, weights)
            elif mode == "manual":
                shares = {family.id: amount(form[f"share_{family.id}"]) for family in db.scalars(select(Family))
                          if form.get(f"share_{family.id}")}
                if sum(shares.values()) != rubles:
                    raise ValueError("Ручные доли в рублях должны совпадать с общей суммой в рублях.")
            else:
                raise ValueError("Выберите способ распределения.")
        expense = Expense(payer_id=payer.id, title=title, day=day, category=category, currency=currency,
                          amount=cents, rubles=rubles, rate=rate, rate_date=trip.rates_checked if trip and currency != "RUB" else None,
                          excursion_id=excursion.id if excursion else None)
        db.add(expense)
        db.flush()
        db.add_all(Share(expense_id=expense.id, family_id=fid, rubles=cents) for fid, cents in shares.items())
        if receipt:
            encrypted, media_type = receipt
            db.add(PrivateFile(member_id=member.id, family_id=payer.family_id, kind="receipt", title=title,
                               album="", caption="", expense_id=expense.id, encrypted=encrypted, media_type=media_type))
        audit(db, member, "Добавлен расход", expense.id)
        commit(db)
    except (ValueError, TypeError) as exc:
        db.rollback()
        return fail(request, member, str(exc))
    return redirect(ROOT + "/budget")


@router.post(ROOT + "/budget/{expense_id}/remove")
async def remove_expense(request: Request, expense_id: int, db=Depends(get_db)):
    member = member_for(request, db, "budget")
    if isinstance(member, Response):
        return member
    await validated_form(request)
    if db.bind.dialect.name == "sqlite":
        db.connection().exec_driver_sql("UPDATE lanka_expense SET id = id WHERE id = ?", (expense_id,))
    expense = db.scalar(select(Expense).where(Expense.id == expense_id).with_for_update())
    if not expense:
        raise HTTPException(404)
    shares = db.scalars(select(Share).where(Share.expense_id == expense_id)).all()
    if member.role != "admin" and (
        expense.payer_id != member.id or len(shares) != 1 or shares[0].family_id != member.family_id
    ):
        raise HTTPException(404)
    db.query(PrivateFile).filter(PrivateFile.expense_id == expense_id).delete(synchronize_session=False)
    for share in shares:
        db.delete(share)
    db.flush()
    db.delete(expense)
    audit(db, member, "Удалён расход", expense_id)
    commit(db)
    return redirect(ROOT + "/budget")
