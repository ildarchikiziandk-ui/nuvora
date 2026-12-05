from datetime import datetime
from sqlalchemy import Column,String,Integer,DateTime,ForeignKey
from database import Base

class Artifact(Base):
    __tablename__='nuva_artifacts'
    id=Column(String(32),primary_key=True)
    user_id=Column(Integer,ForeignKey('users.id'),index=True,nullable=False)
    kind=Column(String(8),nullable=False)
    title=Column(String(120),nullable=False)
    created_at=Column(DateTime,default=datetime.utcnow,nullable=False)
    expires_at=Column(DateTime,index=True,nullable=False)
