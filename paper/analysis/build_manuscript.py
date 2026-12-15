#!/usr/bin/env python3
"""Build paper/Manuscript_v2.docx from '/home/bon/datn/Manuscript v1.docx' (v1 is only read).

    cd /home/bon/datn/paper && python3 analysis/build_manuscript.py

Stage 1 edits (format / technical) are applied here paragraph by paragraph (v1 body indices, see
results/v1_dump.txt). Later stages add generated content from content.py (numbers are read from results/*.csv|json,
never typed by hand). Equation numbers, citations and the reference list are resolved at the end.
"""
import copy
import json
import os
import re
import sys
import zipfile

from lxml import etree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from docxlib import (E, M, NS, TEXT_W, Media, W, bullet, caption, eqpara, heading, image_para, para, q, rich,  # noqa
                     run, table, text_of)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
V1 = '/home/bon/datn/Manuscript v1.docx'
OUT = os.path.join(ROOT, 'Manuscript_v2.docx')


# ============================================================ low-level edits on v1 paragraphs
def wts(p):
    return [t for t in p.iter(q('w:t'))]


def sub_text(p, old, new, count=1):
    """Replace text that may span several w:t of one paragraph (outside math)."""
    ts = wts(p)
    full = ''.join(t.text or '' for t in ts)
    n = 0
    while old in full and n < count:
        i = full.index(old)
        j = i + len(old)
        pos = 0
        first = True
        for t in ts:
            s = t.text or ''
            a, b = pos, pos + len(s)
            if b > i and a < j:                       # overlaps
                lo, hi = max(i, a) - a, min(j, b) - a
                t.text = s[:lo] + (new if first else '') + s[hi:]
                first = False
                t.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
            pos = b
        full = ''.join(t.text or '' for t in ts)
        n += 1
    if n == 0:
        raise ValueError('text not found: %r in %r' % (old, full[:120]))


def text_to_math(p, old, omath):
    """Replace plain text `old` (inside one w:t) by an inline oMath."""
    for t in wts(p):
        if t.text and old in t.text:
            r = t.getparent()
            before, after = t.text.split(old, 1)
            r2 = copy.deepcopy(r)
            t.text = before
            t.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
            r2.find(q('w:t')).text = after
            r2.find(q('w:t')).set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
            r.addnext(omath)
            omath.addnext(r2)
            return
    raise ValueError('text_to_math: %r not found in %r' % (old, text_of(p)[:100]))


def strip_math_parens(p):
    """'(' + inline math + ')' -> inline math (v1 wraps many symbols in redundant parentheses)."""
    for om in p.findall(q('m:oMath')):
        prv, nxt = om.getprevious(), om.getnext()
        if prv is None or nxt is None or prv.tag != q('w:r') or nxt.tag != q('w:r'):
            continue
        tp, tn = prv.find(q('w:t')), nxt.find(q('w:t'))
        if tp is not None and tn is not None and (tp.text or '').endswith('(') and (tn.text or '').startswith(')'):
            tp.text = tp.text[:-1]
            tn.text = tn.text[1:]


def drop_highlight_runs(p):
    for r in list(p.iter(q('w:r'))):
        if r.find('w:rPr/w:highlight', NS) is not None:
            r.getparent().remove(r)


def set_text(p, text, sz=20, std=True):
    """Replace all content of a paragraph by rich text (std: standard body-paragraph pPr)."""
    for c in list(p):
        if c.tag != q('w:pPr') or std:
            p.remove(c)
    if std:
        from docxlib import ppr
        p.insert(0, ppr())
    for r in rich(text, sz):
        p.append(r)
    return p


def math_text_fix(root):
    """Global OMML/text fixes: capital Kappa -> kappa, decimal comma -> point."""
    dec = re.compile(r'(?<![\d,])([01]),(\d+)')
    for t in root.iter(q('m:t'), q('w:t')):
        if t.text:
            s = t.text.replace('Κ', 'κ')
            s = dec.sub(r'\1.\2', s)
            if t.tag == q('m:t'):
                s = s.replace('-', '\u2212')            # true minus sign in math
            t.text = s


