import unittest
from astraeda.scripts import review as rv


def case(left="P", right="Q", shared="beam"):
    plan = dict(blocks=[dict(id="a", name="Drive", parts=[left]),
                        dict(id="b", name="Load", parts=[right])],
                ports={left+".2":[left, shared], right+".a":[right,shared]},
                links=[dict(role="signal", ends=[left+".2",right+".a"])],
                layers=[8,13], locks={left:[2,4]}, marks={right:"orientation"})
    board = dict(manifest_changes=[],layers=[8,13], locked={left:[2,4]}, marks={right:"orientation"},
                 paths=[dict(ends=[left+".2",right+".a"],connected=True)],
                 drc=True, air=0)
    view = dict(usable=[0,0,60,30], ink_bounds=[0,0,60,30], obstacles=[],
                frames=[[0,0,30,30],[33,0,60,30]],
                titles=[["Drive",2,25],["Load",35,25]],
                units={left:[5,4,18,15],right:[39,4,48,15]},
                ink=[[left, [4,16,12,19]],["gain",[6,20,18,23]]],
                visual=True, electrical=True)
    return plan,view,board


class Review(unittest.TestCase):
    def setUp(self):
        self.p,self.v,self.b=case()

    def issues(self):
        return {x['rule'] for x in rv.audit(self.p,self.v,self.b)['issues']}

    def test_rename_invariance(self):
        for args in [(),("Jack_44","Aux.2","renamed domain")]:
            self.assertEqual(rv.audit(*case(*args))['status'],'passed')

    def test_lost_frame(self):
        self.v['frames'].pop()
        self.assertIn('boundary',self.issues())

    def test_lost_title(self):
        self.v['titles'].pop()
        self.assertIn('title',self.issues())

    def test_wrong_member(self):
        self.v['units']['P']=[34,2,38,10]
        self.assertIn('membership',self.issues())

    def test_overlap_parameter(self):
        self.v['ink'].append(['annotation',[16,21,19,23]])
        self.assertIn('collision',self.issues())
        self.assertEqual(rv.audit(self.p,self.v,self.b)['status'],'unverified')
        self.v['visual']=False
        self.assertEqual(rv.audit(self.p,self.v,self.b)['status'],'failed')

    def test_unverified_ink(self):
        self.v['ink']=[]
        self.assertEqual(rv.audit(self.p,self.v,self.b)['status'],'unverified')

    def test_simple_one_zone(self):
        self.p['blocks']=[dict(id='a',name='single',parts=['P','Q'])]
        self.assertIn('overpartition',self.issues())
        self.v.update(frames=[],titles=[])
        self.assertFalse(self.issues())

    def test_cross_link_requires_evidence(self):
        self.v['units']['Q']=[12,2,20,9]
        self.p['associations']={'Q':dict(zone='a',reason='',port='Q.a')}
        self.assertIn('membership',self.issues())
        self.p['associations']['Q']['reason']='physically shared connector'
        self.assertFalse(self.issues())

    def test_ownership_and_hard_lock(self):
        self.p['blocks'][0]['parts'].append('Q')
        self.b['locked']['P']=[4,2]
        self.assertTrue({'ownership','locked'} <= self.issues())

    def test_return_is_not_automatic(self):
        self.p['links'][0]['role']='supply'
        self.assertIn('return',self.issues())
        self.p['ports'].update(r=['Q','back'], s=['P','back'])
        self.p['links'][0]['back']=['r','s']
        self.assertIn('return-evidence',self.issues())
        self.b['paths'][0].update(back=['r','s'],return_connected=False)
        self.assertIn('return-evidence',self.issues())

    def test_missing_feedback_proof(self):
        self.p['links'][0].update(role='sense')
        self.assertIn('branch',self.issues())
        self.b['paths'][0]['independent']=True
        self.assertFalse(self.issues())

    def test_wrong_direction_and_mark(self):
        self.b['paths'][0]['ends'].reverse()
        self.b['marks']['Q']='opposite'
        self.assertTrue({'path','mark'} <= self.issues())

    def test_irrelevant_or_stale_receipt(self):
        self.assertNotEqual(rv.fingerprint(self.p),rv.fingerprint(dict(self.p,layers=[13,8])))
        self.assertIn('stale', {x['rule'] for x in rv.audit(self.p,self.v,self.b,'old')['issues']})

    def test_later_better_cannot_override_failure(self):
        self.b.update(air=1)
        self.v['titles']=[]
        self.assertEqual(rv.audit(self.p,self.v,self.b)['retry_from'],'04')

    def test_box_solver(self):
        dims={'a':[24,16],'b':[26,22]}
        rows=rv.pack(self.p,dims,[0,0,40,50],3)
        self.assertGreater(rows[0]['y'],rows[1]['y'])
        with self.assertRaises(ValueError):
            rv.pack(self.p,dims,[0,0,30,30],3)

    def test_merge_display_preserves_links(self):
        self.p['zones']=[dict(id='z',name='Common',functions=['a','b'],reason='one short chain')]
        self.v.update(frames=[], titles=[])
        result=rv.audit(self.p,self.v,self.b)
        self.assertEqual(result['status'],'passed')
        self.assertEqual(result['soft_links'][0]['domains'],['a','b'])
        self.p['zones'][0]['functions'].pop()
        with self.assertRaises(ValueError):
            self.issues()

    def test_missing_return_observation(self):
        self.p['ports'].update(r=['Q','back'], s=['P','back'])
        self.p['links'][0].update(role='supply',back=['r','s'])
        self.b['paths'][0].update(return_connected=True)
        self.assertEqual(rv.audit(self.p,self.v,self.b)['status'],'unverified')

    def test_local_retry(self):
        choices={'label':[('x',[3,3,7,7]),('y',[8,9,12,18])]}
        self.assertEqual(rv.anchors(choices,[[2,2,6,6]],[0,0,25,25],1)['label'],'y')
        self.assertIsNone(rv.anchors(choices,[[2,2,20,20]],[0,0,25,25],1)['label'])

    def test_simple_functional_merge(self):
        self.p['zones']=[dict(id='merged',name='chain',functions=['a','b'],reason='one direct path')]
        self.assertIn('overpartition',self.issues())
        self.v.update(titles=[],frames=[])
        self.assertFalse(self.issues())

    def test_thermal_and_analog_evidence(self):
        self.p['links'][0].update(role='feedback',limits=dict(span=8),basis='specified')
        self.assertIn('limit',self.issues())
        self.b['paths'][0]['span']=9
        self.assertIn('limit',self.issues())
        self.b['paths'][0]['span']=7
        self.assertFalse(self.issues())

    def test_mask_and_drift(self):
        self.v['obstacles']=[['arrow',[10,16,11,18]]]
        self.v['hidden']=['P']
        self.b['manifest_changes']=['attachment']
        self.assertTrue({'obstruction','hidden-identity','drift'}<=self.issues())

    def test_readback_multiplicity(self):
        from astraeda.scripts.page_evidence import electrical
        rows=[['one','p','line']]; parts=[['one','part']]
        self.assertTrue(electrical(rows,rows,[],[],parts,parts))
        for args in [(rows,rows*2,[],[],parts,parts),(rows,rows,[],rows,parts,parts),
                     (rows,rows,[],[],parts,parts*2)]:
            with self.assertRaises(ValueError):
                electrical(*args)

    def test_trial_tradeoff(self):
        c=dict(input_hash="frozen",rules_hash="strict",budget=10,engine="test",
               targets=["left","right"],eligible=True,id="initial",cost=dict(feed=4,loop=5))
        items=[c,dict(c,id="short",cost=dict(feed=2,loop=7)),dict(c,id="long",cost=dict(feed=4,loop=9)),
               dict(c,id="locked",eligible=False,cost=dict(feed=1,loop=1))]
        self.assertEqual(rv.trials(items),['initial','short'])
        with self.assertRaises(ValueError):
            rv.trials([c,dict(c,id="changed",budget=11)])

    def test_incomplete_or_bad_visual_data(self):
        self.v['visual']=None
        self.assertEqual(rv.audit(self.p,self.v,self.b)['status'],'unverified')
        self.v['ink']=[['oops',[0,0,float('inf'),99]]]
        with self.assertRaises(ValueError):
            self.issues()
