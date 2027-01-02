"""Conservative placement on an empty rectangular board. Coordinates in mil."""
import math
from itertools import product


def pads(items):
    return {ref+'.'+str(p['PadNumber']):(p['X'],p['Y']) for ref,c in items.items() for p in c['pads']}


def radius(p):
    kind,w,h,*_ = p['Pad']
    if not all(type(x) in (int,float) and math.isfinite(x) and x>0 for x in (w,h)):
        raise ValueError('invalid pad dimensions')
    if kind=='ELLIPSE' and w==h:
        return w/2
    if kind=='RECT':
        return math.hypot(w,h)/2
    raise ValueError('Unsupported pad '+kind)


def halfsize(c):
    return tuple(max(abs(p[k]-c[k])+radius(p) for p in c['pads'])+20 for k in ('X','Y'))


def locations(spec, items, cluster):
    # Only translates top-side parts. The original orientations are preserved.
    bounds=spec['size']
    fixed=[r for r,p in spec['parts'].items() if 'fixed' in p or items[r]['PrimitiveLock']]
    groups={a[2].split('.')[0]:a for a in spec['couplings']} if cluster else {}
    order=fixed+sorted(set(groups)-set(fixed))+sorted(set(items)-set(fixed)-set(groups))
    grid=list(product(range(50,bounds[0],20), range(-50,-bounds[1],-20)))
    xy=pads(items)
    boxes=[]
    positions={}
    for r in order:
        c=items[r]
        if c['Layer']!=1:
            raise ValueError('Only top side supported in this experiment')
        w,h=halfsize(c)
        origin=(c['X'],c['Y'])
        def allowed(q):
            x,y=q
            return (w+10<=x<=bounds[0]-w-10 and h+10<=-y<=bounds[1]-h-10 and
                    all(abs(x-u)>=w+wx+15 or abs(y-v)>=h+hy+15 for u,v,wx,hy in boxes))
        def score(q):
            if r not in groups:
                return math.dist(q,origin)
            a,b,u,v=groups[r]
            distances=[math.dist(xy[t],(q[0]+xy[k][0]-origin[0],q[1]+xy[k][1]-origin[1]))
                       for t,k in ((a,u),(b,v))]
            return max(distances),sum(distances)
        if r in fixed or c['PrimitiveLock']:
            q=origin
            if not allowed(q):
                raise ValueError('Fixed keepout '+r)
        elif allowed(origin) and r not in groups:
            q=origin
        else:
            q=min(filter(allowed,grid),key=score)
        boxes.append((*q,w,h))
        positions[r]=[*q,c['Rotation']]
    return positions


def escapes(items,size,rules):
    # Straight launch proof only. Enclosing disks are conservative for rectangles.
    cfg=rules['rules']['config']
    if any(net.get('Track')!='default' or net.get('Safe Spacing')!='default'
           for net in rules['nets']):
        raise ValueError('Resolve custom net rules first')
    def default(section):
        sel=[v for v in section.values() if v['isSetDefault']]
        if len(sel)!=1 or sel[0]['unit']!='mm':
            raise ValueError('Unknown units or default')
        return sel[0]
    width=default(cfg['Physics']['Track'])['form']['data']['1']['defaultValue']
    if type(width) not in (int,float) or not math.isfinite(width) or width<=0:
        raise ValueError('invalid track width')
    track=width/0.0254
    table=default(cfg['Spacing']['Safe Spacing'])
    spacing=table['tables']['1']['content']
    def clearance(field):
        a,b=sorted([table['column'].index('Track'),table['row'].index(field)])
        value=spacing[b][a]
        if type(value) not in (int,float) or not math.isfinite(value) or value<0:
            raise ValueError('invalid spacing')
        return value/0.0254
    edge=clearance('Board Outline')+track/2
    allpads=[p for c in items.values() for p in c['pads']]
    result={}
    for p in allpads:
        x,y=p['X'],p['Y']
        reach=radius(p)+track+10
        if not (edge<=x<=size[0]-edge and edge<=-y<=size[1]-edge):
            continue
        for dx,dy in ((1,0),(-1,0),(0,1),(0,-1)):
            if not (edge<=x+dx*reach<=size[0]-edge and edge<=-y-dy*reach<=size[1]-edge):
                continue
            for q in allpads:
                if q is p or (q['Net'] and q['Net']==p['Net']):
                    continue
                u,v=q['X']-x,q['Y']-y
                t=min(reach,max(0,u*dx+v*dy))
                limit=radius(q)+track/2+clearance('TH Pad' if q['Hole'] else 'SMD Pad')
                if math.hypot(u-t*dx,v-t*dy)<limit:
                    break
            else:
                result[p['PrimitiveId']]=[dx,dy]
                break
    return dict(width_mil=track,proved=len(result),total=len(allpads),directions=result)

