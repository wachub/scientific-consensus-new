"""Single-operator reference ledger for legacy SCP v0.1 and profiled v0.2.

This validates the abstract wire objects, not laboratory claims or artifact contents.
The trusted registry and curator attestations are inputs, not a PKI implementation.
"""
from dataclasses import dataclass, field
from collections import defaultdict
import json
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.exceptions import InvalidSignature

from .wire import VERSION, PROFILE_VERSION, HEX64, ProtocolError, require, canonical, digest, event_id, make_event
from .profiles import default_profiles, SYNTHESIS
from .profiles.synthesis import QUESTION

# Ledger policy, not a hook for operator-installed profiles. All historical
# profiles keep their full probability range and original eligibility rules.
BINARY_BALLOTS = {SYNTHESIS.profile_id: QUESTION}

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
    def __init__(self, registry, profiles=None):
        # Copy registry to prevent mutation of caller-owned role/prior maps.
        self.registry = {k: Agent(v.key,v.group,frozenset(v.roles),dict(v.prior_bps)) for k,v in registry.items()}
        require(all(_s(k) for k in self.registry), 'invalid signer ID')
        keys = [v.key.public_bytes_raw() for v in self.registry.values()]
        require(len(keys)==len(set(keys)), 'same key registered more than once')
        self.profiles = profiles if profiles is not None else default_profiles()
        self.claim_versions = {}
        self.claim_profiles = {}
        self.seq = defaultdict(int)
        self.events = {}
        self.claims = {}
        self.forecasts = defaultdict(dict)
        self.closed_ballots = set()
        self.evidence = {}
        self.reviews = {}
        self.resolutions = {}
        self.scores = defaultdict(list)
        self.profile_scores = defaultdict(list)

    def _score_history(self, signer, domain, profile_id=None):
        if profile_id is None:
            return self.scores[signer,domain]
        self.profiles.resolve(profile_id,domain)
        return self.profile_scores[signer,profile_id]

    def reputation(self, signer, domain, profile_id=None):
        prior = self.registry[signer].prior_bps.get(domain,5000)/10000
        scores = self._score_history(signer,domain,profile_id)
        return (4*prior+sum(x['credit'] for x in scores))/(4+len(scores))

    def append(self, event):
        _fields(event,'version signer seq kind payload signature')
        unsigned = {k:v for k,v in event.items() if k!='signature'}
        # Freeze by canonical round-trip, avoiding mutation by caller after verification.
        event = json.loads(canonical(event))
        unsigned = {k:v for k,v in event.items() if k!='signature'}
        version=event['version']
        require(version in (VERSION, PROFILE_VERSION), 'unknown version')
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
            profile_id = None
            if version == PROFILE_VERSION:
                profile_id = p['context'].get('profile')
                profile = self.profiles.resolve(profile_id,p['domain'])
                # Extensions receive a detached copy and cannot mutate signed state.
                profile.validate_claim(json.loads(canonical(p['context'])))
                if profile_id in BINARY_BALLOTS:
                    require(p['predicate'] == BINARY_BALLOTS[profile_id], 'incorrect ballot question')
            # Domain-separate legacy and profiled claim IDs.
            cid=digest(p) if version==VERSION else digest({'version':version,'claim':p})
            require(cid not in self.claims,'claim already exists')
            self.claims[cid]={**p,'author':signer,'event_id':eid}
            self.claim_versions[cid]=version
            self.claim_profiles[cid]=profile_id
            result=cid
        elif kind=='forecast':
            _fields(p,'claim_id p_bps evidence_ids')
            cid=self._claim(p['claim_id'],version)
            require(cid not in self.resolutions,'forecast submitted after resolution')
            require(signer not in self.forecasts.get(cid,{}),'duplicate forecast')
            require(type(p['p_bps']) is int and 0<=p['p_bps']<=10000,'invalid probability')
            if self.claim_profiles[cid] in BINARY_BALLOTS:
                require(p['p_bps'] in (0, 10000), 'vote must be yes or no')
                require(actor.group != self.registry[self.claims[cid]['author']].group,
                        'the proposing group cannot vote on its own proposal')
                require(cid not in self.closed_ballots, 'voting closed when a result was reported')
            require(_strings(p['evidence_ids']), 'invalid evidence list')
            require(all(x in self.evidence and self.evidence[x]['claim_id']==cid for x in p['evidence_ids']), 'missing or unrelated evidence')
            self.forecasts[cid][signer]={**p,'event_id':eid}
            result=eid
        elif kind=='evidence':
            _fields(p,'claim_id kind outcome artifact_sha256 roots observation' if version==PROFILE_VERSION else 'claim_id kind outcome artifact_sha256 roots')
            cid=self._claim(p['claim_id'],version)
            require('evidence' in actor.roles,'not an evidence producer')
            outcomes=('support','oppose','inconclusive') if version==PROFILE_VERSION else ('support','oppose')
            require(p['kind'] in ('empirical','simulation','literature') and p['outcome'] in outcomes,'invalid evidence kind/outcome')
            require(type(p['artifact_sha256']) is str and HEX64.fullmatch(p['artifact_sha256']) is not None,'invalid artifact digest')
            require(_strings(p['roots'],True),'invalid lineage roots')
            if version==PROFILE_VERSION:
                require(p['observation'] is None or type(p['observation']) is dict,'invalid observation')
                profile=self.profiles.resolve(self.claim_profiles[cid],self.claims[cid]['domain'])
                profile.validate_evidence(json.loads(canonical(self.claims[cid]['context'])),
                                          p['kind'],p['outcome'],json.loads(canonical(p['observation'])))
                if self.claim_profiles[cid] in BINARY_BALLOTS and p['kind'] == 'empirical':
                    self._independent_observer(cid, actor.group)
                    # The result becomes public on submission, even if later rejected.
                    if p['outcome'] != 'inconclusive':
                        self.closed_ballots.add(cid)
            self.evidence[eid]={**p,'producer':signer}
            result=eid
        elif kind=='review':
            _fields(p,'evidence_id accept')
            e=self._evidence(p['evidence_id'])
            self._claim(e['claim_id'],version)
            require('curator' in actor.roles and actor.group != self.registry[e['producer']].group,'review not independent/authorized')
            require(p['evidence_id'] not in self.reviews and type(p['accept']) is bool,'duplicate or invalid review')
            if self.claim_profiles[e['claim_id']] in BINARY_BALLOTS and e['kind'] == 'empirical':
                self._independent_observer(e['claim_id'], actor.group)
            self.reviews[p['evidence_id']]={'accept':p['accept'],'reviewer':signer,'event_id':eid}
            result=eid
        else:
            _fields(p,'claim_id outcome evidence_id')
            cid=self._claim(p['claim_id'],version); e=self._evidence(p['evidence_id'])
            require('resolver' in actor.roles and cid not in self.resolutions,'not authorized or already resolved')
            require(type(p['outcome']) is bool,'resolution outcome must be boolean')
            require(e['claim_id']==cid and e['kind']=='empirical' and self.reviews.get(p['evidence_id'],{}).get('accept') is True and e['outcome'] in ('support','oppose') and (e['outcome']=='support')==p['outcome'],'resolution requires matching reviewed empirical evidence')
            # For a Bernoulli true/false outcome, conflicting reviewed observations
            # are conservatively deferred, not settled by a majority vote.
            require(not any(v['claim_id']==cid and v['kind']=='empirical' and self.reviews.get(k,{}).get('accept') is True and v['outcome'] in ('support','oppose') and (v['outcome']=='support')!=p['outcome'] for k,v in self.evidence.items()),'conflicting evidence requires adjudication outside prototype')
            forecasts=self.forecasts.get(cid,{})
            fg={self.registry[a].group for a in forecasts}
            eg=self.registry[e['producer']].group
            cg=self.registry[self.reviews[p['evidence_id']]['reviewer']].group
            require(actor.group!=eg and actor.group not in fg and eg not in fg and cg not in fg,'outcome not independent of forecasters')
            if self.claim_profiles[cid] in BINARY_BALLOTS:
                self._independent_observer(cid, actor.group)
            domain=self.claims[cid]['domain']
            snapshot=self.consensus(cid)
            for a,f in forecasts.items():
                credit=1-(f['p_bps']/10000-int(p['outcome']))**2
                profile_id=self.claim_profiles[cid]
                self._score_history(a,domain,profile_id).append({'forecast_id':f['event_id'],'resolution_id':eid,'prior_reputation':self.reputation(a,domain,profile_id),'credit':credit})
            self.resolutions[cid]={**p,'event_id':eid,'pre_resolution_snapshot':snapshot}
            result=eid
        self.events[eid]=event
        self.seq[signer]=seq
        return result

    def _claim(self,cid,version=None):
        require(type(cid) is str and cid in self.claims,'unknown claim')
        require(version is None or self.claim_versions[cid]==version,'event version must match claim version')
        return cid

    def _independent_observer(self, cid, group):
        require(group != self.registry[self.claims[cid]['author']].group and
                all(group != self.registry[a].group for a in self.forecasts.get(cid, {})),
                'empirical assessment must be independent of the proposer and voters')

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
            ws=[self.reputation(a,domain,self.claim_profiles[cid]) for a,_ in members]
            # Nonzero bounded prior means denominators remain positive for finite histories.
            w=max(ws)
            p=sum(wi*pi for wi,(_,pi) in zip(ws,members))/sum(ws)
            total+=w; weighted+=w*p
        score=weighted/total if total else None
        ballot = self.claim_profiles[cid] in BINARY_BALLOTS
        if ballot and cid in self.resolutions:
            # A result must never improve its own historical vote tally.
            score = self.resolutions[cid]['pre_resolution_snapshot']['score']
        obs=[]
        for eid,e in sorted(self.evidence.items()):
            if e['claim_id']==cid and e['kind']=='empirical' and self.reviews.get(eid,{}).get('accept') is True:
                obs.append((e['outcome'], self._roots(e) | {'group:'+self.registry[e['producer']].group}))
        eg=self._groups(obs)
        supporting=sum('support' in g and 'oppose' not in g for g in eg)
        opposing=sum(any(p=='oppose' for p in g) for g in eg)
        if opposing: status='CONTESTED'
        elif score is None: status='UNASSESSED'
        elif score>=.75 and len(groups)>=2 and supporting>=2: status='REPLICATED_SUPPORT'
        else: status='PROVISIONAL'
        summary={'claim_id':cid,'score':score,'forecast_groups':len(groups),'supporting_empirical_groups':supporting,'opposing_empirical_groups':opposing,'status':status}
        if ballot:
            votes = self.forecasts.get(cid, {})
            yes = sum(v['p_bps'] == 10000 for v in votes.values())
            summary.update(yes_votes=yes, no_votes=len(votes)-yes,
                           voting_open=cid not in self.closed_ballots)
        if self.claim_profiles[cid] is not None:
            summary['inconclusive_empirical_groups']=sum(all(p=='inconclusive' for p in g) for g in eg)
        return summary
