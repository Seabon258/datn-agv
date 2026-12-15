#!/usr/bin/env python3
"""Reference verification + IEEE list.

Input : data/crossref/<doi with / -> _>.json  (raw Crossref API answers, fetched 2026-12-09 with
        curl https://api.crossref.org/works/<doi>; doi.org returned 404 for the two DOIs without a record)
Output: results/reference_check.csv, results/references.json (number -> IEEE string, in order of first citation)

Run:   python3 analysis/refs.py      (from paper/)
The 'matches_citing_sentence' judgement was made by reading the Crossref title/abstract against the sentence
of Manuscript v1 that cites the DOI (see column 'citing_context'); it is recorded here, not recomputed.
"""
import csv
import html
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# (doi, citing context in Manuscript v1, verdict, note).  Order = order of first appearance in v1.
CITED = [
    ('10.3390/su18010538', 'AGVs in intralogistics (Intro p1)', 'yes', ''),
    ('10.1016/j.trpro.2023.11.168', 'AGVs in intralogistics (Intro p1)', 'yes', ''),
    ('10.1016/j.procir.2025.08.198', 'AGVs in intralogistics (Intro p1)', 'yes', 'AGV path planning in manufacturing'),
    ('10.1016/j.ejor.2021.01.019', 'AGVs in intralogistics; implementation challenges (Intro p1)', 'yes', ''),
    ('10.1016/j.ejor.2004.09.020', 'implementation challenges of AGV systems (Intro p1)', 'yes', 'survey of AGV design/control'),
    ('10.32604/cmes.2022.021451', 'implementation challenges of AGV systems (Intro p1)', 'yes', 'survey of AGVs in smart warehouses'),
    ('10.3390/app12147112', 'implementation challenges of AGV systems (Intro p1)', 'no',
     'DOI resolves to "Predicting Tensile Strength for Prestressed Reinforced Concrete-Driven Piles" - unrelated'),
    ('10.1016/j.procs.2018.10.222', 'implementation challenges of AGV systems in SMEs (Intro p1)', 'yes',
     'added 2026-12-13 to replace app12147112: requirements of AGVs for SMEs (title; no abstract on Crossref)'),
    ('10.3390/app15052494', 'conventional sensor-based tracking (Intro p2)', 'yes', 'optical navigation methods of AGVs'),
    ('10.7736/JKSPE.020.098', 'conventional sensor-based tracking (Intro p2)', 'partial',
     'AGV platform for a logistics robot; no abstract on Crossref, guidance sensor type not verified'),
    ('10.3390/s22145243', 'vision-based line detection (Intro p2)', 'no',
     'DOI resolves to "CTTGAN: Traffic Data Synthesizing Scheme Based on Conditional GAN" - unrelated'),
    ('10.1109/ACCESS.2022.3171845', 'vision-based line detection (Intro p2)', 'not found',
     'no Crossref record; https://doi.org/ returns 404'),
    ('10.1088/1361-6501/acd1a4', 'vision-based line detection; camera-based approaches give richer spatial information (Intro p2)', 'partial',
     'semantic visual SLAM with camera sensors - supports "camera-based approaches provide richer spatial information", '
     'NOT line detection; kept only for the second sentence'),
    ('10.1016/j.robot.2021.103798', 'vision-based line detection (Intro p2)', 'no',
     'DOI resolves to vision-based manipulation of deformable objects - not AGV line detection'),
    ('10.5772/58218', 'vision-based line detection (Intro p2)', 'yes',
     'added 2026-12-13: vision recognition of guide lines/intersections for a low-cost AGV (abstract matches)'),
    ('10.1016/j.rcim.2019.101856', 'vision-based line detection (Intro p2)', 'yes',
     'added 2026-12-13: vision recognition of AGV guide paths under complex illumination (title; no abstract on Crossref)'),
    ('10.1088/1742-6596/2476/1/012069', 'vision-based line detection (Intro p2)', 'yes',
     'added 2026-12-13: AGV guide-path recognition under uneven illumination (abstract matches)'),
    ('10.3390/biomimetics10070478', 'localization by multi-sensor fusion (Intro p2)', 'yes', 'UWB + odometry + AHRS fusion'),
    ('10.3390/agronomy12081740', 'localization by multi-sensor fusion (Intro p2)', 'yes', 'visual-IMU-wheel odometry fusion'),
    ('10.1109/CSIS-IAC70275.2026.11585010', 'localization by multi-sensor fusion (Intro p2)', 'yes', ''),
    ('10.3390/s19194111', 'de Oliveira et al., USB camera for AGV control (Intro p2)', 'yes', ''),
    ('10.65731/ama/2026-0049', 'Nguyen et al., gamma correction + Otsu + fuzzy control (Intro p2)', 'yes', 'abstract matches'),
    ('10.3390/engproc2025115003', 'EKFs for odometry/IMU fusion (Intro p3)', 'yes', 'EKF pose estimation for Mecanum robots'),
    ('10.1007/s10846-023-01889-4', 'EKFs for odometry/IMU fusion (Intro p3)', 'not found',
     'no Crossref record; https://doi.org/ returns 404'),
    ('10.3390/app12168055', 'EKFs for odometry/IMU fusion (Intro p3)', 'no',
     'DOI resolves to an ESR study of human fingernails - unrelated'),
    ('10.1007/978-3-319-08338-4_25', 'EKFs for odometry/IMU fusion (Intro p3)', 'yes',
     'added 2026-12-13: Moore and Stouch, robot_localization EKF fusing odometry, IMU and other sensors (title)'),
    ('10.1016/j.robot.2024.104866', 'Xu and de Croon, CUAHN-VIO (Intro p3)', 'yes', 'title matches; no abstract on Crossref'),
    ('10.1080/01691864.2025.2497414', 'Li and Du, LiDAR-visual-inertial estimator with iterated ESKF (Intro p3)', 'partial',
     'title/authors match (RL-LVIS); "iterated error-state Kalman filter" not verifiable from Crossref metadata'),
    ('10.3390/s26051653', 'Huang et al., adaptive multi-sensor localization with degradation detection (Intro p3)', 'yes', 'abstract matches'),
    ('10.3390/machines14090975', 'Zhang et al., adaptive KF + measurement validity for target following (Intro p3)', 'yes', 'abstract matches'),
]
# DOIs that are cited with a number in v2 (yes / partial); the others become [[TODO-REF]]
KEEP = {'yes', 'partial'}

