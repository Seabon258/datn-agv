"""Dang nhap: mat khau bam argon2, phien = cookie ky bang itsdangerous (het han sau session_timeout_min).
Vai tro: operator (xem + dieu khien), admin (them quan ly user)."""
import time

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, InvalidHashError
from fastapi import Depends, HTTPException, Request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from . import db
from .config import settings
from .models import User

COOKIE = 'agv_session'
_ph = PasswordHasher()
_ser = URLSafeTimedSerializer(settings.session_secret, salt='agv-dashboard')


def hash_password(pw):
    return _ph.hash(pw)


def verify_password(pw, h):
    try:
        return _ph.verify(h, pw)
    except (VerifyMismatchError, InvalidHashError):
        return False


def create_user(username, password, role='operator'):
    with db.session() as s:
        if s.get(User, username):
            raise ValueError('user da ton tai')
        s.add(User(username=username, password_hash=hash_password(password), role=role, created_ts=time.time()))
        s.commit()


def authenticate(username, password):
    with db.session() as s:
        u = s.get(User, username)
        if u and verify_password(password, u.password_hash):
            return {'username': u.username, 'role': u.role}
    return None


def make_token(user):
    return _ser.dumps({'u': user['username'], 'r': user['role']})


def current_user(request: Request):
    tok = request.cookies.get(COOKIE)
    if not tok:
        return None
    try:
        d = _ser.loads(tok, max_age=settings.session_timeout_min * 60)
    except (BadSignature, SignatureExpired):
        return None
    with db.session() as s:
        u = s.get(User, d.get('u'))
    return {'username': u.username, 'role': u.role} if u else None


def require_user(request: Request):
    u = current_user(request)
    if not u:
        raise HTTPException(401, 'Chua dang nhap hoac phien da het han')
    return u


def require_admin(user=Depends(require_user)):
    if user['role'] != 'admin':
        raise HTTPException(403, 'Can quyen admin')
    return user


def user_count():
    with db.session() as s:
        return len(s.exec(__import__('sqlmodel').select(User)).all())
