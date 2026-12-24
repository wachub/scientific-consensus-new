import unittest
from copy import deepcopy
from fractions import Fraction

from scp.wire import ProtocolError
from scp.quantities import DEFAULT_UNITS, Unit, UnitRegistry, Interval, exact
from scp.graph import topological_order, validate_schedule
from scp.plans import verify_plan, PlanViolation
from scp.plan_examples import synthetic_plan, interval, quantity


class QuantitiesTests(unittest.TestCase):
    def test_exact_decimal_fraction_conversion(self):
        q=DEFAULT_UNITS
        self.assertEqual(q.convert_value(exact("1000"),"mg","g"),Fraction(1))
        self.assertEqual(q.convert_value(exact("1"),"s","min"),Fraction(1,60))
        self.assertEqual(q.convert_value(exact("1"),"L","m3"),Fraction(1,1000))
        self.assertEqual(q.convert_value(exact("0.1"),"V","mV"),Fraction(100))
        self.assertEqual(q.convert_interval(Interval(exact("1"),exact("2")),"cm","mm").as_json("mm"),
                         {"lower":"10","upper":"20","unit":"mm"})

    def test_incompatible_unknown_and_affine_units(self):
        for a,b in [("g","L"),("count","1"),("K","degC"),("a.u.","V"),("invalid","m")]:
            with self.subTest(a=a,b=b),self.assertRaises(ProtocolError): DEFAULT_UNITS.factor(a,b)

    def test_registry_id_and_extension_immutable(self):
        q=DEFAULT_UNITS
        extension=q.extended(Unit("custom",(("length",1),),exact("1/7")))
        self.assertNotEqual(q.registry_id,extension.registry_id)
        self.assertEqual(extension.convert_value(exact("7"),"custom","m"),exact("1"))
        with self.assertRaises(ProtocolError):q.resolve("custom")
        with self.assertRaises(ProtocolError):q.extended(q.resolve("g"))
        with self.assertRaises(ProtocolError):Unit("bad",(("mass",2),("mass",1)),exact("1"))
        self.assertEqual(UnitRegistry([q.resolve("m"),q.resolve("cm")]).registry_id,
                         UnitRegistry([q.resolve("cm"),q.resolve("m")]).registry_id)

    def test_exact_bounds_and_interval_arithmetic(self):
        for value in (True,1,1.0,"NaN","1e5","1/0","00","1"*160):
            with self.subTest(value=value),self.assertRaises(ProtocolError):exact(value)
        with self.assertRaises(ProtocolError):Interval(exact("2"),exact("1"))
        a=Interval(exact("6"),exact("8")); b=Interval(exact("1"),exact("3"))
        self.assertEqual(a.subtract(b),Interval(exact("3"),exact("7")))
        self.assertEqual(a.add(b),Interval(exact("7"),exact("11")))


