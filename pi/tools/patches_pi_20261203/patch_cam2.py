"""Them --cam2 (camera phu bam line) vao line_follow.py. Chi co tac dung khi bat --cam2."""
p = "line_follow.py"
s = open(p).read()
assert '--cam2' not in s


def sub(old, new):
    global s
    assert s.count(old) == 1, old[:60]
    s = s.replace(old, new)


# A) tham so
sub("""    ap.add_argument('--no-detour', action='store_true', help='thi nghiem TN2: gap vat chi DUNG CHO, khong lap quy dao ne')
""", """    ap.add_argument('--no-detour', action='store_true', help='thi nghiem TN2: gap vat chi DUNG CHO, khong lap quy dao ne')
    ap.add_argument('--cam2', action='store_true',
                    help='camera PHU (Pi Camera Module 3, cam2_person.py): dung so do line cua no khi camera chinh mat line (FOLLOW)')
""")

# B) ham doc so do camera 2
sub("""def _distance_m(enc, enc0):""", """def cam2_line(c2cfg):
    \"\"\"So do line moi nhat cua camera 2 (cam2_line.json). Cu / tin cay thap / khong thay -> None.\"\"\"
    try:
        with open(c2cfg.get('line_json', 'cam2_line.json')) as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    if (not d.get('found') or time.time() - float(d.get('ts', 0)) > c2cfg.get('max_age_s', 0.25)
            or float(d.get('conf', 0)) < c2cfg.get('min_conf', 0.4)):
        return None
    return d


def _distance_m(enc, enc0):""")

# C) khoi tao truoc vong lap
sub("""    enc0 = link.telem['enc'] if link else None
""", """    enc0 = link.telem['enc'] if link else None
    c2cfg = cfg.get('cam2', {}) or {}
    c2st = {'on': False, 'frames': 0, 't_need': 0.0}         # --cam2: dang dung camera 2? / so khung da dung
""")

# D) thay so do khi camera chinh mat line
sub("""            r = det.process(frame)
            frame_i += 1
""", """            r = det.process(frame)
            frame_i += 1
            c2_used = False
            if args.cam2:
                if time.monotonic() - c2st['t_need'] > 0.5:  # bao dich vu agv-cam2 giu camera bat
                    c2st['t_need'] = time.monotonic()
                    try:
                        open('cam2.need', 'w').close()
                    except OSError:
                        pass
                # CHI khi dang bam line binh thuong: khong o tram, khong vua thay nga re (goc cua chui duoi xe: xu ly nhu cu)
                if (not r['found'] and mode == 'FOLLOW' and dock_sid is None
                        and time.monotonic() - corner_seen_t >= fc.get('corner_memory_s', 1.5)):
                    c2m = cam2_line(c2cfg)
                    if c2m is not None:
                        e2 = max(-1.0, min(1.0, c2m['off_mm'] / c2cfg.get('err_scale_mm', 264.0)))
                        r = dict(r, found=True, error=e2, near_error=e2, angle=c2m['ang_deg'], corner=False, cross=False,
                                 g_offset_mm=c2m['off_mm'], g_angle=c2m['ang_deg'], g_dist_mm=None, g_pts=None)
                        c2_used = True
                        c2st['frames'] += 1
                if c2_used != c2st['on']:
                    c2st['on'] = c2_used
                    db.event('info', ('camera chinh mat line -> dung CAMERA 2 (lech %.0f mm)' % r['g_offset_mm']) if c2_used
                             else 'het dung camera 2 (tong %d khung)' % c2st['frames'], trip)
""")

# E) gioi han toc do khi dang dung camera 2
sub("""                    vx = fc['slow_speed'] if slow else fc['speed']
                    dock_blind_enc = None
""", """                    vx = fc['slow_speed'] if slow else fc['speed']
                    if c2_used:
                        vx = min(vx, c2cfg.get('follow_speed', 1500))   # so do camera 2 o xa, tre hon -> chay cham
                    dock_blind_enc = None
""")
open(p, "w").write(s)
print("patched")