ABBR = {  # IEEE journal abbreviations (only for the journals used here)
    'European Journal of Operational Research': 'Eur. J. Oper. Res.',
    'Transportation Research Procedia': 'Transp. Res. Procedia',
    'Procedia CIRP': 'Procedia CIRP',
    'Robotics and Autonomous Systems': 'Robot. Auton. Syst.',
    'Advanced Robotics': 'Adv. Robot.',
    'Measurement Science and Technology': 'Meas. Sci. Technol.',
    'Computer Modeling in Engineering & Sciences': 'Comput. Model. Eng. Sci.',
    'Applied Sciences': 'Appl. Sci.',
    'Journal of the Korean Society for Precision Engineering': 'J. Korean Soc. Precis. Eng.',
    'Procedia Computer Science': 'Procedia Comput. Sci.',
    'Robotics and Computer-Integrated Manufacturing': 'Robot. Comput.-Integr. Manuf.',
    'International Journal of Advanced Robotic Systems': 'Int. J. Adv. Robot. Syst.',
    'Journal of Physics: Conference Series': 'J. Phys.: Conf. Ser.',
}


def load(doi):
    p = os.path.join(ROOT, 'data', 'crossref', doi.replace('/', '_') + '.json')
    try:
        return json.load(open(p))['message']
    except Exception:
        return None


# Crossref metadata with given/family swapped or initials run together (checked against the article pages)
AUTHOR_FIX = {
    '10.5772/58218': ['X. Wu', 'P. Lou', 'J. Yu', 'X. Qian', 'D. Tang'],
    '10.1088/1742-6596/2476/1/012069': ['Z. M. Wang', 'M. Li', 'C. Gao', 'X. M. Jin'],
}


