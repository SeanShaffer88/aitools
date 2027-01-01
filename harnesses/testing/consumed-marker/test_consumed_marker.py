import hashlib,json,unittest
from unittest.mock import patch
from consumed_marker import compare,Held

def raw(obj): return json.dumps(obj,sort_keys=True,separators=(',',':')).encode()
def sha(b): return hashlib.sha256(b).hexdigest()
def row(b): return {'bytes':len(b),'sha256':sha(b)}
class TestConsumedMarker(unittest.TestCase):
    def setUp(self):
        self.before={'schema':1,'directories':['app'],'files':{'app/ready.marker':row(b'\n'),'app/payload.txt':row(b'demo')}}
        self.after={'schema':1,'directories':['app'],'files':{'app/payload.txt':row(b'demo')}}
        self.expected=raw(self.before)
        self.contract={'schema':1,'transition':'present-to-absent-consumed-marker','expected_roster_sha256':sha(self.expected),
                       'marker':{'path':'app/ready.marker',**row(b'\n')},'source_evidence_sha256':sha(b'synthetic documentation')}
    def check(self, before=None, after=None, contract=None):
        c=raw(self.contract if contract is None else contract); a=raw(self.before if before is None else before); b=raw(self.after if after is None else after)
        return compare(c,sha(c),self.expected,a,sha(a),b,sha(b))
    def test_exact(self):
        x=self.check(); self.assertEqual((x['before_files'],x['after_files'],x['directories'],x['removed_bytes']),(2,1,1,1)); self.assertIs(x['execution_verified'],False); self.assertIs(x['filesystem_verified'],False); self.assertIs(x['source_evidence_verified'],False)
    def test_no_consumption(self):
        with self.assertRaises(Held): self.check(after=self.before)
    def test_pre_missing(self):
        with self.assertRaises(Held): self.check(before=self.after)
    def test_other_file_changed(self):
        self.after['files']['app/payload.txt']=row(b'edit')
        with self.assertRaises(Held): self.check()
    def test_extra_replacing_payload(self):
        self.after['files']={'app/extra.txt':row(b'demo')}
        with self.assertRaises(Held): self.check()
    def test_directory_change(self):
        self.after['directories'].append('other')
        with self.assertRaises(Held): self.check()
    def test_wrong_marker_bytes(self):
        self.contract['marker']['sha256']=sha(b'X')
        with self.assertRaises(Held): self.check()
    def test_multiple_marker_contract(self):
        self.contract['marker']=[self.contract['marker']]
        with self.assertRaises(Held): self.check()
    def test_case_collision(self):
        self.after['files']['app/PAYLOAD.txt']=row(b'demo')
        with self.assertRaises(Held): self.check()
    def test_unsafe_relative(self):
        self.contract['marker']['path']='../ready.marker'
        with self.assertRaises(Held): self.check()
    def test_bad_pin(self):
        c=raw(self.contract); a=raw(self.before); b=raw(self.after)
        with self.assertRaises(Held): compare(c,'0'*64,self.expected,a,sha(a),b,sha(b))
    def test_duplicate_json(self):
        c=raw(self.contract); a=raw(self.before); b=b'{"schema":1,"schema":1,"directories":[],"files":{}}'
        with self.assertRaises(Held): compare(c,sha(c),self.expected,a,sha(a),b,sha(b))
    def test_bool_count(self):
        self.after['files']['app/payload.txt']['bytes']=True
        with self.assertRaises(Held): self.check()
    def matching_transition(self, before, marker, after):
        # Derive synthetic pins for all supplied observations so malformed data
        # does not fail merely because some unrelated hash or baseline differs.
        a=raw(before); b=raw(after); c=raw({'schema':1,
          'transition':'present-to-absent-consumed-marker','expected_roster_sha256':sha(a),
          'marker':marker,'source_evidence_sha256':sha(b'synthetic evidence')})
        return compare(c,sha(c),a,a,sha(a),b,sha(b))
    def singleton(self, path='ready.marker', data=b'\n'):
        return ({'schema':1,'directories':[],'files':{path:row(data)}},
                {'path':path,**row(data)}, {'schema':1,'directories':[],'files':{}})
    def test_single_root_marker_consumed_to_empty_roster(self):
        x=self.matching_transition(*self.singleton()); self.assertEqual((x['before_files'],x['after_files'],x['directories']),(1,0,0))
    def test_device_stem_spaces_even_when_exactly_present(self):
        for path in ('CON .txt','LPT1 .txt','AUX .txt','COM9 .log'):
            with self.subTest(path=path), self.assertRaises(Held): self.matching_transition(*self.singleton(path))
    def test_unsafe_marker_even_when_exactly_present(self):
        for path in ('../ready.marker','/ready.marker','app\\ready.marker','C:ready.marker','ready.marker.'):
            with self.subTest(path=path), self.assertRaises(Held): self.matching_transition(*self.singleton(path))
    def test_collisions_in_both_observations_and_expected(self):
        self.before['files']['app/PAYLOAD.txt']=row(b'demo'); self.after['files']['app/PAYLOAD.txt']=row(b'demo')
        with self.assertRaises(Held): self.matching_transition(self.before,self.contract['marker'],self.after)
    def test_missing_parent_in_every_roster(self):
        self.before['directories']=[]; self.after['directories']=[]
        with self.assertRaises(Held): self.matching_transition(self.before,self.contract['marker'],self.after)
    def test_wrong_case_parent_in_every_roster(self):
        self.before['directories']=['App']; self.after['directories']=['App']
        with self.assertRaises(Held): self.matching_transition(self.before,self.contract['marker'],self.after)
    def test_file_as_parent_in_every_roster(self):
        self.before['directories']=[]; self.after['directories']=[]; self.before['files']['app']=row(b'demo'); self.after['files']['app']=row(b'demo')
        with self.assertRaises(Held): self.matching_transition(self.before,self.contract['marker'],self.after)
    def test_all_pins_match_duplicate_keys(self):
        a=raw(self.before).replace(b'"schema":1',b'"schema":1,"schema":1'); b=raw(self.after); self.contract['expected_roster_sha256']=sha(a); c=raw(self.contract)
        with self.assertRaises(Held): compare(c,sha(c),a,a,sha(a),b,sha(b))
    def test_malformed_rows_with_consistent_observations(self):
        for invalid in (None, [], {'bytes':True,'sha256':sha(b'x')}, {'bytes':-1,'sha256':sha(b'x')}, {'bytes':1,'sha256':sha(b'x'),'extra':True}, {'bytes':1,'sha256':'bad'}, {'bytes':1.0,'sha256':sha(b'x')}):
            with self.subTest(row=invalid):
                self.before['files']['app/payload.txt']=invalid; self.after['files']['app/payload.txt']=invalid
                with self.assertRaises(Held): self.matching_transition(self.before,self.contract['marker'],self.after)
    def test_nonstandard_numbers_with_consistent_observations(self):
        for invalid in (float('nan'),float('inf'),float('-inf')):
            with self.subTest(row=invalid):
                self.before['files']['app/payload.txt']['bytes']=invalid;self.after['files']['app/payload.txt']['bytes']=invalid
                with self.assertRaises(Held): self.matching_transition(self.before,self.contract['marker'],self.after)
    def test_marker_over_cap(self):
        with self.assertRaises(Held): self.matching_transition(*self.singleton(data=b'x'*4097))
    def test_input_cap_even_with_valid_pin(self):
        # Exercise the real bound predicate without creating a 32 MiB fixture.
        with patch('consumed_marker.MAX_JSON',64), self.assertRaises(Held): self.check()
    def test_entry_cap_with_valid_pin(self):
        with patch('consumed_marker.MAX_ENTRIES',2), self.assertRaises(Held): self.check()
if __name__=='__main__': unittest.main()
