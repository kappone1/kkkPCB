"""Read one local eprj3 schematic page without starting an editor."""
from collections import Counter
import hashlib
import json
from pathlib import Path


def snapshot(path):
    """Decode the live record per type/id, including empty-payload tombstones."""
    objects = {}
    active = False
    count = 0
    decoder = json.JSONDecoder()
    for row in Path(path).read_text(encoding='utf-8-sig').split('\n'):
        if not row.strip():
            continue
        header, value = row.split('||', 1)
        meta = json.loads(header)
        value = value.strip()
        data, end = decoder.raw_decode(value) if value not in ('', '|') else (None, len(value))
        if value[end:] not in ('', '|'):
            raise ValueError('unrecognized source record')
        if meta['type'] == 'DOCHEAD':
            active = data['docType'] == 'SCH_PAGE'
            count += int(active)
        elif active:
            key = meta['type'], meta['id']
            if data is None:
                objects.pop(key, None)
            else:
                objects[key] = data
    if count != 1:
        raise ValueError('need one SCH_PAGE per input')
    return objects


def page_view(path, pins, *, identities=None):
    """Read labels and component extents from source and same-revision getGeometry.

    pins is keyed by component primitive ID. Duplicate designators need explicit
    per-primitive unit IDs. This deliberately does not infer ink or clearance.
    """
    objects = snapshot(path)
    attrs = {}
    for (kind, _), row in objects.items():
        if kind == 'ATTR':
            attrs.setdefault(row['parentId'], []).append(row)
    frames, titles, units, hidden, nc = [], [], {}, [], []
    for (kind, key), row in objects.items():
        if kind == 'RECT' and not row.get('rotation'):
            a,b = sorted([row['dotX1'], row['dotX2']])
            c,d = sorted([row['dotY1'], row['dotY2']])
            frames.append([a,c,b,d])
        if kind == 'TEXT':
            text = row['value'].strip()
            if text:
                prefix, _, tail = text.partition(' ')
                titles.append([tail.strip() if prefix.isdecimal() and tail.strip() else text,
                               row['x'], row['y']])
        if kind != 'COMPONENT':
            continue
        fields = attrs.get(key, [])
        codes = [v for v in fields if v['key']=='Designator' and v.get('value')]
        if not codes:
            continue
        if len(codes)!=1:
            raise ValueError('ambiguous designator')
        unit = (identities or {}).get(key,codes[0]['value'])
        if unit in units:
            raise ValueError('ambiguous drawing unit')
        if not codes[0].get('valueVisible') or not any(
                v['key'] in ('Name','Value') and v.get('valueVisible') for v in fields):
            hidden.append(unit)
        geom = pins[key]
        if not geom:
            raise ValueError('missing pin geometry')
        xs,ys = [row['x']],[row['y']]
        for p in geom:
            if not p['pinId'].startswith(key+'-'):
                raise ValueError('pin from different component')
            b = p['bodyBBox']
            xs.extend([b['minX'], b['maxX'], p['x']])
            ys.extend([b['minY'], b['maxY'], p['y']])
            if any(v['key']=='NO_CONNECT' and v['value']=='yes' for v in attrs.get(p['pinId'],[])):
                nc.append([unit,p['pinNumber']])
        units[unit]=[min(xs),min(ys),max(xs),max(ys)]
    return dict(frames=frames,titles=titles,units=units,hidden=hidden,nc=sorted(nc),
                source_sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest())


def electrical(expected, actual, expected_nc, actual_nc, expected_bom, actual_bom):
    """Keep repetitions. Inputs are normalized lists of tuples, including units."""
    for name, a,b in [('endpoint',expected,actual),('nc',expected_nc,actual_nc),
                      ('bom',expected_bom,actual_bom)]:
        left,right = Counter(map(tuple,a)),Counter(map(tuple,b))
        if name!='nc' and not left:
            raise ValueError('empty '+name)
        if left!=right:
            raise ValueError(f'{name}: missing {list(left-right)[:1]}, extra {list(right-left)[:1]}')
    return True


def changed_files(root, hashes):
    """Verify existing relative manifest entries. Never regenerate the baseline."""
    root=Path(root).resolve(strict=True)
    if not hashes:
        raise ValueError('empty manifest')
    changed=[]
    for name,digest in hashes.items():
        path=(root/name).resolve()
        if not path.is_relative_to(root) or Path(name).is_absolute():
            raise ValueError('external manifest path')
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
            changed.append(name)
    return changed

def pdf_ink(path, page_number=0):
    """Optional PDFium reader. Native PDF points, not schematic units.

    This is a conservative list of text-object rectangles. It cannot certify
    path-only lettering, symbol/ink intersections, or the absence of clipping.
    """
    import pypdfium2 as pdf
    with pdf.PdfDocument(str(path)) as doc:
        page = doc[page_number]
        stream = page.get_textpage()
        result = []
        for obj in page.get_objects(filter=[pdf.raw.FPDF_PAGEOBJ_TEXT]):
            obj.textpage = stream
            text = obj.extract().strip()
            if text:
                result.append([text,list(obj.get_bounds())])
        return result
