from datetime import date, datetime, timedelta
from math import isfinite
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select

from .models import Entry, Family, Trip

ZONE = ZoneInfo("Asia/Colombo")
NAV = {
    "home": "Главная", "route": "Маршрут", "map": "Карта", "places": "Места", "profile": "Профиль",
    "hotels": "Отели", "flights": "Авиабилеты", "excursions": "Экскурсии", "restaurants": "Рестораны",
    "transport": "Транспорт", "shopping": "Покупки", "budget": "Бюджет", "documents": "Документы",
    "checklists": "Чек-листы", "families": "Семьи", "polls": "Голосования",
    "announcements": "Объявления", "gallery": "Фотографии", "guide": "Полезная информация",
    "help": "Экстренная помощь", "settings": "Настройки",
}
KINDS = {k: NAV[k] for k in (
    "route", "places", "hotels", "flights", "excursions", "restaurants", "transport", "shopping",
    "polls", "announcements", "guide", "help",
)}
STATUS = {
    "confirmed": "Подтверждено", "preliminary": "Предварительный вариант",
    "verify": "Требуется проверка", "booked": "Забронировано", "cancelled": "Отменено",
}
MAP_TYPES = {
    "hotels": "Отели", "restaurants": "Рестораны", "sights": "Достопримечательности",
    "shops": "Магазины", "pharmacy": "Аптеки", "hospital": "Больницы", "excursions": "Экскурсии",
    "exchange": "Обмен валюты", "beach": "Пляжи", "photo": "Места для фотографий", "transport": "Транспорт",
}
DIRECTION_STYLES = {
    "main": "Совместный маршрут", "private": "Индивидуальный маршрут", "excursion": "Экскурсия",
    "optional": "Необязательный маршрут", "airport": "Возвращение в аэропорт",
}
FIELDS = {
    "route": {"time": "Время", "area": "Район по плану", "options": "Дополнительные варианты", "rain": "На случай дождя",
              "rest": "Отдых в отеле", "food": "Питание", "duration": "Время в дороге", "bring": "Что взять",
              "cost": "Бюджет", "safety": "Советы по безопасности", "place_ids": "ID карточек мест через запятую",
              "exclude_families": "Исключить из личной программы (ID семей через запятую)"},
    "hotels": {"address": "Адрес", "dates": "Период", "nights": "Ночей", "guests": "Гости и номера",
               "distance": "До океана", "breakfast": "Завтрак", "ac": "Кондиционер", "wifi": "Wi-Fi",
               "pool": "Бассейн", "beach": "Пляж и вход в воду", "nearby": "Рестораны, магазины и аптеки",
               "checkin": "Заезд и выезд", "cancellation": "Отмена", "payment": "Оплата", "contacts": "Контакты",
               "trip_url": "Trip.com", "booking_url": "Booking.com", "pros": "Плюсы", "cons": "Минусы",
               "cost": "Стоимость и условия", "nightly": "Проверенная цена за ночь в ₽", "rating": "Проверенный рейтинг Booking.com",
               "candidate": "Кандидат (да/нет)"},
    "restaurants": {"category": "Категория", "area": "Район", "address": "Адрес", "cuisine": "Кухня",
                    "cost": "Цена", "menu_url": "Ссылка на меню", "order": "Что заказать", "mild": "Неострые блюда",
                    "children": "Для детей", "group": "Для компании", "booking": "Бронирование", "hours": "Часы работы",
                    "distance": "Дорога от отеля", "reviews_url": "Отзывы", "contacts": "Контакты"},
    "places": {"category": "Категория карты", "address": "Адрес", "hours": "Часы работы",
               "contacts": "Контакты", "distance": "Расстояние", "duration": "Примерное время дороги"},
    "transport": {"seats": "Мест", "passengers": "Пассажиры", "driver": "Водитель", "phone": "Телефон",
                  "whatsapp": "WhatsApp", "vehicle": "Транспорт", "luggage": "Багаж", "cost": "Стоимость и валюта",
                  "cancellation": "Отмена", "meeting": "Место встречи", "minutes": "Время маршрута в минутах",
                  "buffer": "Запас на дорогу в минутах", "flight_id": "ID подтверждённого рейса",
                  "waypoints": "Точки маршрута lat,lon через ;", "return": "Обратный маршрут (да/нет)",
                  "color": "Цвет маршрута", "profile": "Режим маршрута (car или foot)", "english": "Маршрут на английском для водителя"},
    "flights": {"number": "Номер рейса", "class": "Класс", "departure": "Вылет ISO 8601 с часовым поясом",
                "arrival": "Прилёт ISO 8601 с часовым поясом", "checkin_minutes": "Запас на регистрацию в минутах",
                "baggage": "Багаж и тариф", "seats": "Места"},
    "excursions": {"time": "Время выезда", "duration": "Продолжительность", "cost": "Стоимость", "operator": "Организатор",
                   "contacts": "Контакты", "included": "Включено", "extra": "Оплачивается отдельно", "bring": "Что взять",
                   "difficulty": "Сложность", "age": "Возрастные ограничения", "cancellation": "Отмена и перенос",
                   "weather": "Погодные ограничения", "transport_id": "ID трансфера", "rubles_per_person": "Цена на человека в ₽"},
    "polls": {"options": "Варианты ответа, по одному на строку", "multiple": "Несколько вариантов (да/нет)", "decision": "Принятое решение",
              "closed": "Завершено (да/нет)"},
    "announcements": {"for_children": "Показывать детям (да/нет)"},
    "shopping": {"address": "Адрес", "hours": "Часы работы", "cost": "Стоимость", "quality": "Как проверить качество",
                 "baggage": "Как перевозить"},
    "guide": {"phrase": "Фраза для копирования", "category": "Тема"},
    "help": {"phone": "Номер для звонка", "address": "Адрес"},
}
IMAGE = {"image": "HTTPS-адрес фото", "credit": "Автор, лицензия и изменения", "image_url": "Источник фото"}
COORDINATES = {"lat": "Широта", "lon": "Долгота", "map_order": "Номер на карте"}
for _kind in ("route", "places", "hotels", "restaurants", "shopping", "excursions", "guide", "help"):
    FIELDS[_kind].update(IMAGE)
