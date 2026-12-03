from datetime import datetime, timezone

from sqlalchemy import (
    Boolean, Column, Date, DateTime, ForeignKey, Integer, LargeBinary, String, Text, JSON,
)

from sqlalchemy.orm import deferred
from database import Base


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Trip(Base):
    __tablename__ = "lanka_trip"
    id = Column(Integer, primary_key=True)
    starts = Column(Date, nullable=False)
    ends = Column(Date, nullable=False)
    rates = Column(JSON, nullable=False, default=dict)
    rates_checked = Column(Date)


class Family(Base):
    __tablename__ = "lanka_family"
    id = Column(Integer, primary_key=True)
    name = Column(String(100), nullable=False, unique=True)
    starts = Column(Date, nullable=False)
    ends = Column(Date, nullable=False)
    nightly = Column(Integer, nullable=False)
    scenarios = Column(JSON, nullable=False, default=list)


class Member(Base):
    __tablename__ = "lanka_member"
    id = Column(Integer, primary_key=True)
    login = Column(String(40), nullable=False, unique=True)
    name = Column(String(100), nullable=False)
    password = Column(String(100), nullable=False)
    role = Column(String(16), nullable=False)
    child = Column(Boolean, nullable=False, default=False)
    family_id = Column(Integer, ForeignKey("lanka_family.id"), index=True)
    starts = Column(Date, nullable=False)
    ends = Column(Date, nullable=False)
    disabled = Column(JSON, nullable=False, default=list)
    blocked = Column(Boolean, nullable=False, default=False)
    removed = Column(Boolean, nullable=False, default=False)
    change_password = Column(Boolean, nullable=False, default=True)
    generation = Column(Integer, nullable=False, default=0)
    last_login = Column(DateTime)


class LoginSession(Base):
    __tablename__ = "lanka_session"
    digest = Column(String(64), primary_key=True)
    member_id = Column(Integer, ForeignKey("lanka_member.id"), nullable=False, index=True)
    generation = Column(Integer, nullable=False)
    expires = Column(DateTime, nullable=False, index=True)


class LoginLimit(Base):
    __tablename__ = "lanka_login_limit"
    key = Column(String(64), primary_key=True)
    count = Column(Integer, nullable=False)
    expires = Column(Integer, nullable=False, index=True)


class Entry(Base):
    __tablename__ = "lanka_entry"
    id = Column(Integer, primary_key=True)
    kind = Column(String(24), nullable=False, index=True)
    family_id = Column(Integer, ForeignKey("lanka_family.id"), index=True)
    day = Column(Date, index=True)
    title = Column(String(180), nullable=False)
    body = Column(Text, nullable=False)
    status = Column(String(24), nullable=False)
    source = Column(String(180), nullable=False)
    source_url = Column(String(1000), nullable=False)
    checked = Column(Date)
    note = Column(Text, nullable=False)
    data = Column(JSON, nullable=False)
    published = Column(Boolean, nullable=False, default=False)
    draft = Column(JSON)
    version = Column(Integer, nullable=False, default=1)
    updated = Column(DateTime, nullable=False, default=utcnow)


class Revision(Base):
    __tablename__ = "lanka_revision"
    id = Column(Integer, primary_key=True)
    entry_id = Column(Integer, ForeignKey("lanka_entry.id"), nullable=False, index=True)
    author_id = Column(Integer, ForeignKey("lanka_member.id"), nullable=False)
    snapshot = Column(JSON, nullable=False)
    created = Column(DateTime, nullable=False, default=utcnow)


class Choice(Base):
    __tablename__ = "lanka_choice"
    entry_id = Column(Integer, ForeignKey("lanka_entry.id"), primary_key=True)
    member_id = Column(Integer, ForeignKey("lanka_member.id"), primary_key=True)
    value = Column(JSON, nullable=False)


class Checklist(Base):
    __tablename__ = "lanka_checklist"
    id = Column(Integer, primary_key=True)
    member_id = Column(Integer, ForeignKey("lanka_member.id"), nullable=False, index=True)
    family_id = Column(Integer, ForeignKey("lanka_family.id"), index=True)
    responsible_id = Column(Integer, ForeignKey("lanka_member.id"))
    category = Column(String(50), nullable=False)
    title = Column(String(200), nullable=False)
    done = Column(Boolean, nullable=False, default=False)


class PersonalItem(Base):
    __tablename__ = "lanka_personal_item"
    id = Column(Integer, primary_key=True)
    member_id = Column(Integer, ForeignKey("lanka_member.id"), nullable=False, index=True)
    kind = Column(String(20), nullable=False)
    title = Column(String(180), nullable=False)
    data = Column(JSON, nullable=False)
    done = Column(Boolean, nullable=False, default=False)


class Expense(Base):
    __tablename__ = "lanka_expense"
    id = Column(Integer, primary_key=True)
    payer_id = Column(Integer, ForeignKey("lanka_member.id"), nullable=False, index=True)
    day = Column(Date, nullable=False)
    title = Column(String(160), nullable=False)
    category = Column(String(50), nullable=False)
    amount = Column(Integer, nullable=False)
    currency = Column(String(3), nullable=False)
    rubles = Column(Integer, nullable=False)
    rate = Column(String(30), nullable=False)
    rate_date = Column(Date)
    excursion_id = Column(Integer, ForeignKey("lanka_entry.id"))


class Share(Base):
    __tablename__ = "lanka_share"
    expense_id = Column(Integer, ForeignKey("lanka_expense.id"), primary_key=True)
    family_id = Column(Integer, ForeignKey("lanka_family.id"), primary_key=True)
    rubles = Column(Integer, nullable=False)


class PrivateFile(Base):
    __tablename__ = "lanka_file"
    id = Column(Integer, primary_key=True)
    member_id = Column(Integer, ForeignKey("lanka_member.id"), nullable=False, index=True)
    family_id = Column(Integer, ForeignKey("lanka_family.id"), index=True)
    expense_id = Column(Integer, ForeignKey("lanka_expense.id"))
    kind = Column(String(16), nullable=False)
    title = Column(String(160), nullable=False)
    album = Column(String(100), nullable=False)
    caption = Column(Text, nullable=False)
    media_type = Column(String(50), nullable=False)
    encrypted = deferred(Column(LargeBinary, nullable=False))
    downloadable = Column(Boolean, nullable=False, default=True)
    created = Column(DateTime, nullable=False, default=utcnow)


class PhotoComment(Base):
    __tablename__ = "lanka_photo_comment"
    id = Column(Integer, primary_key=True)
    file_id = Column(Integer, ForeignKey("lanka_file.id"), nullable=False, index=True)
    member_id = Column(Integer, ForeignKey("lanka_member.id"), nullable=False)
    body = Column(Text, nullable=False)


class Favorite(Base):
    __tablename__ = "lanka_favorite"
    member_id = Column(Integer, ForeignKey("lanka_member.id"), primary_key=True)
    kind = Column(String(16), primary_key=True)
    object_id = Column(Integer, primary_key=True)
    rating = Column(Integer)


class Audit(Base):
    __tablename__ = "lanka_audit"
    id = Column(Integer, primary_key=True)
    member_id = Column(Integer, ForeignKey("lanka_member.id"))
    action = Column(String(80), nullable=False)
    target = Column(String(100), nullable=False)
    created = Column(DateTime, nullable=False, default=utcnow)