class GraphTests(unittest.TestCase):
    def test_deterministic_order_and_explicit_witness(self):
        dag={"c":["a","b"],"b":[],"a":[]}
        self.assertEqual(topological_order(dag),["a","b","c"])
        self.assertEqual(validate_schedule(dag,["b","a","c"]),["b","a","c"])
        for order in (["c","a","b"],["a","a","c"],["a","b"],["a","b","c","d"]):
            with self.assertRaises(ProtocolError):validate_schedule(dag,order)

    def test_invalid_dags(self):
        for dag in ({"a":["a"]},{"a":["b"]},{"a":[],"b":["a","a"]},{"a":["b"],"b":["a"]}):
            with self.subTest(dag=dag),self.assertRaises(ProtocolError):topological_order(dag)


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.plan=synthetic_plan()

    def check_violation(self, code):
        with self.assertRaises(PlanViolation) as c: verify_plan(self.plan)
        self.assertEqual(c.exception.code,code)

    def test_valid_plan_deterministic_and_immutable(self):
        input_copy=deepcopy(self.plan)
        checked=verify_plan(self.plan)
        self.assertEqual(checked,verify_plan(self.plan))
        self.assertEqual(input_copy,self.plan)
        self.assertEqual(checked["status"],"CONDITIONAL_VALID")
        self.assertEqual(checked["physical_feasibility"],"NOT_VERIFIED")
        self.assertEqual(checked["final_state"]["stock"],interval("2","4"))
        self.assertEqual(checked["final_state"]["output"],interval("3","3"))
        self.assertEqual(checked["final_facts"],{"checked":True,"finished":True})

    def test_unknown_is_not_zero_or_false(self):
        self.plan["resources"]["stock"]["initial"]=None
        self.check_violation("UNKNOWN_RESOURCE")
        self.plan=synthetic_plan()
        self.plan["steps"][0]["set_facts"]={}
        self.check_violation("FACT_PRECONDITION_UNPROVED")

    def test_unused_unknown_preserved(self):
        self.plan["resources"]["unobserved"]={"unit":"count","initial":None,"capacity":None}
        self.assertIsNone(verify_plan(self.plan)["final_state"]["unobserved"])

    def test_no_self_funding_or_double_spending(self):
        self.plan["resources"]["stock"]["initial"]=interval("3","8")
        self.check_violation("PRECONDITION_UNPROVED")
        self.plan["steps"][1]["requires"]={}
        self.check_violation("INSUFFICIENT_RESOURCE")
        self.plan=synthetic_plan()
        self.plan["steps"][1]["consumes"]={"stock":interval("7","7")}
        self.plan["steps"][1]["produces"]={"stock":interval("3","3"),"intermediate":interval("4","4")}
        self.check_violation("INSUFFICIENT_RESOURCE")

    def test_conservation_and_uncertainty(self):
        self.plan["steps"][1]["produces"]={"intermediate":interval("5","5")}
        self.check_violation("CONSERVATION_VIOLATED")
        self.plan["steps"][1]["produces"]={"intermediate":interval("3","5")}
        self.check_violation("CONSERVATION_UNPROVED")

    def test_exact_cross_unit_conservation(self):
        self.plan["resources"]={
            "a":{"unit":"g","initial":interval("5","5","g"),"capacity":None},
            "b":{"unit":"mg","initial":interval("0","0","mg"),"capacity":None}}
        self.plan["steps"]=[{"id":"move","depends_on":[],"requires":{},"consumes":{"a":interval("1","1","g")},
                            "produces":{"b":interval("1000","1000","mg")},"require_facts":{},
                            "set_facts":{},"claim_refs":[]}]
        self.plan["order"]=["move"];self.plan["conservation"]=[{"id":"mass","resources":["a","b"]}]
        self.plan["invariants"]={};self.plan["goals"]={"b":interval("1","1","g")}
        self.plan["fact_goals"]={}
        self.assertEqual(verify_plan(self.plan)["final_state"]["b"],interval("1000","1000","mg"))

    def test_interval_worst_case_goal_not_midpoint(self):
        self.plan["goals"]["stock"]=interval("3","5")
        self.check_violation("GOAL_UNPROVED")
        self.plan["goals"].pop("stock")
        self.plan["conservation"]=[]
        self.plan["steps"][1]["consumes"]={"stock":interval("3","5")}
        self.assertEqual(verify_plan(self.plan)["final_state"]["stock"],interval("1","5"))

    def test_capacity_and_invariant(self):
        self.plan["resources"]["intermediate"]["capacity"]=quantity("3")
        self.check_violation("CAPACITY_EXCEEDED")
        self.plan=synthetic_plan();self.plan["invariants"]["stock"]=interval("3","10")
        self.check_violation("INVARIANT_VIOLATED")
        self.plan=synthetic_plan();self.plan["fact_invariants"]={"finished":False}
        self.check_violation("FACT_INVARIANT_VIOLATED")

    def test_fact_only_model_and_goal(self):
        plan=synthetic_plan()
        plan["resources"]={};plan["invariants"]={};plan["goals"]={};plan["conservation"]=[]
        plan["steps"]=plan["steps"][:1];plan["order"]=["check"];plan["fact_goals"]={"checked":True}
        self.assertEqual(verify_plan(plan)["final_facts"]["checked"],True)
        plan["fact_goals"]={"checked":False}
        with self.assertRaises(PlanViolation) as c:verify_plan(plan)
        self.assertEqual(c.exception.code,"FACT_GOAL_UNPROVED")

    def test_invalid_schema_registry_or_graph(self):
        for modify in (
            lambda p:p.update(unit_registry="wrong"),
            lambda p:p["steps"][0].update(depends_on=["transfer"]),
            lambda p:p["order"].reverse(),
            lambda p:p["steps"][0].update(claim_refs=["bogus"]),
            lambda p:p["steps"][0].update(set_facts={"unregistered":True}),
            lambda p:p["resources"]["stock"].update(unit="m"),
            lambda p:p["steps"][1].update(consumes={"stock":interval("-1","2")}),
        ):
            p=synthetic_plan();modify(p)
            with self.assertRaises(ProtocolError):verify_plan(p)

    def test_claim_refs_are_identifiers_not_proofs(self):
        self.plan=synthetic_plan(["a"*64])
        actual=verify_plan(self.plan)
        self.assertEqual(actual["claim_refs"],["a"*64])
        self.assertEqual(actual["steps_without_claim_refs"],["allocate","transfer"])
        self.assertEqual(actual["physical_feasibility"],"NOT_VERIFIED")
