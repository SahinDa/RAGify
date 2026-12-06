# app/db/models.py
import uuid
from datetime import datetime , timezone
from enum import IntEnum
from sqlalchemy import Column, String,Integer, DateTime,Boolean
from app.db.database import Base  # or declarative_base()


class UserRole(IntEnum):
    USER = 1
    ADMIN = 2


class User(Base):
    __tablename__ = "users"

    # Maps directly to your Neon table columns
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    email = Column(String(255), unique=True, nullable=False)
    first_name = Column(String(100), nullable=False)
    last_name = Column(String(100), nullable=True)
    hashed_password = Column(String(255), nullable=False)
    role = Column(Integer, default=UserRole.USER.value, nullable=False)
    is_verified = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

class EmailOTP(Base):
    __tablename__ = "email_otps"

    email = Column(String(255), primary_key=True)
    otp_hash = Column(String(64), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    attempts = Column(Integer, default=0, nullable=False)
    last_sent_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    
from app.db.models import UserRole    