"""Stage handoff checks. All coordinates within an observation use one Cartesian frame."""
import argparse
from collections import Counter
import hashlib
import json
from math import isfinite
from pathlib import Path


def fingerprint(value):
    data = json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def box(row):
    if (len(row) != 4 or any(type(x) not in (int, float) or not isfinite(x) for x in row)
            or row[0] >= row[2] or row[1] >= row[3]):
        raise ValueError("invalid bounds")
    return row


def covers(page, region):
    """Page limits are inclusive, unlike the whitespace inside a zone."""
    return (page[0] <= region[0] and page[1] <= region[1]
            and page[2] >= region[2] and page[3] >= region[3])


def same_value(expected, actual):
    """Compare the full JSON shape without Python's True == 1 coercion."""
    if type(expected) is not type(actual) or expected is None:
        return False
    if isinstance(expected, dict):
        return (expected.keys() == actual.keys()
                and all(same_value(v, actual[k]) for k,v in expected.items()))
    if isinstance(expected, list):
        return len(expected) == len(actual) and all(map(same_value, expected, actual))
    return expected == actual


def valid_layers(order):
    return (isinstance(order, list) and bool(order)
            and all(type(k) is int or (isinstance(k, str) and k.strip()) for k in order)
            and len(set(order)) == len(order))


def nonfinite(value, path=()):
    """Locate non-JSON numbers, including finite decimal tokens that overflow float."""
    if isinstance(value, float) and not isfinite(value):
        return path
    if isinstance(value, (list, dict)):
        items = value.items() if isinstance(value, dict) else enumerate(value)
        for key, child in items:
            found = nonfinite(child, path+(str(key),))
            if found is not None:
                return found
    return None


def invalid_number(path):
    stage = {'plan':'02', 'view':'04'}.get(path[0] if path else None)
    if path[:1] == ('board',) and len(path)>1:
        stage = {'layers':'05', 'locked':'05', 'paths':'06', 'air':'06', 'drc':'06',
                 'marks':'07', 'manifest_changes':'08'}.get(path[1])
    pointer = ''.join('/'+k.replace('~','~0').replace('/','~1') for k in path)
    return dict(status='failed', retry_from=stage,
                issues=[dict(stage=stage, rule='nonfinite', object=pointer, status='failed')])


def inside(a, b):
    return a[0] < b[0] and a[1] < b[1] and a[2] > b[2] and a[3] > b[3]


def overlap(a, b):
    return min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1])


def pack(plan, sizes, usable, gap):
    """Shelf layout in approved flow order. Sizes include leads, titles and margins."""
    left, bottom, right, top = box(usable)
    if not isfinite(gap) or gap <= 0:
        raise ValueError("positive gap required")
    x, row, result = left, 0, []
    for block in plan['blocks']:
        w, h = sizes[block['id']]
        box([0, 0, w, h])
        if x+w > right:
            x, top, row = left, top-row-gap, 0
        if top-h < bottom or x+w > right:
            raise ValueError("increase sheet area or split the page")
        result.append(dict(id=block['id'], title=block['name'], x=x, y=top-h, width=w, height=h))
        x += w+gap
        row = max(row, h)
    return result


def anchors(labels, blockers, usable, gap):
    """Pick the first legal measured label placement, else request local reflow.

    Callers supply only anchors belonging to the same symbol/connected branch.
    Each candidate is (anchor_id, printed_bounds). Most constrained first.
    """
    if gap < 0 or not isfinite(gap):
        raise ValueError('unknown margin')
    occupied=[box(b) for b in blockers]
    result={}
    for label,candidates in sorted(labels.items(),key=lambda pair:len(pair[1])):
        result[label]=None
        for identity,rect in candidates:
            l,b,r,t=box(rect)
            safe=(l-gap,b-gap,r+gap,t+gap)
            if inside(box(usable),safe) and not any(overlap(safe,o) for o in occupied):
                result[label]=identity
                occupied.append(rect)
                break
    return result


def partition(functions, groups):
    """Map functional responsibilities to display zones in planned flow order."""
    expected={b['id']:b for b in functions}
    if not groups or len(expected)!=len(functions):
        raise ValueError('missing or repeated functions')
    assigned=Counter(f for g in groups for f in g['functions'])
    if assigned!=Counter(expected.keys()):
        raise ValueError('each function needs one primary visual assignment')
    out=[]
    for g in groups:
        if not g['functions'] or not g.get('reason','').strip():
            raise ValueError('state why the functions belong together')
        out.append(dict(id=g['id'],name=g['name'],
                        parts=[p for f in g['functions'] for p in expected[f]['parts']]))
    return out


