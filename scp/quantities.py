"""Exact, dimension-aware quantities for shared scientific models.

No floating point, affine temperature scales, guessed units, or external
registry lookups. Registry definitions are immutable and content-addressed.
"""
from dataclasses import dataclass
from fractions import Fraction
import re
from types import MappingProxyType

from .wire import digest, require

_NUM = re.compile(r"-?(?:0|[1-9][0-9]{0,159})(?:(?:\.[0-9]{1,159})|(?:/[1-9][0-9]{0,159}))?\Z")
_MAX_BITS = 512


def bounded(value: Fraction) -> Fraction:
    require(isinstance(value, Fraction) and value.numerator.bit_length() <= _MAX_BITS
            and value.denominator.bit_length() <= _MAX_BITS, "quantity arithmetic exceeds exact bounds")
    return value


def exact(value: str) -> Fraction:
    """Parse a bounded finite decimal or rational string into an exact value."""
    require(type(value) is str and _NUM.fullmatch(value) is not None,
            "quantity must be a bounded decimal or rational string")
    return bounded(Fraction(value))


def render(value: Fraction) -> str:
    return str(bounded(value))


@dataclass(frozen=True)
class Interval:
    lower: Fraction
    upper: Fraction

    def __post_init__(self):
        bounded(self.lower)
        bounded(self.upper)
        require(self.lower <= self.upper, "interval lower bound exceeds upper bound")

    def add(self, other):
        return Interval(self.lower + other.lower, self.upper + other.upper)

    def subtract(self, other):
        return Interval(self.lower - other.upper, self.upper - other.lower)

    def scale(self, scale):
        require(isinstance(scale, Fraction) and scale > 0, "interval scale must be positive")
        return Interval(self.lower * scale, self.upper * scale)

    @property
    def is_exact(self):
        return self.lower == self.upper

    def as_json(self, unit):
        return {"lower":render(self.lower), "upper":render(self.upper), "unit":unit}


@dataclass(frozen=True)
class Unit:
    symbol: str
    dimension: tuple[tuple[str,int],...]
    scale: Fraction

    def __post_init__(self):
        require(type(self.symbol) is str and 0 < len(self.symbol) <= 64
                and bool(self.symbol.strip()), "invalid unit symbol")
        require(type(self.dimension) is tuple and all(
            type(item) is tuple and len(item)==2 and type(item[0]) is str
            and 0<len(item[0])<=64 and type(item[1]) is int and 0<abs(item[1])<=16
            for item in self.dimension), "invalid dimension")
        require(self.dimension==tuple(sorted(self.dimension))
                and len({name for name,_ in self.dimension})==len(self.dimension),
                "dimension must have unique, sorted base dimensions")
        require(bounded(self.scale)>0, "unit scale must be positive")

    def as_json(self):
        return {"symbol":self.symbol,"dimension":dict(self.dimension),"scale":render(self.scale)}


class UnitRegistry:
    def __init__(self, units):
        entries={}
        for unit in units:
            require(isinstance(unit,Unit) and unit.symbol not in entries, "duplicate or invalid unit")
            entries[unit.symbol]=unit
        self._entries=MappingProxyType(entries)

    def resolve(self, symbol):
        require(type(symbol) is str and symbol in self._entries, "unknown unit")
        return self._entries[symbol]

    def manifest(self):
        return {"version":"scp-units-1","units":[u.as_json() for _,u in sorted(self._entries.items())]}

    @property
    def registry_id(self):
        return digest(self.manifest())

    def extended(self, *units):
        return UnitRegistry((*self._entries.values(),*units))

    def factor(self, source, target):
        a,b=self.resolve(source),self.resolve(target)
        require(a.dimension==b.dimension, "incompatible unit dimensions")
        return bounded(a.scale/b.scale)

    def convert_value(self, value, source, target):
        return bounded(value*self.factor(source,target))

    def convert_interval(self, interval, source, target):
        return interval.scale(self.factor(source,target))

    def quantity(self, payload, target):
        require(type(payload) is dict and set(payload)=={"value","unit"}, "invalid quantity fields")
        return self.convert_value(exact(payload["value"]),payload["unit"],target)

    def interval(self, payload, target):
        require(type(payload) is dict and set(payload)=={"lower","upper","unit"}, "invalid interval fields")
        return self.convert_interval(Interval(exact(payload["lower"]),exact(payload["upper"])),
                                     payload["unit"],target)


def _unit(symbol, scale, **dimension):
    return Unit(symbol,tuple(sorted(dimension.items())),exact(scale))


# Explicit linear units only; absolute/affine temperature conversion is NOT
# approximated by a ratio. "count" and "a.u." are separate model dimensions.
DEFAULT_UNITS=UnitRegistry((
    _unit("1","1"), _unit("count","1",count=1), _unit("a.u.","1",arbitrary=1),
    _unit("m","1",length=1), _unit("cm","0.01",length=1), _unit("mm","0.001",length=1),
    _unit("um","0.000001",length=1), _unit("nm","0.000000001",length=1),
    _unit("kg","1",mass=1), _unit("g","0.001",mass=1), _unit("mg","0.000001",mass=1),
    _unit("ug","0.000000001",mass=1),
    _unit("s","1",time=1), _unit("ms","0.001",time=1), _unit("min","60",time=1), _unit("h","3600",time=1),
    _unit("m3","1",length=3), _unit("L","0.001",length=3), _unit("mL","0.000001",length=3),
    _unit("uL","0.000000001",length=3),
    _unit("K","1",temperature=1), _unit("mol","1",amount=1), _unit("mmol","0.001",amount=1),
    _unit("A","1",current=1), _unit("mA","0.001",current=1),
    _unit("V","1",current=-1,length=2,mass=1,time=-3),
    _unit("mV","0.001",current=-1,length=2,mass=1,time=-3),
    _unit("Hz","1",time=-1), _unit("kHz","1000",time=-1),
    _unit("J","1",length=2,mass=1,time=-2), _unit("N","1",length=1,mass=1,time=-2),
))
