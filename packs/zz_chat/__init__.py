"""Chat viewport corrections and separate English daily Wordle progress."""
from sqlalchemy import Boolean, Column, ForeignKey, Integer, String, Text, UniqueConstraint, event, delete
from sqlalchemy.orm import Session
import models
from database import Base

CSS = ['packs/zz_chat/chat.css']
JS = ['packs/zz_chat/chat.js']


class EnglishWordGame(Base):
    __tablename__ = 'word_games_en'
    __table_args__ = (UniqueConstraint('user_id', 'day'),)
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete='CASCADE'), index=True)
    day = Column(String(10))
    guesses = Column(Text, default='[]')
    solved = Column(Boolean, default=False)


@event.listens_for(Session, 'before_flush')
def _remove_deleted_user_progress(db, context, instances):
    ids = [user.id for user in db.deleted if isinstance(user, models.User)]
    if ids:
        db.execute(delete(EnglishWordGame).where(EnglishWordGame.user_id.in_(ids)))