for _kind in ("route", "places", "hotels", "restaurants", "shopping", "excursions", "help"):
    FIELDS[_kind].update(COORDINATES)


def text(value, maximum, required=False):
    if not isinstance(value, str):
        raise ValueError("Ожидался текст.")
    value = value.strip()
    if len(value) > maximum or (required and not value):
        raise ValueError(f"Допустимая длина поля — {'1' if required else '0'}–{maximum} символов.")
    return value


def link(value):
    value = text(value, 1000)
    if value:
        url = urlsplit(value)
        if url.scheme != "https" or not url.hostname or url.username or url.password or any(ch.isspace() for ch in value):
            raise ValueError("Укажите полный адрес HTTPS.")
    return value


def iso_date(value):
    result = date.fromisoformat(value)
    if not 2000 <= result.year <= 2100:
        raise ValueError("Год вне допустимого диапазона.")
    return result


def period(starts, ends):
    start, end = iso_date(starts), iso_date(ends)
    if not 0 <= (end - start).days <= 366:
        raise ValueError("Проверьте даты начала и окончания.")
    return start, end


def yes(value):
    return str(value).strip().lower() in {"1", "yes", "on", "true", "да"}


def coordinates(lat, lon):
    lat, lon = float(lat), float(lon)
    if not (isfinite(lat) and isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Проверьте координаты.")
    return lat, lon


def waypoints(value):
    if not value:
        return []
    parts = value.split(";")
    if not 2 <= len(parts) <= 12 or any(p.count(",") != 1 for p in parts):
        raise ValueError("Укажите от 2 до 12 точек: широта,долгота через точку с запятой.")
    return [coordinates(*part.split(",")) for part in parts]


def bounded_int(value, minimum, maximum):
    result = int(value)
    if not minimum <= result <= maximum:
        raise ValueError(f"Введите число от {minimum} до {maximum}.")
    return result


def snapshot(entry):
    return {key: getattr(entry, key) for key in ("title", "body", "family_id", "status", "source", "source_url", "note", "data", "published")} | {
        "day": entry.day.isoformat() if entry.day else "",
        "checked": entry.checked.isoformat() if entry.checked else "",
    }


def apply(entry, state):
    for key, value in state.items():
        setattr(entry, key, iso_date(value) if key in {"day", "checked"} and value else None if key in {"day", "checked"} else value)


def prepare(db, kind, values, fields):
    day = values.get("day") or ""
    checked = values.get("checked") or ""
    for value in (day, checked):
        if value:
            iso_date(value)
    data = {}
    for key in FIELDS[kind]:
        value = fields.get(key, "")
        if value:
            data[key] = link(value) if key.endswith("_url") or key == "image" else text(value, 3000)
    if data.get("image") and not (data.get("credit") and data.get("image_url")):
        raise ValueError("Для фотографии укажите автора, лицензию и ссылку на источник.")
    if "lat" in data or "lon" in data:
        if not (data.get("lat") and data.get("lon")):
            raise ValueError("Нужны широта и долгота.")
        coordinates(data["lat"], data["lon"])
    if "map_order" in data:
        bounded_int(data["map_order"], 1, 200)
    if "waypoints" in data:
        waypoints(data["waypoints"])
    for key, cap in {"nightly": 10_000_000, "rubles_per_person": 10_000_000, "seats": 2000,
                     "minutes": 1440, "buffer": 720, "checkin_minutes": 720}.items():
        if key in data and not (kind == "flights" and key == "seats"):
            bounded_int(data[key], 0, cap)
    if "rating" in data and not (0 <= float(data["rating"].replace(",", ".")) <= 10):
        raise ValueError("Рейтинг должен быть от 0 до 10.")
    for key in ("departure", "arrival"):
        if key in data:
            dt = datetime.fromisoformat(data[key])
            if dt.tzinfo is None or not 2000 <= dt.year <= 2100:
                raise ValueError("Время рейса должно включать часовой пояс.")
    if kind == "polls":
        options = [opt.strip() for opt in data.get("options", "").splitlines() if opt.strip()]
        if not 2 <= len(options) <= 12 or len(set(options)) != len(options) or any(len(opt) > 160 for opt in options):
            raise ValueError("Голосование должно содержать 2–12 разных вариантов до 160 символов.")
        data["options"] = "\n".join(options)
    family_id = int(values["family_id"]) if values.get("family_id") else None
    if family_id and not db.get(Family, family_id):
        raise ValueError("Семья не найдена.")
    status = values.get("status", "verify")
    if status not in STATUS:
        raise ValueError("Неизвестный статус.")
    return {
        "title": text(values.get("title", ""), 180, True), "body": text(values.get("body", ""), 20000),
        "family_id": family_id, "day": day, "status": status, "source": text(values.get("source", ""), 180),
        "source_url": link(values.get("source_url", "")), "checked": checked, "note": text(values.get("note", ""), 3000),
        "data": data, "published": yes(values.get("published", "1")),
    }


def visible(db, member, kind=None):
    query = select(Entry).where(Entry.published.is_(True))
    if kind:
        query = query.where(Entry.kind == kind)
    if member.role != "admin":
        family = or_(Entry.family_id.is_(None), Entry.family_id == member.family_id)
        query = query.where(or_(family, Entry.kind == "route"))
    rows = db.scalars(query.order_by(Entry.day.asc().nulls_last(), Entry.id)).all()
    return [row for row in rows if not (
        row.kind == "announcements" and member.child and not yes(row.data.get("for_children"))
    )]


def own_day(member, row):
    return bool(row.day and member.starts <= row.day <= member.ends and (
        row.family_id is None or row.family_id == member.family_id
    ) and str(member.family_id) not in [part.strip() for part in row.data.get("exclude_families", "").split(",")])


def trip_phase(db, member, now=None):
    today = (now or datetime.now(ZONE)).date()
    trip = db.get(Trip, 1)
    if not trip:
        return {"phase": "setup", "today": today}
    days = visible(db, member, "route")
    personal = [row for row in days if own_day(member, row)]
    return {
        "phase": "before" if today < member.starts else "after" if today > member.ends else "travel",
        "today": today, "trip": trip, "days_left": max(0, (member.starts - today).days),
        "day_index": (today - trip.starts).days + 1,
        "today_rows": [row for row in personal if row.day == today],
        "tomorrow_rows": [row for row in personal if row.day == today + timedelta(days=1)],
        "next_row": next((row for row in personal if row.day >= today), None),
    }
