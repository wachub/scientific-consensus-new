"""Synthetic example: no real institution, chemical synthesis or data is asserted."""
import json
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from .core import Agent, Ledger, make_event, digest

def main():
    keys={n:Ed25519PrivateKey.generate() for n in ['institution','independent','lab1','lab2','curator','resolver']}
    roles={'lab1':{'evidence'},'lab2':{'evidence'},'curator':{'curator'},'resolver':{'resolver'}}
    ledger=Ledger({n:Agent(k.public_key(),n,frozenset(roles.get(n,())),{'measurement':7000} if n=='institution' else {}) for n,k in keys.items()})
    def send(s,k,p): return ledger.append(make_event(keys[s],s,ledger.seq[s]+1,k,p))
    cid=send('institution','claim',{'domain':'measurement','predicate':'Synthetic measurement exceeds specified benchmark','context':{'unit':'arbitrary','threshold':5,'dataset':'synthetic-example'}})
    for n in ('institution','independent'):
        send(n,'forecast',{'claim_id':cid,'p_bps':9000,'evidence_ids':[]})
    print('Before evidence:',json.dumps(ledger.consensus(cid),indent=2))
    for n in ('lab1','lab2'):
        eid=send(n,'evidence',{'claim_id':cid,'kind':'empirical','outcome':'support','artifact_sha256':digest({'simulated':n}),'roots':['synthetic-root-'+n]})
        send('curator','review',{'evidence_id':eid,'accept':True})
    print('After synthetic independent observations:',json.dumps(ledger.consensus(cid),indent=2))
    before=ledger.reputation('independent','measurement')
    send('resolver','resolution',{'claim_id':cid,'outcome':True,'evidence_id':eid})
    print('Independent agent reputation:',round(before,3),'→',round(ledger.reputation('independent','measurement'),3))

if __name__=='__main__': main()
