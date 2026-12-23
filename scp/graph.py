"""Bounded deterministic dependency graphs for abstract workflows."""
from heapq import heapify, heappop, heappush
import re
from .wire import require

MAX_NODES=256
MAX_EDGES=4096
ID=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}\Z")


def identifier(value):
    require(type(value) is str and ID.fullmatch(value), "invalid graph or resource identifier")
    return value


def topological_order(dependencies):
    require(type(dependencies) is dict and len(dependencies)<=MAX_NODES, "invalid dependency graph size")
    for name in dependencies: identifier(name)
    followers={n:[] for n in dependencies}
    indegree={}
    count=0
    for node,parents in dependencies.items():
        require(type(parents) is list and all(type(p) is str for p in parents)
                and len(set(parents))==len(parents), "invalid or duplicate dependencies")
        require(all(p in dependencies and p!=node for p in parents), "unknown or self dependency")
        count+=len(parents)
        require(count<=MAX_EDGES,"dependency edge limit exceeded")
        indegree[node]=len(parents)
        for p in parents: followers[p].append(node)
    ready=[n for n,d in indegree.items() if d==0]
    heapify(ready)
    result=[]
    while ready:
        n=heappop(ready)
        result.append(n)
        for child in followers[n]:
            indegree[child]-=1
            if indegree[child]==0: heappush(ready,child)
    require(len(result)==len(dependencies), "cyclic dependency graph")
    return result


def validate_schedule(dependencies, order):
    topological_order(dependencies)
    require(type(order) is list and all(type(n) is str for n in order)
            and len(order)==len(dependencies) and set(order)==set(dependencies),
            "schedule must include each step exactly once")
    index={n:i for i,n in enumerate(order)}
    require(all(index[p]<index[n] for n,parents in dependencies.items() for p in parents),
            "schedule violates a dependency")
    return list(order)
