"""Independent centerline audit for simple boards. No inference from copper names alone."""
from collections import defaultdict
from heapq import heappush, heappop
from math import dist, ulp
if __package__:
    from . import engineering as e
else:
    import engineering as e


def _crossings(spans):
    """Interior intersections on one copper layer and net. No endpoint snapping."""
    from fractions import Fraction

    def side(a,b,c):
        return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])

    boxes=[]
    for i,(a,b) in enumerate(spans):
        left,right=sorted((a[1],b[1]))
        low,high=sorted((a[2],b[2]))
        boxes.append((left,right,low,high,i))
    cuts=defaultdict(set)
    exact={}
    def coords(p):
        if p not in exact:
            exact[p]=(Fraction(p[1]),Fraction(p[2]))
        return exact[p]

    active=[]
    for left,right,low,high,i in sorted(boxes):
        u,v=spans[i]
        active=[box for box in active if box[0]>=left]
        for _,bottom,top,j in active:
            if high<bottom or low>top:
                continue
            r,s=spans[j]
            if u in (r,s) or v in (r,s):
                continue
            # Test strict straddling with the exact supplied binary values.
            a,b,c,d=map(coords,(u,v,r,s))
            if side(a,b,c)*side(a,b,d)>=0:
                continue
            first,last=side(c,d,a),side(c,d,b)
            if first*last>=0:
                continue
            t=first/(first-last)
            p=(u[0],float(a[0]+t*(b[0]-a[0])),float(a[1]+t*(b[1]-a[1])))
            cuts[i].add(p)
            cuts[j].add(p)
        active.append((right,low,high,i))
    return cuts


def route_metrics(spec, board):
    nodes=e.validate(spec)
    stack=board['stack']
    e.check('06','units','stack','mil',stack['unit'])
    copper=[x for x in stack['layers'] if x['kind']=='copper']
    ids=[x['layerId'] for x in copper]
    e.compare_stack(spec,ids)
    allowed=[x['id'] for x in spec['stack'] if x['use']=='route']
    from math import isfinite
    z={}
    depth=0
    gaps=[]
    insulated=False
    for row in stack['layers']:
        if row['kind'] not in ('dielectric','copper'):
            continue
        t=row.get('thickness')
        e.check('06','thickness',row.get('layerId',row['kind']),True,
                type(t) in (int,float) and isfinite(t) and t>0)
        if row['kind']=='copper':
            if z and not insulated:
                gaps.append((previous,row['layerId']))
            previous=row['layerId']
            z[previous]=depth+t/2
            insulated=False
        else:
            insulated=True
        depth+=t
        e.check('06','stack-depth','cumulative',True,isfinite(depth))
    graph=defaultdict(list)
    by_net=defaultdict(set)
    ports={}
    def point(net,layer,x,y):
        v=(layer,x,y)
        by_net[net].add(v)
        return v
    def connect(net,u,v):
        length=dist((*u[1:],z[u[0]]),(*v[1:],z[v[0]]))
        graph[net,u].append((length,v))
        graph[net,v].append((length,u))
    def vertical(item):
        e.check('06','stack-depth','missing dielectric between copper IDs',[],gaps)
        v=[point(item['Net'],l,item['X'],item['Y']) for l in ids]
        for i,j in zip(v,v[1:]):
            connect(item['Net'],i,j)
        return v[0]
    pads=[]
    for ref,c in board['items'].items():
        for p in c['pads']:
            name=ref+'.'+str(p['PadNumber'])
            pads.append((name,p['Net']))
            e.check('06','unique-pad-supported',name,False,name in ports)
            if p['Layer']==12:
                e.check('06','plated',name,True,p['Metallization'])
                ports[name]=vertical(p)
            else:
                ports[name]=point(p['Net'],p['Layer'],p['X'],p['Y'])
    e.endpoints(spec,pads,'06',True)
    for via in board['vias']:
        e.check('06','through-via',via['PrimitiveId'],0,via['ViaType'])
        vertical(via)
    runs=defaultdict(list)
    total=0
    for line in board['lines']:
        net,l=line['Net'],line['Layer']
        e.check('06','layer-permission',(net,line['PrimitiveId']),True,l in allowed)
        e.check('06','finite-width',line['PrimitiveId'],True,line['LineWidth']>0)
        u=point(net,l,line['StartX'],line['StartY'])
        v=point(net,l,line['EndX'],line['EndY'])
        total+=dist(u,v)
        runs[net,l].append((u,v))

    # Cut the measurement graph only. Keep raw segment counts and length.
    for (net,layer),spans in runs.items():
        points=[p for p in by_net[net] if p[0]==layer]
        cuts=_crossings(spans)
        for i,(u,v) in enumerate(spans):
            middle=[]
            dx,dy=v[1]-u[1],v[2]-u[2]
            size=dx*dx+dy*dy
            scale=max(abs(x) for x in (*u[1:],*v[1:]))
            fuzz=8*ulp(scale)*dist(u,v)
            for p in points:
                if p==u or p==v:
                    continue
                x,y=p[1]-u[1],p[2]-u[2]
                along=x*dx+y*dy
                if 0<along<size and abs(x*dy-y*dx)<=fuzz:
                    middle.append((along,p))
            # Virtual nodes belong only to their participating spans, never
            # to the endpoint rounding pass below.
            for p in cuts.get(i,()):
                along=(p[1]-u[1])*dx+(p[2]-u[2])*dy
                middle.append((along,p))
            last=u
            for _,p in sorted(set(middle)):
                connect(net,last,p)
                last=p
            connect(net,last,v)
    # EDA rounds native pad coordinates to 0.1 mil. Only bridge sub-resolution
    # endpoints on the same layer, far below the smallest observed track width.
    for net,points in by_net.items():
        for u in points:
            for v in points:
                if u<v and u[0]==v[0] and dist(u,v)<=0.11:
                    connect(net,u,v)

    def length(a,b):
        net=nodes[a]
        e.check('06','path-net',b,net,nodes[b])
        q=[(0,ports[a])]
        seen=set()
        while q:
            cost,u=heappop(q)
            if u in seen:
                continue
            if u==ports[b]:
                return cost
            seen.add(u)
            for d,v in graph[net,u]:
                if v not in seen:
                    heappush(q,(cost+d,v))
        raise e.Difference('06','trace-path',a+' -> '+b,net,'not proven')

    paths={}
    for net in set(nodes.values()):
        pins=[pin for pin in nodes if nodes[pin]==net]
        for dst in pins[1:]:
            paths[pins[0]+' -> '+dst]=length(pins[0],dst)
    rails={}
    for rail in spec['rails']:
        for supply,ret in rail['loads']:
            rails[supply]=[length(rail['source'],supply),length(ret,rail['returnPin'])]
    loops={u:[length(a,u),length(v,b)] for a,b,u,v in spec['couplings']}
    pairs=[]
    for pair in spec['pairs']:
        a,b=[length(*pair[k]) for k in ['positive','negative']]
        delta=abs(a-b)*.0254
        e.check('06','length-delta-mm',pair['positive'],True,delta<=pair['max_delta_mm'])
        pairs.append(dict(positive_mil=a,negative_mil=b,delta_mm=delta))
    bindings = {}
    spacing = {}
    for supply, ret, cap, ground in spec['couplings']:
        if cap in bindings:
            raise ValueError('ambiguous coupling')
        bindings[cap] = [supply, ret, cap, ground]
        spacing[cap] = dist(ports[supply][1:], ports[cap][1:])
    return dict(segments=len(board['lines']), spacing_mil=spacing, loop_pins=bindings,
                paths_mil=paths,supply_return_mil=rails,loops_mil=loops,pairs=pairs,
                worst_loop_mil=max((sum(x) for x in loops.values()),default=0),
                length_mil=total,vias=len(board['vias']))


