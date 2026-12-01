"""Hang lenh web -> xe + nhat ky (audit). Lenh chi la YEU CAU: xe tu kiem tra an toan va tra ACCEPTED / REJECTED."""
import json
import time

from sqlmodel import select

from . import db
from .config import settings
from .models import Command


def create(username, command, params=None, robot_id=None, source='web'):
    with db.session() as s:
        c = Command(robot_id=robot_id or settings.robot_id, ts=time.time(), username=username, command=command,
                    params_json=json.dumps(params or {}), source=source)
        s.add(c)
        s.commit()
        s.refresh(c)
        return c.model_dump()


def _expire(s, now):
    for c in s.exec(select(Command).where(Command.status == 'PENDING', Command.ts < now - settings.command_ttl_s)).all():
        c.status, c.result_msg, c.ack_ts = 'EXPIRED', 'xe khong lay lenh trong %.0f s' % settings.command_ttl_s, now
        s.add(c)


def next_for(robot_id=None):
    """Xe goi dinh ky: lay 1 lenh PENDING cu nhat (chua het han) va danh dau SENT."""
    now = time.time()
    with db.session() as s:
        _expire(s, now)
        c = s.exec(select(Command).where(Command.robot_id == (robot_id or settings.robot_id), Command.status == 'PENDING')
                   .order_by(Command.id)).first()
        if c:
            c.status, c.sent_ts = 'SENT', now
            s.add(c)
        s.commit()
        if c:
            s.refresh(c)
            d = c.model_dump()
            d['params'] = json.loads(d.pop('params_json') or '{}')
            return d
    return None


def set_result(cmd_id, status, message=''):
    now = time.time()
    with db.session() as s:
        c = s.get(Command, cmd_id)
        if not c:
            return None
        c.status, c.result_msg = status, message
        if status in ('ACCEPTED', 'REJECTED') or c.ack_ts is None:
            c.ack_ts = now
        s.add(c)
        s.commit()
        s.refresh(c)
        return c.model_dump()


def get(cmd_id):
    with db.session() as s:
        c = s.get(Command, cmd_id)
        return c.model_dump() if c else None


def recent(limit=100):
    with db.session() as s:
        return [c.model_dump() for c in s.exec(select(Command).order_by(Command.id.desc()).limit(limit)).all()]