def visual(blocks, view, associations, ports, issue):
    for u in view.get('hidden',[]):
        issue('04','hidden-identity',u)
    usable = view.get('usable')
    if usable is None:
        issue('04', 'usable', 'view.usable', True)
    else:
        box(usable)
    frames = [box(r) for r in view.get('frames', [])]
    if len(frames) > len(blocks):
        issue('04', 'overpartition', len(frames))
    zones = {}
    for b in blocks:
        if len(blocks) == 1 and not frames:
            break
        matches = [(x,y,x,y) for text,x,y in view.get('titles', []) if text == b['name']]
        if len(matches) != 1:
            issue('04', 'title', b['id'])
            continue
        found = [r for r in frames if inside(r, matches[0])]
        if len(found) != 1 or found[0] in zones.values():
            issue('04', 'boundary', b['id'])
        else:
            zones[b['id']] = found[0]
    for i, r in enumerate(frames):
        if usable is not None and not covers(usable, r):
            issue('04', 'frame-edge', i)
        if any(overlap(r, other) for other in frames[:i]):
            issue('04', 'zone-overlap', i)
    members = view.get('units', {})
    if set(members) != {u for b in blocks for u in b['parts']}:
        issue('04', 'inventory', sorted(members))
    for b in blocks:
        for u in b['parts']:
            if u not in members:
                continue
            region = box(members[u])
            parent = b['id']
            alt = associations.get(u, {})
            if (alt.get('reason', '').strip() and alt.get('port') in ports
                    and ports[alt['port']][0] == u and alt.get('zone') in zones):
                parent = alt['zone']
            if (len(blocks)>1 or frames) and (parent not in zones or not inside(zones[parent],region)):
                issue('04', 'membership', u)
            if usable is not None and not inside(usable,region):
                issue('04', 'sheet-edge', u)
    crop = view.get('ink_bounds')
    if crop is None:
        issue('04', 'ink-bounds', 'view.ink_bounds', True)
    else:
        box(crop)
    if view.get('obstacles') is None:
        issue('04', 'obstacles', 'view.obstacles', True)
    ink = view.get('ink', [])
    if not ink:
        issue('04','glyphs','export',True)
    for i,(label,rect) in enumerate(ink):
        box(rect)
        if not isinstance(label, str) or not label.strip():
            issue('04', 'glyphs', i, True)
        if crop is not None and not covers(crop, rect):
            issue('04', 'ink-edge', i)
        for other,target in ink[:i]:
            if overlap(rect,target):
                issue('04','collision',[label,other], True)
        for name,target in view.get('obstacles') or []:
            if overlap(rect,box(target)):
                issue('04','obstruction',[label,name], True)
    for field in ('electrical','visual'):
        if view.get(field) is not True:
            issue('04',field,'reopen',view.get(field) is None)


