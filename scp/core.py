"""Single-operator executable reference ledger for SCP v0.1.

This validates the abstract wire objects, not laboratory claims or artifact contents.
The trusted registry and curator attestations are inputs, not a PKI implementation.
"""
from dataclasses import dataclass, field
from collections import defaultdict
import hashlib
import json
import re
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.exceptions import InvalidSignature

VERSION = 'scp-0.1'
HEX64 = re.compile(r'[0-9a-f]{64}\Z')

class ProtocolError(ValueError):
    pass

def require(condition, message):
    if not condition:
        raise ProtocolError(message)

def _check_json(x):
    if x is None or type(x) in (str, bool, int):
        return
    if type(x) is list:
        for item in x: _check_json(item)
        return
    if type(x) is dict:
        for k, v in x.items():
            require(type(k) is str, 'JSON keys must be strings')
            _check_json(v)
        return
    raise ProtocolError('only JSON integers, strings, booleans, null, lists and objects allowed')

def canonical(x):
    _check_json(x)
    return json.dumps(x, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode('utf-8')

def digest(x):
    return hashlib.sha256(canonical(x)).hexdigest()

def event_id(event):
    return digest(event)

def make_event(private_key, signer, seq, kind, payload):
    obj = dict(version=VERSION, signer=signer, seq=seq, kind=kind, payload=payload)
    return {**obj, 'signature': private_key.sign(canonical(obj)).hex()}

def _fields(p, names):
    require(type(p) is dict and set(p) == set(names.split()), 'invalid payload fields')

def _s(x):
    return type(x) is str and bool(x.strip())

def _strings(x, nonempty=False):
    return type(x) is list and (bool(x) or not nonempty) and all(_s(s) for s in x) and len(x) == len(set(x))

@dataclass(frozen=True)
class Agent:
    key: Ed25519PublicKey
    group: str
    roles: frozenset = frozenset()
    prior_bps: dict = field(default_factory=dict)

    def __post_init__(self):
        require(_s(self.group), 'missing control group')
        require(isinstance(self.key, Ed25519PublicKey), 'invalid key type')
        require(set(self.roles) <= {'evidence','curator','resolver'}, 'unknown role')
        require(all(_s(k) and type(v) is int and 4000 <= v <= 7000 for k,v in self.prior_bps.items()), 'invalid prior')

class Ledger:
    def __init__(self, registry):
        # Copy registry to prevent mutation of caller-owned role/prior maps.
        self.registry = {k: Agent(v.key,v.group,frozenset(v.roles),dict(v.prior_bps)) for k,v in registry.items()}
        require(all(_s(k) for k in self.registry), 'invalid signer ID')
        keys = [v.key.public_bytes_raw() for v in self.registry.values()]
        require(len(keys)==len(set(keys)), 'same key registered more than once')
        self.seq = defaultdict(int)
        self.events = {}
        self.claims = {}
        self.forecasts = defaultdict(dict)
        self.evidence = {}
        self.reviews = {}
        self.resolutions = {}
        self.scores = defaultdict(list)

    def reputation(self, signer, domain):
        prior = self.registry[signer].prior_bps.get(domain,5000)/10000
        scores = self.scores[signer,domain]
        return (4*prior+sum(x['credit'] for x in scores))/(4+len(scores))

    def append(self, event):
        _fields(event,'version signer seq kind payload signature')
        unsigned = {k:v for k,v in event.items() if k!='signature'}
        # Freeze by canonical round-trip, avoiding mutation by caller after verification.
        event = json.loads(canonical(event))
        unsigned = {k:v for k,v in event.items() if k!='signature'}
        require(event['version']==VERSION, 'unknown version')
        signer, seq, kind, p = (event[k] for k in ('signer','seq','kind','payload'))
        require(_s(signer) and signer in self.registry, 'unknown signer')
        require(type(seq) is int and seq==self.seq.get(signer,0)+1, 'replay or out-of-order sequence')
        require(type(kind) is str and kind in {'claim','forecast','evidence','review','resolution'}, 'unknown event kind')
        try:
            sig=bytes.fromhex(event['signature'])
            self.registry[signer].key.verify(sig, canonical(unsigned))
        except (ValueError, TypeError, InvalidSignature) as exc:
            raise ProtocolError('invalid signature') from exc
        # Require lowercase, canonical hex encoding (otherwise malleable event IDs).
        require(event['signature']==sig.hex(), 'noncanonical signature')
        eid=event_id(event)
        actor=self.registry[signer]
        if kind=='claim':
            _fields(p,'domain predicate context')
            require(_s(p['domain']) and _s(p['predicate']) and isinstance(p['context'],dict), 'invalid claim')
            cid=digest(p)
            require(cid not in self.claims,'claim already exists')
            self.claims[cid]={**p,'author':signer,'event_id':eid}
            result=cid
        elif kind=='forecast':
            _fields(p,'claim_id p_bps evidence_ids')
            cid=self._claim(p['claim_id'])
            require(cid not in self.resolutions,'forecast submitted after resolution')
            require(signer not in self.forecasts.get(cid,{}),'duplicate forecast')
            require(type(p['p_bps']) is int and 0<=p['p_bps']<=10000,'invalid probability')
            require(_strings(p['evidence_ids']), 'invalid evidence list')
            require(all(x in self.evidence and self.evidence[x]['claim_id']==cid for x in p['evidence_ids']), 'missing or unrelated evidence')
            self.forecasts[cid][signer]={**p,'event_id':eid}
            result=eid
        elif kind=='evidence':
            _fields(p,'claim_id kind outcome artifact_sha256 roots')
            self._claim(p['claim_id'])
            require('evidence' in actor.roles,'not an evidence producer')
            require(p['kind'] in ('empirical','simulation','literature') and p['outcome'] in ('support','oppose'),'invalid evidence kind/outcome')
            require(type(p['artifact_sha256']) is str and HEX64.fullmatch(p['artifact_sha256']) is not None,'invalid artifact digest')
            require(_strings(p['roots'],True),'invalid lineage roots')
            self.evidence[eid]={**p,'producer':signer}
            result=eid
        elif kind=='review':
            _fields(p,'evidence_id accept')
            e=self._evidence(p['evidence_id'])
            require('curator' in actor.roles and actor.group != self.registry[e['producer']].group,'review not independent/authorized')
            require(p['evidence_id'] not in self.reviews and type(p['accept']) is bool,'duplicate or invalid review')
            self.reviews[p['evidence_id']]={'accept':p['accept'],'reviewer':signer,'event_id':eid}
            result=eid
        else:
            _fields(p,'claim_id outcome evidence_id')
            cid=self._claim(p['claim_id']); e=self._evidence(p['evidence_id'])
            require('resolver' in actor.roles and cid not in self.resolutions,'not authorized or already resolved')
            require(type(p['outcome']) is bool,'resolution outcome must be boolean')
            require(e['claim_id']==cid and e['kind']=='empirical' and self.reviews.get(p['evidence_id'],{}).get('accept') is True and (e['outcome']=='support')==p['outcome'],'resolution requires matching reviewed empirical evidence')
            # For a Bernoulli true/false outcome, conflicting reviewed observations
            # are conservatively deferred, not settled by a majority vote.
            require(not any(v['claim_id']==cid and v['kind']=='empirical' and self.reviews.get(k,{}).get('accept') is True and (v['outcome']=='support')!=p['outcome'] for k,v in self.evidence.items()),'conflicting evidence requires adjudication outside prototype')
            forecasts=self.forecasts.get(cid,{})
            fg={self.registry[a].group for a in forecasts}
            eg=self.registry[e['producer']].group
            cg=self.registry[self.reviews[p['evidence_id']]['reviewer']].group
            require(actor.group!=eg and actor.group not in fg and eg not in fg and cg not in fg,'outcome not independent of forecasters')
            domain=self.claims[cid]['domain']
            snapshot=self.consensus(cid)
            for a,f in forecasts.items():
                credit=1-(f['p_bps']/10000-int(p['outcome']))**2
                self.scores[a,domain].append({'forecast_id':f['event_id'],'resolution_id':eid,'prior_reputation':self.reputation(a,domain),'credit':credit})
            self.resolutions[cid]={**p,'event_id':eid,'pre_resolution_snapshot':snapshot}
            result=eid
        self.events[eid]=event
        self.seq[signer]=seq
        return result

    def _claim(self,cid):
        require(type(cid) is str and cid in self.claims,'unknown claim')
        return cid

    def _evidence(self,eid):
        require(type(eid) is str and eid in self.evidence,'unknown evidence')
        return self.evidence[eid]

    def _roots(self,e):
        return {'root:'+r for r in e['roots']} | {'artifact:'+e['artifact_sha256']}

    @staticmethod
    def _groups(rows):
        """Connected components of rows sharing any lineage/control key."""
        groups=[]
        for value,keys in rows:
            keys=set(keys); members=[value]; rest=[]
            for old_keys,old_members in groups:
                if old_keys & keys:
                    keys|=old_keys; members+=old_members
                else: rest.append((old_keys,old_members))
            # Existing groups have disjoint key sets, so one pass merges all direct hits.
            groups=rest+[(keys,members)]
        return [members for _,members in groups]

    def consensus(self, cid):
        self._claim(cid)
        domain=self.claims[cid]['domain']
        rows=[]
        for a,f in sorted(self.forecasts.get(cid,{}).items()):
            keys={'group:'+self.registry[a].group}
            for eid in f['evidence_ids']:
                e=self.evidence[eid]
                keys |= self._roots(e) | {'group:'+self.registry[e['producer']].group}
            rows.append(((a,f['p_bps']/10000),keys))
        groups=self._groups(rows)
        total=weighted=0.0
        for members in groups:
            ws=[self.reputation(a,domain) for a,_ in members]
            # Nonzero bounded prior means denominators remain positive for finite histories.
            w=max(ws)
            p=sum(wi*pi for wi,(_,pi) in zip(ws,members))/sum(ws)
            total+=w; weighted+=w*p
        score=weighted/total if total else None
        obs=[]
        for eid,e in sorted(self.evidence.items()):
            if e['claim_id']==cid and e['kind']=='empirical' and self.reviews.get(eid,{}).get('accept') is True:
                obs.append((e['outcome'], self._roots(e) | {'group:'+self.registry[e['producer']].group}))
        eg=self._groups(obs)
        supporting=sum(all(p=='support' for p in g) for g in eg)
        opposing=sum(any(p=='oppose' for p in g) for g in eg)
        if opposing: status='CONTESTED'
        elif score is None: status='UNASSESSED'
        elif score>=.75 and len(groups)>=2 and supporting>=2: status='REPLICATED_SUPPORT'
        else: status='PROVISIONAL'
        return {'claim_id':cid,'score':score,'forecast_groups':len(groups),'supporting_empirical_groups':supporting,'opposing_empirical_groups':opposing,'status':status}
