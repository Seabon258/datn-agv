"""Small lxml helpers to edit Manuscript v1's WordprocessingML/OMML in place (no pandoc available).

Rich-text mini markup used by rich():  **bold**  *italic*  _{sub}  ^{sup}  [[TODO-...]] (yellow highlight)
Math builder (OMML): M.r('x'), M.sub(b, s), M.sup(b, s), M.subsup(b, s, p), M.frac(n, d), M.d(x, '(', ')'),
                     M.fn('clip', x), M.arr([...rows]), M.omath(*parts). A str argument becomes an m:r.
"""
import copy
import re

from lxml import etree

W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
MNS = 'http://schemas.openxmlformats.org/officeDocument/2006/math'
R = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
NS = {'w': W, 'm': MNS, 'r': R}
TEXT_W = 9360          # text width (dxa): Letter 12240 - 2 x 1440


def q(t):
    p, n = t.split(':')
    return '{%s}%s' % ({'w': W, 'm': MNS, 'r': R}[p], n)


def E(tag, attrib=None, *children, text=None):
    e = etree.Element(q(tag))
    for k, v in (attrib or {}).items():
        e.set(q(k) if ':' in k else k, str(v))
    for c in children:
        if c is not None:
            e.append(c)
    if text is not None:
        e.text = text
    return e


def text_of(el):
    return ''.join(t.text or '' for t in el.iter(q('w:t'), q('m:t')))


# ---------------------------------------------------------------- runs / paragraphs
def rpr(sz=20, b=False, i=False, vert=None, hl=None, color=None, font=None):
    r = E('w:rPr')
    if font:
        r.append(E('w:rFonts', {'w:ascii': font, 'w:hAnsi': font, 'w:cs': font}))
    if b:
        r.append(E('w:b')); r.append(E('w:bCs'))
    if i:
        r.append(E('w:i')); r.append(E('w:iCs'))
    if color:
        r.append(E('w:color', {'w:val': color}))
    r.append(E('w:sz', {'w:val': sz})); r.append(E('w:szCs', {'w:val': sz}))
    if hl:
        r.append(E('w:highlight', {'w:val': hl}))
    if vert:
        r.append(E('w:vertAlign', {'w:val': vert}))
    return r


def run(text, **kw):
    t = E('w:t', text=text)
    t.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
    return E('w:r', None, rpr(**kw), t)


_TOK = re.compile(r'(\[\[TODO[^\]]*\]\]|\*\*.+?\*\*|\*[^*]+?\*|_\{[^}]*\}|\^\{[^}]*\})')


def rich(text, sz=20, b=False, i=False):
    out = []
    for part in _TOK.split(text):
        if not part:
            continue
        if part.startswith('[[TODO'):
            out.append(run(part, sz=sz, b=b, i=i, hl='yellow'))
        elif part.startswith('**'):
            out.extend(rich(part[2:-2], sz, True, i))
        elif part.startswith('*'):
            out.extend(rich(part[1:-1], sz, b, True))
        elif part.startswith('_{'):
            out.extend(_vert(rich(part[2:-1], sz, b, i), 'subscript'))
        elif part.startswith('^{'):
            out.extend(_vert(rich(part[2:-1], sz, b, i), 'superscript'))
        else:
            out.append(run(part, sz=sz, b=b, i=i))
    return out


def _vert(runs, v):
    for r in runs:
        rp = r.find(q('w:rPr'))
        rp.append(E('w:vertAlign', {'w:val': v}))
    return runs


def ppr(style='NormalWeb', jc='both', before=120, after=120, keep_next=False, ind=None, tabs=None, num=None,
        line=None):
    p = E('w:pPr')
    p.append(E('w:pStyle', {'w:val': style}))
    if keep_next:
        p.append(E('w:keepNext'))
    if num is not None:
        p.append(copy.deepcopy(num))
    if tabs:
        tb = E('w:tabs')
        for kind, pos in tabs:
            tb.append(E('w:tab', {'w:val': kind, 'w:pos': pos}))
        p.append(tb)
    sp = {'w:before': before, 'w:beforeAutospacing': 0, 'w:after': after, 'w:afterAutospacing': 0}
    if line:
        sp.update({'w:line': line, 'w:lineRule': 'auto'})
    p.append(E('w:spacing', sp))
    if ind:
        p.append(E('w:ind', ind))
    if jc:
        p.append(E('w:jc', {'w:val': jc}))
    return p