def audit(plan, view, board, receipt=None):
    issues = []

    def issue(stage, rule, obj, missing=False):
        issues.append(dict(stage=stage,rule=rule,object=obj,
                           status='unverified' if missing else 'failed'))

    version = fingerprint(plan)
    if receipt is not None and receipt != version:
        issue('02','stale','plan')
    blocks, ports = plan['blocks'], plan['ports']
    functions={u:b['id'] for b in blocks for u in b['parts']}
    if 'zones' in plan:
        blocks=partition(blocks,plan['zones'])
    if not blocks or not ports:
        issue('02','empty','plan')
    for field in ('id','name'):
        names=[b[field] for b in blocks]
        if len(set(names)) != len(names) or not all(n.strip() for n in names):
            issue('02','ambiguous',field)
    owner = {}
    for block in blocks:
        if not block['parts']:
            issue('02','empty-block',block['id'])
        for u in block['parts']:
            if u in owner:
                issue('02','ownership',u)
            owner[u]=block['id']
    for pin,(unit,net) in ports.items():
        if not pin or unit not in owner or not net:
            issue('03','port',pin)
    for u in set(owner)-{row[0] for row in ports.values()}:
        issue('03','missing-port',u)
    for key,alt in plan.get('associations',{}).items():
        link=alt.get('port')
        if (key not in owner or not alt.get('reason','').strip() or alt.get('zone') not in [b['id'] for b in blocks]
                or link not in ports or ports[link][0]!=key or not any(link in l['ends'] and
                    any(p in ports and owner.get(ports[p][0])==alt.get('zone') for p in l['ends'] if p!=link)
                    for l in plan['links'])):
            issue('02','association',key)
    visual(blocks,view,plan.get('associations',{}),ports,issue)
    order=plan['layers']
    if not valid_layers(order):
        issue('02','layers','plan.layers')
    elif not valid_layers(board.get('layers')) or not same_value(order,board['layers']):
        issue('05','layers',order,board.get('layers') is None)
    for field,stage,rule in [('locks','05','locked'),('marks','07','mark')]:
        observed=board.get('locked' if field=='locks' else 'marks',{})
        if not isinstance(plan[field],dict):
            issue('02',rule,field)
            continue
        if not isinstance(observed,dict):
            issue(stage,rule,field,observed is None)
            continue
        for key,value in plan[field].items():
            if key not in observed or not same_value(value,observed[key]):
                issue(stage,rule,key,key not in observed)
    hints=[]
    if not plan['links']:
        issue('02','links','missing role inventory',True)
    for link in plan['links']:
        ends,role=link['ends'],link['role']
        if (role not in ('signal','control','supply','bypass','feedback','sense','high_z','return','clock') or len(ends)!=2 or len(set(ends))!=2 or not set(ends)<=ports.keys() or any(ports[k][0] not in owner for k in ends)
                or ports[ends[0]][1]!=ports[ends[1]][1]):
            issue('02','endpoints',ends)
            continue
        units=[ports[k][0] for k in ends]
        hints.append(dict(units=units,role=role,domains=[functions[u] for u in units]))
        paths=[r for r in board.get('paths',[]) if r.get('ends')==ends]
        path=paths[0] if len(paths)==1 else {}
        if path.get('connected') is not True:
            issue('06','path',ends,not paths or (len(paths)==1 and 'connected' not in path))
        if role in ('supply','bypass') or 'back' in link:
            back=link.get('back',[])
            if (len(back)!=2 or len(set(back))!=2 or not set(back)<=ports.keys()
                    or [ports[k][0] for k in back]!=units[::-1]
                    or ports[back[0]][1]!=ports[back[1]][1]
                    or ports[back[0]][1]==ports[ends[0]][1]):
                issue('02','return',ends)
            elif path.get('back')!=back or path.get('return_connected') is not True:
                issue('06','return-evidence',back,
                      path.get('return_connected') is not False and
                      (path.get('back') is None or path.get('return_connected') is None))
        if role=='sense' and path.get('independent') is not True:
            issue('06','branch',ends,'independent' not in path)
        if link.get('limits'):
            for name,limit in link['limits'].items():
                value=path.get(name)
                if (type(limit) not in (int,float) or not isfinite(limit) or limit<0
                        or not link.get('basis','').strip()):
                    issue('02','budget',name)
                elif type(value) not in (int,float) or not isfinite(value) or not 0<=value<=limit:
                    issue('06','limit',[ends,name,value],value is None)
    if board.get('manifest_changes') is None:
        issue('08','manifest','missing',True)
    elif board['manifest_changes']!=[]:
        issue('08','drift',board['manifest_changes'])
    for field,want in [('drc',True),('air',0)]:
        if type(board.get(field))!=type(want) or board[field]!=want:
            issue('06',field,board.get(field),field not in board)
    status='failed' if any(i['status']=='failed' for i in issues) else 'unverified' if issues else 'passed'
    return dict(plan_hash=version,status=status,issues=issues,soft_links=hints,
                retry_from=min((i['stage'] for i in issues),default=None))


def trials(candidates):
    """Pareto set. Each candidate carries its own stage-05/06 audit and cost vector."""
    if not candidates:
        raise ValueError('no trials')
    baseline = candidates[0]
    scope = ('input_hash','rules_hash','budget','engine','targets')
    if any(not baseline.get(k) for k in scope) or not baseline.get('cost'):
        raise ValueError('missing trial control')
    if len({c['id'] for c in candidates})!=len(candidates):
        raise ValueError('duplicate trial')
    viable = {}
    for c in candidates:
        if any(c.get(k)!=baseline[k] for k in scope) or c['cost'].keys()!=baseline['cost'].keys():
            raise ValueError('unequal trial conditions')
        if c.get('eligible') is not True:
            continue
        vector = tuple(c['cost'][key] for key in sorted(baseline['cost']))
        if any(type(x) not in (int,float) or not isfinite(x) or x<0 for x in vector):
            raise ValueError('invalid measurement')
        viable[c['id']] = vector
    return [key for key,vector in viable.items()
            if not any(other!=vector and all(a<=b for a,b in zip(other,vector))
                       for other in viable.values())]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input',type=Path)
    args=parser.parse_args()
    try:
        packet=json.loads(args.input.read_text(encoding='utf-8-sig'))
        template=Path(__file__).resolve().parents[1]/'state.json'
        skill=json.loads(template.read_text(encoding='utf-8-sig'))['skill']
        path=nonfinite(packet)
        if path is not None:
            result=invalid_number(path)
        elif packet.get('skill')!=skill:
            result=dict(status='unverified',retry_from='01',
                        issues=[dict(stage='01',rule='skill-version',object=skill,status='unverified')])
        else:
            result=audit(packet['plan'],packet['view'],packet['board'],packet.get('plan_hash') or 'missing')
        output=json.dumps(result,allow_nan=False)
    except (OSError,ValueError,TypeError,KeyError,IndexError,AttributeError,OverflowError,RecursionError) as error:
        result=dict(status='unverified',retry_from=None,
                    issues=[dict(stage=None,rule='input',object=type(error).__name__,status='unverified')])
        output=json.dumps(result,allow_nan=False)
    print(output)
    return int(result['status']!='passed')


if __name__=='__main__':
    raise SystemExit(main())