def authors(m):
    out = list(AUTHOR_FIX.get(m.get('DOI', ''), []))
    if out:
        return out[0] if len(out) == 1 else ', '.join(out[:-1]) + (',' if len(out) > 2 else '') + ' and ' + out[-1]
    for a in m.get('author', []):
        given = a.get('given', '')
        ini = ' '.join(p[0] + '.' for p in given.replace('-', ' ').split() if p)
        out.append((ini + ' ' + a.get('family', '')).strip())
    if len(out) > 6:
        return out[0] + ' et al.'
    return out[0] if len(out) == 1 else ', '.join(out[:-1]) + (',' if len(out) > 2 else '') + ' and ' + out[-1]


def ieee(m, doi):
    title = html.unescape(m['title'][0]).replace('&amp;', '&')
    year = (m.get('published-print') or m.get('published') or m.get('issued'))['date-parts'][0][0]
    cont = html.unescape((m.get('container-title') or [''])[0])
    vol, iss, page = m.get('volume'), m.get('issue'), m.get('page')
    if m.get('type') == 'proceedings-article':
        if doi.startswith('10.3390/engproc'):
            # Crossref container = conference name; the DOI prefix "engproc2025115003" is Eng. Proc. vol. 115, no. 1, art. 3
            return '%s, "%s," in %s, Eng. Proc., vol. 115, Art. no. 3, %s, doi: %s.' % (authors(m), title, cont, year, doi)
        return '%s, "%s," in %s, %s, pp. %s, doi: %s.' % (authors(m), title, cont, year, page.replace('-', '–'), doi)
    if m.get('type') == 'book-chapter':
        ct = m.get('container-title') or ['']
        book = ct[-1] if len(ct) > 1 else ct[0]
        series = ' (%s)' % ct[0] if len(ct) > 1 else ''
        return '%s, "%s," in %s%s. Cham, Switzerland: %s, %s, pp. %s, doi: %s.' % (
            authors(m), title, book, series, m.get('publisher', '').replace(' International Publishing', ''),
            year, page.replace('-', '–'), doi)
    j = ABBR.get(cont, cont)
    s = '%s, "%s," %s' % (authors(m), title, j)
    if vol and vol != '0':
        s += ', vol. %s' % vol
    if iss and iss not in ('0',):
        s += ', no. %s' % iss.split('/')[0]
    if page:
        if '-' in page:
            s += ', pp. %s' % page.replace('-', '–')
        elif doi.startswith('10.3390/') or m.get('article-number'):
            s += ', Art. no. %s' % page
        else:
            s += ', p. %s' % page
    elif m.get('article-number'):
        s += ', Art. no. %s' % m['article-number']
    s += ', %s, doi: %s.' % (year, doi)
    return s


def main():
    rows, refs, n = [], {}, 0
    for doi, ctx, verdict, note in CITED:
        m = load(doi)
        num = ''
        if verdict in KEEP and m:
            n += 1
            num = n
            refs[doi] = {'n': n, 'ieee': ieee(m, doi)}
        rows.append({'doi': doi, 'exists_crossref': 'yes' if m else 'no',
                     'title': html.unescape(m['title'][0]) if m else '',
                     'first_author': (m.get('author') or [{}])[0].get('family', '') if m else '',
                     'year': (m.get('published') or m.get('issued'))['date-parts'][0][0] if m else '',
                     'venue': html.unescape((m.get('container-title') or [''])[0]) if m else '',
                     'citing_context': ctx, 'matches_citing_sentence': verdict, 'note': note,
                     'v2_number': num})
    os.makedirs(os.path.join(ROOT, 'results'), exist_ok=True)
    with open(os.path.join(ROOT, 'results', 'reference_check.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    json.dump(refs, open(os.path.join(ROOT, 'results', 'references.json'), 'w'), indent=1, ensure_ascii=False)
    for d, r in refs.items():
        print('[%d] %s' % (r['n'], r['ieee']))
    print('kept %d / %d' % (len(refs), len(CITED)))


if __name__ == '__main__':
    main()
