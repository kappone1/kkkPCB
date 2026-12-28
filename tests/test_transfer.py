"""Independent regression: two switched measurement paths with shared return."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from astraeda.scripts import review, page_evidence


def instrument():
    plan = dict(blocks=[dict(id='selector', name='Selector', parts=['switch']),
                        dict(id='low', name='Quiet', parts=['probe A']),
                        dict(id='high', name='Fast', parts=['probe B'])],
                ports={'feed':['switch','bias'], 'zero':['switch','common'],
                       'a':['probe A','bias'], 'lo':['probe A','common'],
                       'b':['probe B','bias'], 'hi':['probe B','common'],
                       'input':['switch','tap'], 'out':['probe B','tap']},
                links=[dict(role='supply',ends=['feed','a'],back=['lo','zero']),
                       dict(role='supply',ends=['feed','b'],back=['hi','zero']),
                       dict(role='sense',ends=['out','input'])],
                layers=[7,21,24,12], marks={'socket':'tab out'},locks={'switch':[17,23]})
    sheet = dict(usable=[0,0,54,54], ink_bounds=[0,0,60,60], obstacles=[],
                 units={'switch':[6,5,11,8],'probe A':[35,6,41,12],'probe B':[34,37,41,40]},
                 frames=[[2,2,24,24],[30,2,52,24],[30,30,52,52]],
                 titles=[['Selector',4,20],['Quiet',31,18],['Fast',32,48]],
                 ink=[['sense',[11,12,17,15]],['bias',[11,16,17,18]]],
                 electrical=True,visual=True)
    board=dict(manifest_changes=[],paths=[dict(ends=['feed','a'],back=['lo','zero'],connected=True,return_connected=True),
                      dict(ends=['feed','b'],back=['hi','zero'],connected=True,return_connected=True),
                      dict(ends=['out','input'],connected=True,independent=True)],
               locked={'switch':[17,23]},marks={'socket':'tab out'},layers=[7,21,24,12],drc=True,air=0)
    state = Path(review.__file__).parents[1]/'state.json'
    skill = json.loads(state.read_text(encoding='utf-8-sig'))['skill']
    return dict(skill=skill,plan=plan,board=board,view=sheet,plan_hash=review.fingerprint(plan))



class HandoffCLI(unittest.TestCase):
    def check_packet(self, packet, status='passed', stage=None, rule=None, raw_number=None):
        packet['plan_hash'] = review.fingerprint(packet['plan'])
        text = json.dumps(packet)
        if raw_number:
            self.assertEqual(text.count('"numeric-placeholder"'), 1)
            text = text.replace('"numeric-placeholder"', raw_number)
        with tempfile.TemporaryDirectory() as d:
            file = Path(d)/'packet.json'
            file.write_text(text, encoding='utf8')
            proc = subprocess.run([sys.executable, review.__file__, file],
                                  capture_output=True, text=True)
        self.assertEqual(proc.stderr, '')
        result = json.loads(proc.stdout, parse_constant=self.fail)
        self.assertEqual((proc.returncode, result['status'], result['retry_from']),
                         (int(status!='passed'), status, stage), result)
        if rule:
            self.assertIn(rule, [issue['rule'] for issue in result['issues']])
        return result

    def test_native_page_bounds(self):
        self.check_packet(instrument())
        for index, value in enumerate([-25,-1,55,60]):
            with self.subTest(index=index):
                x = instrument()
                x['view']['frames'][0][index] = value
                self.check_packet(x, 'failed', '04', 'frame-edge')
        x = instrument()
        del x['view']['usable']
        self.check_packet(x, 'unverified', '04', 'usable')

    def test_separate_pdf_crop(self):
        x = instrument()
        x['view'].update(ink_bounds=[200,300,400,500], ink=[['word',[215,320,265,340]]])
        self.check_packet(x)
        x['view']['ink_bounds'][0] = 216
        self.check_packet(x, 'failed', '04', 'ink-edge')
        del x['view']['ink_bounds']
        self.check_packet(x, 'unverified', '04', 'ink-bounds')

    def test_empty_text_is_not_evidence(self):
        for text in ('', '  \t', None, False):
            with self.subTest(label=text):
                x = instrument()
                x['view']['ink'] = [[text,[1,2,3,4]]]
                self.check_packet(x, 'unverified', '04', 'glyphs')

    def test_lock_type_identity(self):
        for wanted, got in [([1,23],[True,23]), ({'xy':[0,23]}, {'xy':[False,23]}),
                            ({'fixed':True},{'fixed':1})]:
            with self.subTest(wanted=wanted):
                x = instrument()
                x['plan']['locks']['switch'] = wanted
                x['board']['locked']['switch'] = got
                self.check_packet(x, 'failed', '05', 'locked')

    def test_stack_identity(self):
        for bad in ('1234', [1,True], [True,7], [3,3], [2.0,7], ['top',' '], [], {'top':1}):
            with self.subTest(layers=bad):
                x = instrument()
                x['plan']['layers'] = x['board']['layers'] = bad
                self.check_packet(x,'failed','02','layers')
        x = instrument()
        x['plan']['layers'] = [1,7]
        x['board']['layers'] = [True,7]
        self.check_packet(x,'failed','05','layers')
        for good in ([1,11,17,22,28,35,46,2], ['top','ref','power','bottom']):
            x = instrument()
            x['plan']['layers'] = x['board']['layers'] = good
            self.check_packet(x)

    def test_numeric_overflow_has_location(self):
        for token in ('1e999','-1e999','NaN','Infinity','-Infinity'):
            with self.subTest(token=token):
                x = instrument()
                x['plan']['links'][0].update(limits={'length':20},basis='test')
                x['board']['paths'][0]['length']='numeric-placeholder'
                out = self.check_packet(x, 'failed', '06', 'nonfinite', token)
                self.assertEqual(out['issues'][0]['object'], '/board/paths/0/length')


class Transfer(unittest.TestCase):
    def test_different_topology(self):
        packet=instrument()
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'review.json'
            def run(x):
                f.write_text(json.dumps(x),encoding='utf8')
                p=subprocess.run([sys.executable,review.__file__,f],capture_output=True,text=True)
                return p.returncode,json.loads(p.stdout)
            code,result=run(packet)
            self.assertEqual((code,result['status']),(0,'passed'))
            for invalid,rule in [(dict(packet,skill='older'),'skill-version'),
                                 (dict(packet,board=None),'input')]:
                code,result=run(invalid)
                self.assertEqual((code,result['status'],result['issues'][0]['rule']),
                                 (1,'unverified',rule))
            for key,stage in [('manifest_changes','08'),('paths','06')]:
                x=copy.deepcopy(packet)
                del x['board'][key]
                code,result=run(x)
                self.assertEqual((code,result['retry_from'],result['status']),(1,stage,'unverified'))
            for field,change,stage in [
                ('view',dict(titles=[]),'04'), ('view',dict(visual=None),'04'),
                ('board',dict(layers=[7,12]),'05'),('board',dict(marks={}), '07'),
                ('board',dict(manifest_changes=['drawing']),'08')]:
                x=copy.deepcopy(packet)
                x[field].update(change)
                code,result=run(x)
                self.assertEqual((code,result['retry_from']),(1,stage))
            for k in ('return_connected','independent'):
                x=copy.deepcopy(packet)
                x['board']['paths'][0 if k=='return_connected' else -1][k]=False
                code,result=run(x)
                self.assertEqual((code,result['retry_from']),(1,'06'))

    def test_history_and_attachment(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'local.esch2'
            f.write_text('{"type":"DOCHEAD"}||{"docType":"SCH_PAGE"}|\n'
                         '{"type":"TEXT","id":"a"}||{"value":"removed"}|\n'
                         '{"type":"TEXT","id":"a"}|||\n',encoding='utf8')
            self.assertEqual(page_evidence.snapshot(f),{})
            self.assertEqual(page_evidence.changed_files(d,{f.name:'wrong'}),[f.name])
            with self.assertRaises(ValueError):
                page_evidence.changed_files(d,{'../other':'wrong'})