def eq_from(p, label, prepend=None, append=None):
    """Re-layout a v1 display-equation paragraph: centred math + right number (n)."""
    oms = p.findall('.//' + q('m:oMath'))
    om = oms[0]
    for extra in oms[1:]:
        for c in list(extra):
            om.append(c)
    if prepend:
        for i, x in enumerate(M._c(prepend)):
            om.insert(i, x)
    if append:
        for x in M._c(append):
            om.append(x)
    return eqpara(om, label)


def eq_stack(paras, label):
    """Several v1 one-line equation paragraphs -> one equation array."""
    rows = []
    for p in paras:
        om = p.find('.//' + q('m:oMath'))
        rows.append(list(om))
    return eqpara(M.omath(M.arr(rows)), label)


def as_heading(p, level=None):
    t = text_of(p).strip()
    if level is None:
        level = 3 if re.match(r'^\d+\.\d+\.\d+\.', t) else 2 if re.match(r'^\d+\.\d+\.', t) else 1
    return heading(t, level)


def as_caption(p):
    drop_highlight_runs(p)
    return caption(text_of(p).strip())


# ============================================================ styles
def fix_styles(st):
    root = st.getroot()

    def style(sid):
        return root.find('w:style[@w:styleId="%s"]' % sid, NS)

    for sid, sz, before, after, italic in (('Heading1', 24, 240, 80, False), ('Heading2', 20, 160, 80, False),
                                           ('Heading3', 20, 120, 60, True)):
        s = style(sid)
        for tag in ('w:pPr', 'w:rPr'):
            old = s.find(q(tag))
            if old is not None:
                s.remove(old)
        lvl = {'Heading1': 0, 'Heading2': 1, 'Heading3': 2}[sid]
        s.append(E('w:pPr', None, E('w:keepNext'), E('w:keepLines'),
                   E('w:spacing', {'w:before': before, 'w:beforeAutospacing': 0, 'w:after': after, 'w:afterAutospacing': 0}),
                   E('w:outlineLvl', {'w:val': lvl})))
        rp = E('w:rPr', None, E('w:rFonts', {'w:ascii': 'Times New Roman', 'w:hAnsi': 'Times New Roman',
                                             'w:cs': 'Times New Roman'}), E('w:b'), E('w:bCs'))
        if italic:
            rp.append(E('w:i'))
        rp.append(E('w:color', {'w:val': '000000'}))
        rp.append(E('w:sz', {'w:val': sz}))
        rp.append(E('w:szCs', {'w:val': sz}))
        s.append(rp)
    if style('Caption') is None:
        root.append(E('w:style', {'w:type': 'paragraph', 'w:styleId': 'Caption'},
                      E('w:name', {'w:val': 'caption'}), E('w:basedOn', {'w:val': 'Normal'}),
                      E('w:next', {'w:val': 'Normal'}), E('w:qFormat'),
                      E('w:pPr', None, E('w:spacing', {'w:before': 60, 'w:after': 160}), E('w:jc', {'w:val': 'center'})),
                      E('w:rPr', None, E('w:sz', {'w:val': 18}), E('w:szCs', {'w:val': 18}))))
    # body font: Times New Roman everywhere (v1 used theme minor font = Calibri/Aptos)
    dd = root.find('w:docDefaults/w:rPrDefault/w:rPr', NS)
    f = dd.find(q('w:rFonts'))
    for a in list(f.attrib):
        del f.attrib[a]
    for k in ('ascii', 'hAnsi', 'cs', 'eastAsia'):
        f.set(q('w:' + k), 'Times New Roman')


# ============================================================ citations / equations resolution
REFS = json.load(open(os.path.join(ROOT, 'results', 'references.json')))