def para(content, style='NormalWeb', jc='both', sz=20, **kw):
    p = E('w:p', None, ppr(style, jc, **kw))
    for r in (rich(content, sz) if isinstance(content, str) else content):
        p.append(r)
    return p


def heading(text, level):
    style = {1: 'Heading1', 2: 'Heading2', 3: 'Heading3'}[level]
    return para(text, style=style, jc='left', sz={1: 24, 2: 20, 3: 20}[level], before=240 if level == 1 else 160,
                after=80, keep_next=True)


def caption(text, keep_next=False):
    """'Fig. 3. xxx' / 'Table 2. xxx' -> bold label + plain text, style Caption."""
    m = re.match(r'((?:Fig\.|Table|Algorithm)\s+\d+\.)\s*(.*)', text, re.S)
    runs = [run(m.group(1) + ' ', sz=18, b=True)] + rich(m.group(2), 18) if m else rich(text, 18)
    return para(runs, style='Caption', jc='center', keep_next=keep_next, before=60, after=160)


def bullet(text, numpr, sz=20):
    return para(text, num=numpr, sz=sz, before=40, after=40)


# ---------------------------------------------------------------- tables
def table(rows, widths=None, sz=18, header_rows=1, align=None):
    """rows: list of lists of str (rich markup). Three-line (booktabs-like) table, centred."""
    ncol = len(rows[0])
    widths = widths or [TEXT_W // ncol] * ncol
    tbl = E('w:tbl')
    tp = E('w:tblPr', None,
           E('w:tblW', {'w:w': sum(widths), 'w:type': 'dxa'}), E('w:jc', {'w:val': 'center'}),
           E('w:tblBorders', None,
             E('w:top', {'w:val': 'single', 'w:sz': 12, 'w:space': 0, 'w:color': '000000'}),
             E('w:bottom', {'w:val': 'single', 'w:sz': 12, 'w:space': 0, 'w:color': '000000'})),
           E('w:tblLayout', {'w:type': 'fixed'}),
           E('w:tblCellMar', None, E('w:left', {'w:w': 60, 'w:type': 'dxa'}), E('w:right', {'w:w': 60, 'w:type': 'dxa'})),
           E('w:tblLook', {'w:val': '04A0', 'w:firstRow': 1, 'w:lastRow': 0, 'w:firstColumn': 1, 'w:lastColumn': 0,
                           'w:noHBand': 0, 'w:noVBand': 1}))
    tbl.append(tp)
    g = E('w:tblGrid')
    for w in widths:
        g.append(E('w:gridCol', {'w:w': w}))
    tbl.append(g)
    for ri, row in enumerate(rows):
        tr = E('w:tr')
        if ri < header_rows:
            tr.append(E('w:trPr', None, E('w:tblHeader'), E('w:cantSplit')))
        else:
            tr.append(E('w:trPr', None, E('w:cantSplit')))
        for ci, cell in enumerate(row):
            tcp = E('w:tcPr', None, E('w:tcW', {'w:w': widths[ci], 'w:type': 'dxa'}))
            if ri == header_rows - 1:
                tcp.append(E('w:tcBorders', None, E('w:bottom', {'w:val': 'single', 'w:sz': 6, 'w:space': 0, 'w:color': '000000'})))
            tcp.append(E('w:vAlign', {'w:val': 'center'}))
            jc = (align[ci] if align else ('left' if ci == 0 else 'center'))
            p = E('w:p', None, ppr('Normal', jc, before=20, after=20))
            for r in rich(str(cell), sz, b=ri < header_rows):
                p.append(r)
            tr.append(E('w:tc', None, tcp, p))
        tbl.append(tr)
    return tbl


# ---------------------------------------------------------------- images
class Media:
    """Registers PNG images in the package (word/media + rels + content type)."""

    def __init__(self, rels_root):
        self.rels = rels_root
        self.files = {}          # zip path -> bytes
        ids = [int(r.get('Id')[3:]) for r in rels_root if r.get('Id', '').startswith('rId')]
        self.next = max(ids) + 1
        self.n = 100

    def add(self, path):
        rid = 'rId%d' % self.next
        self.next += 1
        self.n += 1
        name = 'media/fig_%d.png' % self.n
        self.files['word/' + name] = open(path, 'rb').read()
        etree.SubElement(self.rels, '{http://schemas.openxmlformats.org/package/2006/relationships}Relationship',
                         Id=rid, Type='http://schemas.openxmlformats.org/officeDocument/2006/relationships/image',
                         Target=name)
        return rid, self.n


def image_para(media, path, width_in):
    from PIL import Image
    w, h = Image.open(path).size
    cx = int(width_in * 914400)
    cy = int(cx * h / w)
    rid, n = media.add(path)
    xml = ('<w:r xmlns:w="%s" xmlns:r="%s"><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0" '
           'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing">'
           '<wp:extent cx="%d" cy="%d"/><wp:docPr id="%d" name="Figure %d"/>'
           '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
           '<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
           '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
           '<pic:nvPicPr><pic:cNvPr id="%d" name="fig%d.png"/><pic:cNvPicPr/></pic:nvPicPr>'
           '<pic:blipFill><a:blip r:embed="%s"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
           '<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="%d" cy="%d"/></a:xfrm>'
           '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic>'
           '</wp:inline></w:drawing></w:r>') % (W, R, cx, cy, n, n, n, n, rid, cx, cy)
    p = E('w:p', None, ppr('Normal', 'center', before=120, after=0, keep_next=True))
    p.append(etree.fromstring(xml))
    return p


# ---------------------------------------------------------------- math
class M:
    @staticmethod
    def _c(x):
        if isinstance(x, str):
            return [M.r(x)]
        if isinstance(x, (list, tuple)):
            out = []
            for y in x:
                out.extend(M._c(y))
            return out
        return [x]

    @staticmethod
    def r(text, plain=False):
        r = E('m:r')
        if plain:
            r.append(E('m:rPr', None, E('m:sty', {'m:val': 'p'})))
        r.append(E('m:t', text=text))
        return r

    @staticmethod
    def _wrap(tag, x):
        e = E(tag)
        for c in M._c(x):
            e.append(c)
        return e

    @staticmethod
    def sub(b, s):
        return E('m:sSub', None, M._wrap('m:e', b), M._wrap('m:sub', s))

    @staticmethod
    def sup(b, s):
        return E('m:sSup', None, M._wrap('m:e', b), M._wrap('m:sup', s))

    @staticmethod
    def subsup(b, s, p):
        return E('m:sSubSup', None, M._wrap('m:e', b), M._wrap('m:sub', s), M._wrap('m:sup', p))

    @staticmethod
    def frac(n, d):
        return E('m:f', None, M._wrap('m:num', n), M._wrap('m:den', d))

    @staticmethod
    def d(x, beg='(', end=')'):
        return E('m:d', None, E('m:dPr', None, E('m:begChr', {'m:val': beg}), E('m:endChr', {'m:val': end})),
                 M._wrap('m:e', x))

    @staticmethod
    def fn(name, arg):
        return E('m:func', None, E('m:fName', None, M.r(name, plain=True)), M._wrap('m:e', M.d(arg)))

    @staticmethod
    def dot(x):
        return E('m:acc', None, E('m:accPr', None, E('m:chr', {'m:val': '̇'})), M._wrap('m:e', x))

    @staticmethod
    def arr(rows):
        e = E('m:eqArr', None, E('m:eqArrPr', None, E('m:ctrlPr')))
        for row in rows:
            e.append(M._wrap('m:e', row))
        return e

    @staticmethod
    def omath(*parts):
        return M._wrap('m:oMath', list(parts))


def eqpara(omath, label=None):
    """Display equation: centred math, right-aligned '(n)' placeholder {eq:label} resolved at the end."""
    p = E('w:p', None, ppr('NormalWeb', None, tabs=[('center', TEXT_W // 2), ('right', TEXT_W)], before=80, after=80))
    p.append(E('w:r', None, E('w:tab')))
    p.append(omath)
    if label:
        p.append(E('w:r', None, E('w:tab')))
        p.append(run('({eq:%s})' % label, sz=20))
    return p
