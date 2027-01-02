"""Fail-closed checks on an independently written electrical contract and EDA observations."""
import hashlib
import json
from collections import Counter
from math import dist, hypot, isfinite


class Difference(ValueError):
    def __init__(self, stage, rule, obj, expected, actual):
        self.fact = dict(stage=stage, rule=rule, object=obj, expected=expected, actual=actual)
        super().__init__(json.dumps(self.fact, ensure_ascii=False))


def check(stage, rule, obj, wanted, got):
    if wanted != got or (isinstance(wanted,bool) != isinstance(got,bool)):
        raise Difference(stage, rule, obj, wanted, got)


def fingerprint(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(',', ':'),
                                     allow_nan=False).encode()).hexdigest()


def prompts(decisions, questions):
    # Only a repeated request about the same settled fact may be omitted.
    return list(dict.fromkeys(q for q in questions if not decisions.get(q, {}).get('adopted')))


def validate(spec):
    layers = spec.get('layers')
    check('01', 'copper-count', 'layers', True, type(layers) is int and layers > 0)
    check('01', 'unresolved', 'requirements', [], prompts(spec['decisions'], spec['pending']))
    check('02', 'layer-propagation', 'plan', layers, spec.get('planLayers'))
    stack = spec['stack']
    ids = {l['id'] for l in stack}
    check('02', 'stack-length', 'stack', layers, len(stack))
    check('02', 'unique-layers', 'stack', layers, len(ids))
    for layer in stack:
        if layer.get('reference') is not None:
            check('02','reference',layer['id'],True,layer['reference'] in ids-{layer['id']})
    nodes = {}
    for ref, part in spec['parts'].items():
        count = spec['catalog'][part['code']][2]
        for i in range(count):
            pin = f'{ref}.{i+1}'
            net = part['pins'][i] if i < len(part['pins']) else None
            check('03','assigned-pin',pin,True,isinstance(net,str) and bool(net.strip()))
            nodes[pin] = net
        check('03','pin-count',ref,count,len(part['pins']))
    direction = spec['directions']
    for rail in spec['rails']:
        net = rail['net']
        check('02','budget',net,True,rail.get('basis') in ('specified','calculated')
              and bool(rail.get('evidence'))
              and (not isinstance(rail['evidence'],str) or bool(rail['evidence'].strip())) and type(rail.get('max_mA')) in (int,float)
              and 0 < rail['max_mA'] < float('inf'))
        pins = [(rail['source'],rail['returnPin']),*rail['loads']]
        check('02','load-present',net,True,bool(rail['loads']))
        check('03','rail-coverage',net,sorted(k for k,v in nodes.items() if v==net),
              sorted(pin for pin,_ in pins))
        for i,(pin,ret) in enumerate(pins):
            check('03','direction',pin,'source' if not i else 'sink',direction.get(pin))
            check('03','supply',pin,net,nodes.get(pin))
            check('03','return',ret,spec['copper'],nodes.get(ret))
    used=set()
    for supply,ret,cap,ground in spec['couplings']:
        check('03','exclusive',cap,False,cap in used)
        used.add(cap)
        check('03','coupling-self',cap,True,(supply,ret)!=(cap,ground))
        check('03','coupled',cap,True,any([supply,ret] in r['loads'] and [cap,ground] in r['loads']
                                        for r in spec['rails']))
    for pin in direction:
        check('03','unknown-interface',pin,True,pin in nodes)
    for pair in spec['pairs']:
        names=[]
        for side in ('positive','negative'):
            src,dst=pair[side]
            check('03','source',src,'in',direction.get(src))
            check('03','destination',dst,'out',direction.get(dst))
            check('03','point-to-point',side,sorted([src,dst]),sorted(k for k,v in nodes.items() if v==nodes[src]))
            names.append(nodes[src])
        check('03','distinct-pair',names,2,len(set(names)))
    return nodes


def endpoints(spec, actual, stage, pads=False):
    nodes = validate(spec)
    expected = Counter()
    for key, net in nodes.items():
        ref, n = key.rsplit('.',1)
        ids = spec['parts'][ref].get('pads',{}).get(n,[n]) if pads else [n]
        if pads:
            check(stage,'pad-identity',key,True,isinstance(ids,(list,tuple)) and bool(ids) and
                  len(set(map(str,ids)))==len(ids) and all(type(p) in (str,int) and str(p).strip() for p in ids))
        for pad in ids:
            expected[(ref+'.'+str(pad),net)] += 1
    found = Counter(actual)
    for k in sorted(expected.keys() | found.keys()):
        check(stage, 'endpoint', k, expected[k], found[k])


