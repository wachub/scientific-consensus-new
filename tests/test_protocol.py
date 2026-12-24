import unittest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from scp.core import Agent, Ledger, ProtocolError, make_event, digest
from scp.wire import canonical, make_enrollment, enrollment_message, verify_signature

class TestProtocol(unittest.TestCase):
    def setUp(self):
        names=['A','A2','B','L1','L2','L3','C','R','RC','CR']
        self.keys={n:Ed25519PrivateKey.generate() for n in names}
        roles={'L1':{'evidence'},'L2':{'evidence'},'L3':{'evidence'},'C':{'curator'},'R':{'resolver'},'RC':{'curator'},'CR':{'resolver'}}
        groups={'A2':'A','RC':'L1','CR':'C'}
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
    def test_wrong_key_wrong_signer_and_sequence(self):
        payload={'claim_id':self.cid,'p_bps':9000,'evidence_ids':[]}
        for key,signer,seq in [(self.keys['A'],'B',1),(self.keys['B'],'B',2),
                               (self.keys['B'],'unknown',1)]:
            with self.assertRaises(ProtocolError):
                self.l.append(make_event(key,signer,seq,'forecast',payload))
        self.assertEqual(self.l.seq.get('B',0),0)
        self.vote('B')

    def test_noncanonical_signature_and_weak_public_key(self):
        e=make_event(self.keys['B'],'B',1,'forecast',{'claim_id':self.cid,'p_bps':9000,'evidence_ids':[]})
        for signature in (e['signature'].upper(), ' '+e['signature'], '00'*63, '00'*65, None, 10):
            with self.subTest(signature=signature), self.assertRaises(ProtocolError):
                self.l.append({**e,'signature':signature})
        # Identity and all-zero encodings are not admissible verification keys.
        for raw in (bytes(32),b'\x01'+bytes(31),bytes([255])*32):
            with self.assertRaises(ProtocolError):
                Agent(Ed25519PublicKey.from_public_bytes(raw),'bad')
        self.vote('B')

    def test_enrollment_proof_binds_fields_and_is_not_an_event(self):
        p=make_enrollment(self.keys['B'],'B','B',['resolver','curator'],{'d':6000})
        registration={k:v for k,v in p.items() if k!='proof'}
        verify_signature(self.keys['B'].public_key(),p['proof'],enrollment_message(registration))
        for changed in ({'signer':'A'},{'control_group':'other'},{'roles':['resolver']},
                        {'prior_bps':{'d':7000}},{'public_key':self.keys['A'].public_key().public_bytes_raw().hex()}):
            with self.subTest(changed=changed), self.assertRaises(ProtocolError):
                verify_signature(self.keys['B'].public_key(),p['proof'],enrollment_message({**registration,**changed}))
        event=make_event(self.keys['B'],'B',1,'forecast',{'claim_id':self.cid,'p_bps':9000,'evidence_ids':[]})
        with self.assertRaises(ProtocolError):
            self.l.append({**event,'signature':p['proof']})
        self.vote('B')

    def test_offline_canonical_bounds(self):
        for data in ({"x":2**63},{"x":"\ud800"}, {"x":True,"y":.5}):
            with self.assertRaises(ProtocolError): canonical(data)
        deep=0
        for _ in range(34): deep=[deep]
        with self.assertRaises(ProtocolError): canonical(deep)

    def test_roles_cannot_be_self_assigned(self):
        payload={'claim_id':self.cid,'kind':'empirical','outcome':'support','artifact_sha256':digest('x'),'roots':['x']}
        with self.assertRaises(ProtocolError): self.send('B','evidence',payload)
        e=self.send('L1','evidence',payload)
        with self.assertRaises(ProtocolError): self.send('B','review',{'evidence_id':e,'accept':True})
        self.send('C','review',{'evidence_id':e,'accept':True})
        with self.assertRaises(ProtocolError): self.send('B','resolution',{'claim_id':self.cid,'outcome':True,'evidence_id':e})
        self.assertEqual(self.l.seq.get('B',0),0)

    def test_disclosed_outcome_cannot_earn_reputation(self):
        self.vote('A',9000)
        # Vote after the first signed report but before its curator review.
        e=self.send('L1','evidence',{'claim_id':self.cid,'kind':'empirical','outcome':'support',
                                     'artifact_sha256':digest('x'),'roots':['x']})
        cutoff=self.l.forecast_cutoffs[self.cid]
        self.assertEqual(cutoff['evidence_id'],e)
        self.assertAlmostEqual(cutoff['consensus']['score'],.9)
        self.vote('B',10000,[e])
        # Even late votes by adjudicators cannot prevent an independent
        # assessment of the original prospective forecasts.
        self.vote('R',10000,[e])
        self.send('C','review',{'evidence_id':e,'accept':True})
        self.send('R','resolution',{'claim_id':self.cid,'outcome':True,'evidence_id':e})
        self.assertEqual(self.l.resolutions[self.cid]['credited_forecasts'],1)
        self.assertEqual(self.l.resolutions[self.cid]['retrospective_forecasts'],2)
        self.assertAlmostEqual(self.l.reputation('A','d'),.758)
        self.assertEqual(self.l.reputation('B','d'),.5)
        self.assertEqual(self.l.reputation('R','d'),.5)
        replay=Ledger(self.l.registry)
        for event in self.l.events.values(): replay.append(event)
        self.assertEqual(replay.forecast_cutoffs,self.l.forecast_cutoffs)
        self.assertEqual(replay.resolutions,self.l.resolutions)
        self.assertEqual(replay.scores,self.l.scores)

    def test_rejected_empirical_report_still_closes_credit(self):
        self.evidence('L1',review=False)
        self.vote('A')
        e=self.evidence('L2')
        self.send('R','resolution',{'claim_id':self.cid,'outcome':True,'evidence_id':e})
        self.assertEqual(self.l.reputation('A','d'),.7)
        self.assertEqual(self.l.resolutions[self.cid]['credited_forecasts'],0)

    def test_curator_and_resolver_must_be_independent(self):
        self.vote('B')
        e=self.evidence('L1')
        with self.assertRaises(ProtocolError):
            self.send('CR','resolution',{'claim_id':self.cid,'outcome':True,'evidence_id':e})
        self.assertEqual(self.l.seq.get('CR',0),0)
        self.send('R','resolution',{'claim_id':self.cid,'outcome':True,'evidence_id':e})

    def test_correct_newcomer_can_surpass_bad_institution(self):
        for i in range(12):
            self.cid=self.send('A','claim',{'domain':'d','predicate':'synthetic','context':{'case':i}})
            self.vote('A',0); self.vote('B',10000)
            e=self.evidence('L1')
            self.send('R','resolution',{'claim_id':self.cid,'outcome':True,'evidence_id':e})
        self.assertAlmostEqual(self.l.reputation('A','d'),2.8/16)
        self.assertAlmostEqual(self.l.reputation('B','d'),14/16)
        self.assertGreater(self.l.reputation('B','d'),self.l.reputation('A','d'))

    def test_group_weight_cap_does_not_amplify_identical_votes(self):
        self.vote('A',10000); self.vote('B',0)
        original=self.l.consensus(self.cid)['score']
        self.vote('A2',10000)
        self.assertAlmostEqual(self.l.consensus(self.cid)['score'],original)
        # A different vote from a member can move the component's mean;
        # the maximum member reputation remains the component's weight.
        self.assertEqual(self.l.consensus(self.cid)['forecast_groups'],2)

    def test_group_transitive_merge(self):
        groups=Ledger._groups([('a',{'x'}),('b',{'y'}),('c',{'x','y'})])
        self.assertEqual(len(groups),1)

if __name__=='__main__': unittest.main()
