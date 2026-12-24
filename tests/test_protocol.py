import unittest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scp.core import Agent, Ledger, ProtocolError, make_event, digest

class TestProtocol(unittest.TestCase):
    def setUp(self):
        names=['A','A2','B','L1','L2','L3','C','R','RC']
        self.keys={n:Ed25519PrivateKey.generate() for n in names}
        roles={'L1':{'evidence'},'L2':{'evidence'},'L3':{'evidence'},'C':{'curator'},'R':{'resolver'},'RC':{'curator'}}
        groups={'A2':'A','RC':'L1'}
        self.l=Ledger({n:Agent(k.public_key(),groups.get(n,n),frozenset(roles.get(n,())),{'d':7000} if n=='A' else {}) for n,k in self.keys.items()})
        self.cid=self.send('A','claim',{'domain':'d','predicate':'measured property exceeds threshold','context':{'threshold':3,'unit':'arbitrary'}})
    def send(self,s,k,p):
        return self.l.append(make_event(self.keys[s],s,self.l.seq.get(s,0)+1,k,p))
    def vote(self,s,p=9000,refs=()):
        return self.send(s,'forecast',{'claim_id':self.cid,'p_bps':p,'evidence_ids':list(refs)})
    def evidence(self,s,root=None,outcome='support',kind='empirical',review=True,artifact=None):
        eid=self.send(s,'evidence',{'claim_id':self.cid,'kind':kind,'outcome':outcome,'artifact_sha256':artifact or digest({'source':s,'root':root,'outcome':outcome}),'roots':[root or s]})
        self.send('C','review',{'evidence_id':eid,'accept':review})
        return eid
    def test_empty_and_forecast(self):
        self.assertIsNone(self.l.consensus(self.cid)['score'])
        self.vote('A'); self.assertEqual(self.l.consensus(self.cid)['status'],'PROVISIONAL')
    def test_duplicate_vote_rejected(self):
        self.vote('A')
        with self.assertRaises(ProtocolError): self.vote('A')
        self.assertEqual(self.l.seq['A'],2)
    def test_tampered_signature(self):
        e=make_event(self.keys['B'],'B',1,'forecast',{'claim_id':self.cid,'p_bps':9000,'evidence_ids':[]})
        e['payload']['p_bps']=10000
        with self.assertRaises(ProtocolError): self.l.append(e)
        self.assertEqual(self.l.seq.get('B',0),0)
    def test_replay(self):
        e=make_event(self.keys['B'],'B',1,'forecast',{'claim_id':self.cid,'p_bps':9000,'evidence_ids':[]})
        self.l.append(e)
        with self.assertRaises(ProtocolError): self.l.append(e)
    def test_same_control_group(self):
        self.vote('A'); self.vote('A2'); self.vote('B',1000)
        self.assertEqual(self.l.consensus(self.cid)['forecast_groups'],2)
        self.assertAlmostEqual(self.l.consensus(self.cid)['score'],(.7*.9+.5*.1)/1.2)
    def test_shared_lineage(self):
        x=self.evidence('L1','same'); y=self.evidence('L2','same')
        self.vote('A',refs=[x]); self.vote('B',refs=[y]); s=self.l.consensus(self.cid)
        self.assertEqual(s['forecast_groups'],1); self.assertEqual(s['supporting_empirical_groups'],1)
    def test_shared_artifact_even_if_root_differs(self):
        h=digest('one raw record'); self.evidence('L1','first',artifact=h); self.evidence('L2','second',artifact=h)
        self.assertEqual(self.l.consensus(self.cid)['supporting_empirical_groups'],1)
    def test_replicated_support(self):
        self.vote('A'); self.vote('B'); self.evidence('L1'); self.evidence('L2')
        self.assertEqual(self.l.consensus(self.cid)['status'],'REPLICATED_SUPPORT')
        self.evidence('L3',outcome='oppose')
        self.assertEqual(self.l.consensus(self.cid)['status'],'CONTESTED')
    def test_simulation_and_rejected_do_not_count(self):
        self.vote('A'); self.vote('B'); self.evidence('L1',kind='simulation'); self.evidence('L2',review=False)
        self.assertEqual(self.l.consensus(self.cid)['supporting_empirical_groups'],0)
    def test_self_group_review_disallowed(self):
        eid=self.send('L1','evidence',{'claim_id':self.cid,'kind':'empirical','outcome':'support','artifact_sha256':digest('x'),'roots':['x']})
        with self.assertRaises(ProtocolError): self.send('RC','review',{'evidence_id':eid,'accept':True})
    def test_independent_resolution_reputation(self):
        self.vote('A',1000); self.vote('B',9900); e=self.evidence('L1')
        self.send('R','resolution',{'claim_id':self.cid,'outcome':True,'evidence_id':e})
        self.assertLess(self.l.reputation('A','d'),.7); self.assertGreater(self.l.reputation('B','d'),.5)
        self.assertEqual(self.l.reputation('B','other'),.5)
        self.assertEqual(len(self.l.scores['B','d']),1)
        with self.assertRaises(ProtocolError): self.send('R','resolution',{'claim_id':self.cid,'outcome':True,'evidence_id':e})
        with self.assertRaises(ProtocolError): self.vote('A2')
    def test_resolution_cannot_use_forecaster_evidence(self):
        self.vote('L1'); e=self.evidence('L1')
        with self.assertRaises(ProtocolError): self.send('R','resolution',{'claim_id':self.cid,'outcome':True,'evidence_id':e})
    def test_conflicting_evidence_blocks_resolution(self):
        self.vote('A'); e=self.evidence('L1'); self.evidence('L2',outcome='oppose')
        with self.assertRaises(ProtocolError): self.send('R','resolution',{'claim_id':self.cid,'outcome':True,'evidence_id':e})
    def test_domain_context_binding(self):
        c=self.send('B','claim',{'domain':'d','predicate':'measured property exceeds threshold','context':{'threshold':4,'unit':'arbitrary'}})
        self.assertNotEqual(c,self.cid)
        e=self.evidence('L1')
        with self.assertRaises(ProtocolError): self.send('B','forecast',{'claim_id':c,'p_bps':9000,'evidence_ids':[e]})
    def test_exact_type_validation(self):
        with self.assertRaises(ProtocolError): self.vote('B',True)
        with self.assertRaises(ProtocolError): self.vote('B',0.9)
    def test_group_transitive_merge(self):
        groups=Ledger._groups([('a',{'x'}),('b',{'y'}),('c',{'x','y'})])
        self.assertEqual(len(groups),1)

if __name__=='__main__': unittest.main()
