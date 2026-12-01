#!/bin/bash
# LAY DATABASE tu Pi ve laptop (chay tren LAPTOP):  bash pi/tools/lay_database.sh
#  - sao luu AN TOAN (sqlite backup, khong chep thang file dang ghi) ca 2 database: xe (~/agv/agv.db) + dashboard
#  - chep ve ~/Downloads/agv_db/<ngay-gio>/ , xuat CSV cac bang chinh, mo DB Browser for SQLite
#  - KHONG lay bang user (mat khau bam) ra CSV
set -e
PI=${PI:-nhom6@192.168.29.51}
OUT=~/Downloads/agv_db/$(date +%Y%m%d_%H%M)
mkdir -p "$OUT"
echo "1) Sao luu tren Pi ..."
ssh -o BatchMode=yes -o ConnectTimeout=6 "$PI" 'python3 - <<EOF
import sqlite3
for src, dst in (("/home/nhom6/agv/agv.db", "/tmp/xe_agv.db"),
                 ("/home/nhom6/agv_dashboard/data/agv_dashboard.db", "/tmp/dashboard.db")):
    s = sqlite3.connect(src); d = sqlite3.connect(dst); s.backup(d); d.close(); s.close()
    print("  ok", src)
EOF'
echo "2) Chep ve $OUT ..."
scp -q -o BatchMode=yes "$PI:/tmp/xe_agv.db" "$PI:/tmp/dashboard.db" "$OUT/"
ssh -o BatchMode=yes "$PI" 'rm -f /tmp/xe_agv.db /tmp/dashboard.db'
echo "3) Xuat CSV ..."
python3 - "$OUT" <<'EOF'
import csv, os, sqlite3, sys
out = sys.argv[1]
os.makedirs(os.path.join(out, 'csv'), exist_ok=True)
jobs = {'xe_agv.db': ['trips', 'events', 'lift_log', 'telemetry', 'battery_log'],
        'dashboard.db': ['order', 'orderstep', 'event', 'liftlog', 'command', 'telemetry']}
for dbf, tables in jobs.items():
    c = sqlite3.connect(os.path.join(out, dbf))
    have = {r[0] for r in c.execute("select name from sqlite_master where type='table'")}
    for t in tables:
        if t not in have:
            continue
        cur = c.execute('select * from "%s"' % t)
        fn = os.path.join(out, 'csv', '%s__%s.csv' % (dbf.split('.')[0], t))
        with open(fn, 'w', newline='', encoding='utf-8-sig') as f:      # utf-8-sig: Excel mo dung tieng Viet
            w = csv.writer(f)
            w.writerow([d[0] for d in cur.description])
            n = 0
            for row in cur:
                w.writerow(row); n += 1
        print('  %-38s %6d dong' % (os.path.basename(fn), n))
EOF
echo "Xong: $OUT"
if command -v sqlitebrowser >/dev/null && [ -z "$NO_OPEN" ]; then
    (sqlitebrowser "$OUT/xe_agv.db" >/dev/null 2>&1 &)
fi
