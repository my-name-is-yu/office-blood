#!/usr/bin/env python3
"""Compares the diagrams that `office.tools.diagram_scan.main` works out with the drawings that PowerPoint saved.

    python3 -I tools/check_diagrams.py out/diagram_scan [-v] FILE.pptx...

Shapes are matched by the point of the data model that both name. A shape agrees when its four edges are within 2% of the
frame, and a text size when it is within 10%.
"""
import re
import subprocess
import sys
import zipfile
import xml.etree.ElementTree as ET

A = '{http://schemas.openxmlformats.org/drawingml/2006/main}'
DSP = '{http://schemas.microsoft.com/office/drawing/2008/diagram}'


def shapes(root):
    out = {}
    for sp in root.iter(DSP + 'sp'):
        x = sp.find(f'{DSP}spPr/{A}xfrm')
        if x is None or x.find(A + 'ext') is None:
            continue
        o, e = x.find(A + 'off'), x.find(A + 'ext')
        size = [int(r.get('sz')) for r in sp.iter(A + 'rPr') if r.get('sz')] or [int(r.get('sz')) for r in sp.iter(A + 'defRPr') if r.get('sz')]
        geometry = sp.find(f'{DSP}spPr/{A}prstGeom')
        out[sp.get('modelId')] = ([int(o.get('x')) / 12700, int(o.get('y')) / 12700, int(e.get('cx')) / 12700, int(e.get('cy')) / 12700],
                                  int(x.get('rot') or 0) / 60000 % 360, max(size, default=0) / 100, geometry.get('prst') if geometry is not None else '')
    return out


def main():
    args = sys.argv[1:]
    verbose = '-v' in args
    args = [a for a in args if a != '-v']
    good = total = fonts = texts = 0
    for path in args[1:]:
        run = subprocess.run([args[0], path], capture_output=True, text=True, timeout=60)
        if run.returncode:
            print(path, 'FAILED', run.stderr.strip()[-200:])
            continue
        package = zipfile.ZipFile(path)
        for part in re.split(r'(?m)^=== ', run.stdout)[1:]:
            head, body = part.split('\n', 1)
            name, w, h = head.split()
            w, h = float(w), float(h)
            body = body.split('\n--- ')[0].strip()
            saved = name.replace('/data', '/drawing')
            if saved not in package.namelist() or not body:
                continue
            want, have = shapes(ET.fromstring(package.read(saved))), shapes(ET.fromstring(body))
            if not want:
                continue
            ok = fine = lettered = 0
            for key, (box, turn, size, kind) in want.items():
                got = have.get(key)
                same = got is not None and abs(got[0][0] - box[0]) < .02 * w and abs(got[0][1] - box[1]) < .02 * h \
                    and abs(got[0][0] + got[0][2] - box[0] - box[2]) < .02 * w and abs(got[0][1] + got[0][3] - box[1] - box[3]) < .02 * h
                ok += same
                if size:
                    lettered += 1
                    if got is None or not got[2]:
                        # PowerPoint joins the text of a hidden shape to the shape behind it.
                        near = [g for g in have.values() if g[2] and abs(g[0][0] + g[0][2] / 2 - box[0] - box[2] / 2) < .2 * w and abs(g[0][1] + g[0][3] / 2 - box[1] - box[3] / 2) < .1 * h]
                        if near:
                            got = near[0]
                    fine += got is not None and abs(got[2] - size) <= .1 * size
                if verbose and (not same or (size and got and abs(got[2] - size) > .1 * size)):
                    show = lambda b: ' '.join(f'{v:.0f}' for v in b)
                    print('   ', kind, 'want', show(box), f'{turn:.0f} {size}', 'have', (show(got[0]) + f' {got[1]:.0f} {got[2]} {got[3]}') if got else 'nothing')
            print(f'{path.split("/")[-1]} {name.split("/")[-1]} {w:.0f}x{h:.0f}: shapes {ok}/{len(want)}, extra {len(set(have) - set(want))}, sizes {fine}/{lettered}')
            good += ok; total += len(want); fonts += fine; texts += lettered
    print(f'shapes {good}/{total}, text sizes {fonts}/{texts}')


main()