def netlist(spec, text, stage='04'):
    data=json.loads(text.lstrip('\ufeff'))
    actual=[]
    for part in data['components'].values():
        ref=part['props']['Designator']
        for pin in part['pinInfoMap'].values():
            actual.append((ref+'.'+str(pin['number']),pin['net']))
    endpoints(spec,actual,stage)


def compare_stack(spec, physical_ids):
    validate(spec)
    check('05','physical-order','stack',[s['id'] for s in spec['stack']],physical_ids)


def via_clear(order, span, position, radius, spacing, obstacles):
    """Circular via against disks in one unit. Input obstacles (layer, xy, radius)."""
    check('06','dimensions','via',True,radius>0 and spacing>=0 and all(isfinite(x) for x in (*position,radius,spacing)))
    lo,hi=sorted(order.index(k) for k in span)
    check('06','span',span,True,lo<hi and len(order)==len(set(order)))
    for layer,xy,r in obstacles:
        check('06','known-layer',layer,True,layer in order and r>=0 and all(isfinite(x) for x in (*xy,r)))
        if layer in order[lo:hi+1] and dist(position,xy)<radius+r+spacing:
            return False
    return True


def verify_bundle(current, manifest, files):
    for key in ('board_hash','stack_hash','revision','copper_thickness','material','process'):
        check('08','declaration',key,True,bool(current.get(key)))
        check('08','revision',key,current[key],manifest.get(key))
    check('08','files','bundle',True,bool(files))
    check('08','file-hashes','bundle',manifest.get('files'),files)


def _trial_costs(row):
    """Flat cost vector with typed counts, endpoint-bound planar and routed lengths."""
    def length(v):
        if type(v) not in (float, int) or not isfinite(v) or v < 0:
            raise ValueError('invalid measured length')
        return v

    def count(v):
        if type(v) is not int or v < 0:
            raise ValueError('invalid feature count')
        return v

    legs = row.get('loops_mil')
    spacing = row.get('spacing_mil')
    pins = row.get('loop_pins')
    if not all(type(m) is dict for m in (legs, spacing, pins)):
        raise ValueError('missing loop evidence; remeasure all trials')
    if legs.keys() != spacing.keys() or legs.keys() != pins.keys():
        raise ValueError('incomplete coupling keys')
    costs = {'length_mil': length(row['length_mil']), 'segments': count(row.get('segments')),
             'vias': count(row['vias'])}
    peak = 0
    for key, pair in legs.items():
        binding = pins[key]
        if (type(key) is not str or not isinstance(binding, (list, tuple)) or len(binding) != 4
                or not all(type(p) is str and p.strip() for p in binding)
                or binding[2] != key or len(set(binding)) != 4):
            raise ValueError('invalid coupling identity')
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError('invalid pair')
        positive, back = map(length, pair)
        gap = length(spacing[key])
        if gap > positive + 1e-6:
            raise ValueError('inconsistent power path')
        peak = max(peak, positive + back)
        for metric, value in (('spacing', gap), ('supply', positive), ('return', back)):
            costs[(tuple(binding), metric)] = value
    if abs(length(row['worst_loop_mil']) - peak) > 1e-6:
        raise ValueError('loop aggregate mismatch')
    return costs


def trial_changes(base, trial):
    """A negative delta is a gain. Counts have no tolerance."""
    a, b = _trial_costs(base), _trial_costs(trial)
    if a.keys() != b.keys():
        raise ValueError('changed coupling identity')
    changes = []
    for key in a:
        delta = b[key] - a[key]
        if abs(delta) <= 1e-6:
            continue
        pins, name = key if isinstance(key, tuple) else ((), key)
        changes.append(dict(pins=list(pins), metric=name, before=a[key], after=b[key],
                            unit='count' if name in ('segments','vias') else 'mil',
                            delta=delta))
    return changes