def resolve(body):
    """{cite:doi;doi} -> [n] in order of first appearance; {eq:label} -> number in document order."""
    order = []
    # equations: numbering in document order of the '({eq:x})' labels
    eqn = {}
    for t in body.iter(q('w:t')):
        for lab in re.findall(r'\(\{eq:([\w-]+)\}\)', t.text or ''):
            if lab not in eqn:
                eqn[lab] = len(eqn) + 1
    for t in body.iter(q('w:t')):
        s = t.text or ''
        if '{cite:' in s:
            def rep(m):
                nums = []
                for d in m.group(1).split(';'):
                    if d not in order:
                        order.append(d)
                    nums.append(order.index(d) + 1)
                return fmt_cites(nums)
            s = re.sub(r'\{cite:([^}]+)\}', rep, s)
        if '{eq:' in s:
            s = re.sub(r'\{eq:([\w-]+)\}', lambda m: str(eqn[m.group(1)]), s)
        t.text = s
    return order, eqn


def fmt_cites(nums):
    nums = sorted(nums)
    groups, start, prev = [], nums[0], nums[0]
    for n in nums[1:] + [None]:
        if n is not None and n == prev + 1:
            prev = n
            continue
        groups.append('[%d]' % start if start == prev else ('[%d], [%d]' % (start, prev) if prev == start + 1
                                                             else '[%d]–[%d]' % (start, prev)))
        if n is not None:
            start = prev = n
    return ', '.join(groups)