def _foreign_contacts(lines):
    """Closed straight segments only. Compare exact input coordinates per layer."""
    from fractions import Fraction
    from math import isfinite

    def side(a,b,c):
        return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])

    layers=defaultdict(list)
    exact={}
    def ends(i):
        if i not in exact:
            row=lines[i]
            exact[i]=tuple((Fraction(row[k+'X']),Fraction(row[k+'Y']))
                           for k in ('Start','End'))
        return exact[i]

    for i,row in enumerate(lines):
        coords=[row[k] for k in ('StartX','EndX','StartY','EndY')]
        e.check('06','finite-coordinate',row['PrimitiveId'],True,
                all(type(t) in (float,int) and isfinite(t) for t in coords))
        left,right=sorted(coords[:2])
        low,high=sorted(coords[2:])
        layers[row['Layer']].append((left,right,low,high,i))

    for layer,boxes in layers.items():
        active=[]
        for left,right,low,high,i in sorted(boxes):
            row=lines[i]
            active=[item for item in active if item[0]>=left]
            for _,bottom,top,j in active:
                other=lines[j]
                if top<low or high<bottom or row['Net']==other['Net']:
                    continue
                # Inclusive boxes already overlap on both axes, including
                # collinear spans and zero-length point contacts.
                a,b=ends(i)
                c,d=ends(j)
                if side(a,b,c)*side(a,b,d)<=0 and side(c,d,a)*side(c,d,b)<=0:
                    obj=dict(layer=layer,lines=[[x['PrimitiveId'],x['Net']]
                                                for x in (other,row)])
                    raise e.Difference('06','foreign-contact',obj,'separate','contact')
            active.append((right,low,high,i))


def audit(spec, board):
    e.check('06','native','strict',True,board['clear'])
    e.check('06','detail','failed',0,board['detail']['failedItems'])
    e.check('06','detail','count',0,board['detail']['totalCount'])
    e.check('06','ratlines','all',[],board['air'])
    frames={f['PrimitiveId']:f for f in board['frames']}
    e.check('06','pour-layers','board',sorted(spec['pours']),sorted(f['Layer'] for f in frames.values()))
    for key,f in frames.items():
        e.check('06','plane-domain',key,spec['copper'],f['Net'])
        e.check('06','plane-filled',key,True,any(x['fill'] and x['path'] for a in board['areas']
                if a['PourPrimitiveId']==key and a['Layer']==f['Layer'] for x in a['fills']))
    _foreign_contacts(board['lines'])
    return route_metrics(spec,board)

