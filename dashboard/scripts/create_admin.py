#!/usr/bin/env python3
"""Tao tai khoan dau tien (hoac them tai khoan):  python3 scripts/create_admin.py <ten> [--role admin|operator]
Mat khau nhap tu ban phim (khong hien, khong luu trong lich su lenh). --password chi dung cho script tu dong."""
import argparse
import getpass
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from app import auth, db  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument('username')
ap.add_argument('--role', default='admin', choices=['admin', 'operator'])
ap.add_argument('--password', help='(tuy chon) truyen mat khau, vd cho test tu dong')
a = ap.parse_args()
pw = a.password or getpass.getpass('Mat khau cho %s: ' % a.username)
if len(pw) < 6:
    sys.exit('Mat khau toi thieu 6 ky tu')
if not a.password and getpass.getpass('Nhap lai: ') != pw:
    sys.exit('Hai lan nhap khong khop')
db.init_engine()
try:
    auth.create_user(a.username, pw, a.role)
except ValueError as ex:
    sys.exit(str(ex))
print('Da tao tai khoan %s (%s)' % (a.username, a.role))
