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
            check('03','assigned-pin',pin,True,isinstance(net,str) and bool(net))
            nodes[pin] = net
        check('03','pin-count',ref,count,len(part['pins']))
    direction = spec['directions']
    for rail in spec['rails']:
        net = rail['net']
        check('02','budget',net,True,rail.get('basis') in ('specified','calculated')
              and bool(rail.get('evidence')) and 0 < rail.get('max_mA',0) < float('inf'))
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


def choose(rows):
    valid = [r for r in rows if r['valid'] is True]
    if not valid:
        raise ValueError('No eligible trials')
    check('05','conditions','trials',1,len({r['conditions'] for r in rows}))
    def key(r):
        order=('critical_open','open','violations','worst_loop_mil','vias','length_mil')
        for k in order:
            check('05','metric',k,True,isinstance(r[k],(float,int)) and isfinite(r[k]) and r[k]>=0)
        return tuple(r[k] for k in order)
    return min(valid,key=key)


def protected(board, target):
    def objects(key):
        return sorted(fingerprint(x) for x in board[key] if x['Net']!=target)
    return fingerprint([objects('lines'),objects('vias'),board['stack'],board['frames'],board['items']])


def accept_repair(before, after, net):
    check('06','protected-copper',net,protected(before,net),protected(after,net))
    check('06','strict-after',net,True,after['clear'])
    check('06','improve',net,True,len(after['air'])<len(before['air']) and not after['air'])
    check('06','complete',net,0,after['detail']['failedItems'])


def verify_layers(stack, spec):
    physical=[l for l in stack['layers'] if l['kind']=='copper']
    compare_stack(spec,[l['layerId'] for l in physical])
    for l in physical:
        check('05','thickness',l['layerId'],True,l['thickness']>0)
    return physical


def via_against_tracks(order, span, position, radius, spacing, tracks):
    """Closest points on foreign straight tracks, including intermediate layers."""
    obstacles=[]
    for t in tracks:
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
