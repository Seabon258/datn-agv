p = "line_follow.py"
s = open(p).read()
a = """    ap.add_argument('--max-s', type=float, default=600)
"""
b = a + """    ap.add_argument('--max-dist-m', type=float, help='thi nghiem: bam line toi da N m (encoder, D hieu chinh) roi dung')
"""
c = """            if time.monotonic() - t0 > args.max_s:
                state, result = 'TIMEOUT', 'aborted'
                db.event('info', 'het thoi gian toi da %.0f s' % args.max_s, trip)
                break
"""
d = c + """            if args.max_dist_m and link and enc0 is not None and link.telem:
                _g = cfg.get('geometry', {})
                _d = abs(sum(a - b for a, b in zip(link.telem['enc'], enc0)) / 4.0) * 3.14159265 * _g.get('wheel_diam_mm', 80) / _g.get('enc_cpr', 3960) / 1000.0
                if _d >= args.max_dist_m:
                    state, result = 'DIST_DONE', 'ok'
                    db.event('info', 'du quang duong thi nghiem %.3f m (encoder)' % _d, trip)
                    break
"""
assert s.count(a) == 1 and s.count(c) == 1, (s.count(a), s.count(c))
assert '--max-dist-m' not in s
open(p, "w").write(s.replace(a, b).replace(c, d))
print("patched")