def choose(rows):
    """Keep the frozen first row unless a fully measured alternative dominates."""
    rows = list(rows)
    if not rows or any(not isinstance(r.get('conditions'), str) or not r['conditions'].strip()
                       for r in rows):
        raise ValueError('missing trial conditions')
    check('05','conditions','trials',1,len({r['conditions'] for r in rows}))
    eligible = []
    for r in rows:
        if r.get('valid') is not True:
            continue
        hard = [r[k] for k in ('critical_open', 'open', 'violations')]
        if any(type(v) is not int or v < 0 for v in hard):
            raise ValueError('invalid hard counts')
        if not any(hard):
            eligible.append(r)
    if not eligible:
        raise ValueError('no clear trial')
    if eligible[0] is not rows[0]:
        raise ValueError('unusable control; resolve hard errors before optimizing')
    base = rows[0]
    if len(eligible) == 1:
        return base
    if not any('loops_mil' in r or 'segments' in r for r in eligible):
        # Older summary-only packets can break a tie by keeping the control only.
        fields = ('worst_loop_mil','vias','length_mil')
        if all(all(type(r[k]) in (int,float) and isfinite(r[k]) and r[k] >= 0
                   and r[k] == base[k] for k in fields) for r in eligible):
            return base
        raise ValueError('summary only; remeasure all trials')
    safe, mixed = [], []
    for index, row in enumerate(eligible[1:], 1):
        changes = trial_changes(base, row)
        gain = any(c['delta'] < 0 for c in changes)
        loss = any(c['delta'] > 0 for c in changes)
        if gain and not loss:
            safe.append(row)
        elif gain and loss:
            mixed.append(dict(trial=row.get('name', index), changes=changes))
    if safe:
        return min(safe, key=lambda r: (r['worst_loop_mil'], r['vias'],
                                        r['length_mil'], r['segments']))
    if mixed:
        raise Difference('05', 'loop-tradeoff', mixed[0]['trial'], 'review protected costs',
                         dict(changes=mixed[0]['changes'], alternatives=mixed[1:]))
    return base


def protected(board, target):
    def objects(key):
        return sorted(fingerprint(x) for x in board[key] if x['Net']!=target)
    return fingerprint([objects('lines'),objects('vias'),board['stack'],board['frames'],board['items']])


def accept_repair(before, after, net):
    check('06','protected-copper',net,protected(before,net),protected(after,net))
    for kind in ('lines','vias'):
        def locked(board):
            return Counter(fingerprint(obj) for obj in board[kind]
                           if obj['Net']==net and obj.get('PrimitiveLock'))
        missing=locked(before)-locked(after)
        check('06','locked-target',(net,kind),[],sorted(missing.elements()))
    check('06','strict-after',net,True,after['clear'])
    check('06','improve',net,True,len(after['air'])<len(before['air']) and not after['air'])
    check('06','complete',net,0,after['detail']['failedItems'])
    if 'totalCount' in after['detail']:
        count=after['detail']['totalCount']
        check('06','detail-count',net,True,type(count) is int and count==0)


def verify_layers(stack, spec):
    physical=[l for l in stack['layers'] if l['kind']=='copper']
    compare_stack(spec,[l['layerId'] for l in physical])
    for l in physical:
        t=l.get('thickness')
        check('05','thickness',l['layerId'],True,type(t) in (float,int) and isfinite(t) and t>0)
    return physical


def via_against_tracks(order, span, position, radius, spacing, tracks):
    """Closest points on foreign straight tracks, including intermediate layers."""
    obstacles=[]
    for t in tracks:
        width=t.get('LineWidth')
        check('06','track-width',t.get('PrimitiveId',t.get('Layer')),True,
              type(width) in (float,int) and isfinite(width) and width>0)
        a=(t['StartX'],t['StartY'])
        b=(t['EndX'],t['EndY'])
        u,v=b[0]-a[0],b[1]-a[1]
        d=u*u+v*v
        scale=0 if d==0 else min(1,max(0,((position[0]-a[0])*u+(position[1]-a[1])*v)/d))
        obstacles.append((t['Layer'],(a[0]+scale*u,a[1]+scale*v),t['LineWidth']/2))
    return via_clear(order,span,position,radius,spacing,obstacles)


def verify_restored(control, reopened, target):
    """Compare the healthy, saved states on both sides of a one-line fault."""
    def target_line(board):
        lines = [line for line in board['lines'] if line['Net'] == target]
        check('06', 'single-line', target, 1, len(lines))
        return {k: v for k, v in lines[0].items() if k != 'PrimitiveId'}

    check('06', 'protected-copper', target, protected(control, target), protected(reopened, target))
    check('06', 'restored-line', target, target_line(control), target_line(reopened))
    for key in ('areas', 'vias'):
        check('06', 'restored-' + key, target, fingerprint(control[key]), fingerprint(reopened[key]))