# ============================================================ main build
def build():
    z = zipfile.ZipFile(V1)
    doc = etree.fromstring(z.read('word/document.xml'))
    styles = etree.ElementTree(etree.fromstring(z.read('word/styles.xml')))
    rels = etree.fromstring(z.read('word/_rels/document.xml.rels'))
    body = doc.find(q('w:body'))
    O = list(body)                       # v1 elements by index
    sect = O[-1]
    math_text_fix(doc)
    media = Media(rels)
    numpr_bullet = O[298].find('w:pPr/w:numPr', NS)
    import content                        # generated sections (later stages); may be a stub
    ctx = dict(O=O, media=media, numpr_bullet=numpr_bullet, ROOT=ROOT)
    out = []
    A = out.append

    # ---------------- title block (v1 0-55 = Vietnamese notes + duplicate ablation table -> PROGRESS.md; 57 = VN title)
    for i in (56, 58, 59, 60):
        A(O[i])
    for el in content.abstract(ctx):
        A(el)

    # ---------------- 1. Introduction
    A(as_heading(O[62], 1))
    A(set_text(O[63], content.INTRO_P1))
    A(set_text(O[64], content.INTRO_P2))
    A(set_text(O[65], content.INTRO_P3))
    for i in (66, 67, 68, 69, 70, 71):
        A(O[i])
    A(set_text(O[72], content.CONTRIB4) if content.CONTRIB4 else O[72])
    A(set_text(O[73], content.ROADMAP))

    # ---------------- 2. System
    A(as_heading(O[74], 1)); A(as_heading(O[75], 2))
    for i in (76, 77, 78, 79):
        A(O[i])
    for el in content.figure(ctx, 1):
        A(el)
    A(as_caption(O[81]))
    for el in content.figure(ctx, 2):
        A(el)
    A(as_caption(O[110]))
    A(as_heading(O[111], 2)); A(O[112])
    p = O[113]; strip_math_parens(p)
    text_to_math(p, '(u)', M.omath('u')); text_to_math(p, '(v)', M.omath('v')); A(p)
    A(eq_from(O[114], 'calX'))
    p = O[115]; strip_math_parens(p); A(p)
    A(eq_from(O[116], 'calS'))
    A(O[117])
    A(eq_from(O[118], 'calY'))
    p = O[119]; strip_math_parens(p); text_to_math(p, '(Y)', M.omath('Y')); A(p)
    p = O[120]; strip_math_parens(p); A(p)
    p = O[121]; text_to_math(p, '(g)', M.omath('g')); A(p)
    A(eq_from(O[122], 'calMeas'))
    A(O[123]); A(O[124])
    for el in content.figure(ctx, 3):
        A(el)
    A(as_caption(O[126]))                                   # 127 (VN note) dropped
    A(as_heading(O[129], 2))
    p = O[130]; strip_math_parens(p)
    text_to_math(p, '(x)', M.omath('x')); text_to_math(p, '(y)', M.omath('y')); A(p)
    A(O[131])
    A(eq_from(O[132], 'invKin'))
    A(O[133]); A(O[134])
    A(eq_from(O[135], 'kenc'))
    p = O[137]; strip_math_parens(p); text_to_math(p, '(D)', M.omath('D')); A(p)
    A(O[138])
    A(eq_from(O[140], 'fwdKin'))
    A(O[141])
    A(eq_from(O[142], 'odo'))
    p = O[143]; strip_math_parens(p); sub_text(p, '((x,y))', '(x, y)'); A(p)
    A(as_heading(O[144], 2)); A(O[145]); A(caption(text_of(O[146]))); A(O[147]); A(O[148])
    A(as_heading(O[149], 2)); A(O[150])
    for mt in O[151].iter(q('m:t')):                          # state symbol: x_k (lower case, as in Sections 3)
        if mt.text == 'X':
            mt.text = 'x'
    A(eq_from(O[151], 'state'))
    for i in (152, 153, 154, 155, 156):
        A(O[i])
    p = O[157]; strip_math_parens(p)
    text_to_math(p, '(\\omega)', M.omath('ω'))
    A(p)
    pm = '\u2212'                                         # v1 rows (158-160) are malformed OMML -> rebuilt
    A(eqpara(M.omath(M.arr([
        [M.subsup('d', 'k+1', pm), '=', M.sub('d', 'k'), '+', M.d([M.sub('v', 'x'), M.r('sin', True), M.sub('ψ', 'k'), '+',
                                                                   M.sub('v', 'y'), M.r('cos', True), M.sub('ψ', 'k')]),
         M.r('Δ', True), 't'],
        [M.subsup('ψ', 'k+1', pm), '=', M.sub('ψ', 'k'), '+', M.d(['ω', '−', M.sub('κ', 'k'), M.sub('v', 'x')]),
         M.r('Δ', True), 't'],
        [M.subsup('κ', 'k+1', pm), '=', M.sub('κ', 'k')]])), 'pred'))
    p = O[161]; sub_text(p, '((-))', '“−”'); A(p)
    A(O[162])
    A(eq_from(O[163], 'jac'))
    p = O[164]; sub_text(p, 'is written as.', 'is written as'); A(p)
    A(eq_from(O[165], 'meas', prepend=[M.sub('z', 'k'), '=']))
    A(set_text(O[166], 'where *v*_{k} represents the camera measurement noise. The measurement covariance is adapted '
                         'according to the estimated camera confidence, as described in Section 3.2.'))
    A(O[167])
    A(as_heading(O[168], 2)); A(O[169]); A(O[170]); A(caption(text_of(O[171]))); A(O[172])
    p = O[173]; sub_text(p, 'presented in Section 4', 'presented in Section 5'); A(p)

    # ---------------- 3. Method
    A(as_heading(O[174], 1)); A(O[175])
    A(as_heading(O[176], 2))
    p = O[177]; strip_math_parens(p); A(p)
    p = O[178]; text_to_math(p, '(v)', M.omath('v')); A(p)
    A(eq_from(O[179], 'wexp'))
    A(set_text(O[180], content.TAPE_SENTENCE))
    A(eq_from(O[181], 'cbands'))
    A(O[182]); A(eq_from(O[183], 'calign')); A(O[184])
    p = O[185]
    om = p.findall(q('m:oMath'))[1]                         # first of "r_0 and r_0" -> r
    for c in list(om):
        om.remove(c)
    om.append(M.r('r'))
    A(p)
    A(eq_from(O[186], 'cpix'))
    A(O[187])
    A(eq_from(O[188], 'cimg'))
    p = O[189]; strip_math_parens(p)
    sub_text(p, '). The trapezoidal', '. The trapezoidal')
    sub_text(p, '[25,245]', '[25, 245]'); sub_text(p, '[60,200]', '[60, 200]')
    A(p); A(O[190])
    A(eq_from(O[191], 'conf'))
    A(para('with *α* = 0.3 and *c*_{k} the smoothed confidence of frame *k*.', before=0))
    p = O[193]
    sub_text(p, 'adds approximately 3.2 ms per frame on the Raspberry Pi platform',
             'adds a median of 1.7 ms per frame on the Raspberry Pi 4 (95th percentile 3.1 ms; Section 5.7)')
    A(p)
    for el in content.figure(ctx, 4):
        A(el)
    A(as_caption(O[195]))
    for el in content.figure(ctx, 5):
        A(el)
    A(as_caption(O[197]))
    A(caption(text_of(O[198]), keep_next=True)); A(content.table3(ctx, O[199]))
    A(as_heading(O[200], 2))
    A(para(content.EKF_INTRO))                               # replaces duplicated state/model/Jacobian (v1 201-207)
    A(O[208]); A(eq_from(O[209], 'Ppred')); A(O[210]); A(eq_from(O[211], 'Q')); A(O[212]); A(eq_from(O[213], 'sv'))
    p = O[214]; strip_math_parens(p); A(p)
    A(para(content.EKF_MEAS))                                # replaces duplicated measurement model (v1 215-216)
    A(O[217]); A(eq_from(O[218], 'R'))
    A(set_text(O[219], content.EPS_SENTENCE))
    A(eq_from(O[220], 'R0'))
    A(O[221]); A(O[222])
    A(eq_from(O[223], 'innov')); A(eq_from(O[224], 'S')); A(eq_from(O[225], 'nis'))
    A(set_text(O[226], 'The measurement is accepted only when *D*_{k}^{2} < *γ* = 9.21, the 99% quantile of the '
                       'chi-square distribution with two degrees of freedom. For accepted measurements, the Kalman '
                       'gain and state update are'))
    A(eq_from(O[227], 'gain')); A(eq_from(O[228], 'upd'))
    A(O[229]); A(eq_from(O[230], 'joseph'))
    A(O[231])
    for el in content.figure(ctx, 6):
        A(el)
    A(as_caption(O[233]))
    A(caption(text_of(O[234]), keep_next=True))
    t4 = O[235]
    for t in t4.iter(q('m:t')):                               # Table 4: curvature coefficient is q_kappa, not q_psi
        if t.text == 'ψ' and 'Curvature' in text_of(t.getparent().getparent().getparent().getparent().getparent()):
            t.text = 'κ'
    A(content.table4(ctx, t4))
    A(as_heading(O[236], 2))
    A(para('The controller uses the EKF estimates to generate the angular-velocity command. Under a local '
           'straight-line approximation, the line-relative error dynamics are'))
    A(eqpara(M.omath(M.dot('d'), '=', 'v', 'ψ', ',  ', M.dot('ψ'), '=', 'ω'), 'lin'))
    A(O[238]); A(eq_from(O[239], 'law')); A(O[240]); A(eq_from(O[241], 'gains'))
    A(para(content.PSIREF_SENTENCE))
    A(eqpara(M.omath('ω', '=', '−', M.sub('k', 'ψ'), M.d(['ψ', '−', M.sub('ψ', 'ref')]), ',  ',
                     M.sub('ψ', 'ref'), '=', M.fn('clip', ['−', M.frac([M.sub('k', 'd'), 'd', '+', M.sub('k', 'i'),
                                                                        '∫', 'd', ' ', 'd', 't'], M.sub('k', 'ψ')),
                                                           ',', '±', M.sub('ψ', 'ref,max')])), 'psiref'))
    p = O[242]; A(p)
    A(eqpara(M.omath(M.d('ω', '|', '|'), '≤', '0.6', M.r(' rad/s,   ', True), M.d(M.dot('ω'), '|', '|'), '≤', '3',
                     M.r(' rad/s²', True)), 'wlim'))
    A(O[244]); A(eq_from(O[245], 'vref')); A(O[246])
    A(eq_from(O[247], 'gc')); A(eq_from(O[248], 'hs')); A(eq_from(O[249], 'apsi'))
    A(O[250]); A(eq_from(O[251], 'sigd'))
    A(set_text(O[252], content.CTRL_PARAMS))
    for el in content.figure(ctx, 7):
        A(el)
    A(as_caption(O[254]))
    A(as_heading(O[255], 2))
    A(O[256])
    p = O[257]
    sub_text(p, 'when (0.1 ', 'when 0.1 ')
    sub_text(p, '0.6). A rejected', '0.6. A rejected')
    A(p)
    A(eq_from(O[258], 'ngood'))
    A(O[259]); A(O[260])
    for el in content.figure(ctx, 8):
        A(el)
    A(as_caption(O[262]))
    A(caption('Algorithm 1. Confidence-aware adaptive line tracking (one control cycle).', keep_next=True))
    for i in range(264, 284):
        p = O[i]
        if i == 268:
            sub_text(p, '(25)–(26)', '({eq:conf})')
        A(p)

    # ---------------- 4. Experimental setup (text revised in stage 7 through content.section4)
    for el in content.section4(ctx):
        A(el)
    # ---------------- 5. Results + 6. Conclusion
    for el in content.section5(ctx):
        A(el)
    for el in content.section6(ctx):
        A(el)

    # ---------------- back matter
    p = O[503]
    sub_text(p, 'Faculty of Electronic Engineering', 'Faculty of Electronics Technology')
    A(p)
    A(set_text(O[504], content.DATA_AVAIL))
    A(O[505]); A(O[506])
    p = O[507]; sub_text(p, 'Scholaryly', 'Scholarly'); A(p)
    A(heading('References', 1))

    # ---------------- assemble
    for c in list(body):
        body.remove(c)
    for el in out:
        body.append(el)
    order, eqn = resolve(body)
    for t in body.iter(q('w:t')):                      # keep spaces next to inline math
        t.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
    for n, d in enumerate(order, 1):
        body.append(para('[%d] %s' % (n, REFS[d]['ieee']), jc='both', sz=18, before=0, after=40,
                         ind={'w:left': 400, 'w:hanging': 400}))
    body.append(sect)
    fix_styles(styles)

    # ---------------- write package
    zout = zipfile.ZipFile(OUT, 'w', zipfile.ZIP_DEFLATED)
    for item in z.infolist():
        if item.filename.endswith('/'):
            continue
        data = z.read(item.filename)
        if item.filename == 'word/document.xml':
            data = etree.tostring(doc, xml_declaration=True, encoding='UTF-8', standalone=True)
        elif item.filename == 'word/styles.xml':
            data = etree.tostring(styles, xml_declaration=True, encoding='UTF-8', standalone=True)
        elif item.filename == 'word/_rels/document.xml.rels':
            data = etree.tostring(rels, xml_declaration=True, encoding='UTF-8', standalone=True)
        elif item.filename == '[Content_Types].xml' and b'Extension="png"' not in data:
            data = data.replace(b'<Default ', b'<Default Extension="png" ContentType="image/png"/><Default ', 1)
        zout.writestr(item, data)
    for name, data in media.files.items():
        zout.writestr(name, data)
    zout.close()
    json.dump({'equations': eqn, 'citation_order': order}, open(os.path.join(ROOT, 'results', 'build_index.json'), 'w'),
              indent=1)
    try:
        import results_text
        results_text.write_provenance()
    except ImportError:
        pass
    print('wrote', OUT, '| equations:', len(eqn), '| references cited:', len(order))


if __name__ == '__main__':
    build()
