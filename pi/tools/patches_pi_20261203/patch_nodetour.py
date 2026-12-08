p = "line_follow.py"
s = open(p).read()
a = """    ap.add_argument('--max-dist-m', type=float, help='thi nghiem: bam line toi da N m (encoder, D hieu chinh) roi dung')
"""
b = a + """    ap.add_argument('--no-detour', action='store_true', help='thi nghiem TN2: gap vat chi DUNG CHO, khong lap quy dao ne')
"""
c = """    cfg = yaml.safe_load(open('config.yaml'))
    fc, lc = cfg['follow'], cfg['line']
"""
d = """    cfg = yaml.safe_load(open('config.yaml'))
    if args.no_detour:
        cfg.setdefault('obstacle', {})['detour_enabled'] = False
    fc, lc = cfg['follow'], cfg['line']
"""
assert s.count(a) == 1 and s.count(c) == 1 and '--no-detour' not in s
open(p, "w").write(s.replace(a, b).replace(c, d))
print("patched")
