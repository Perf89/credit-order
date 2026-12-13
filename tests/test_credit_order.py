import hashlib
import json
from itertools import permutations

import pytest
from glsim.state import TxStatus


CAST = "ADA,BEN,CORA,DAN"
TERMS = ("ADA has top billing.|CORA must follow BEN immediately.|"
         "DAN must not be next to ADA.")
FOUR = TERMS + "|BEN must appear after DAN."
RULES = ["FIRST ADA", "NEXT BEN CORA", "APART DAN ADA"]
CONFLICT = RULES + ["BEFORE DAN BEN"]


def use(chain, rules):
    chain.respond = lambda *_: {"ok": {"rules": rules}}


def plan(chain, key):
    return json.loads(chain.call("get_plan", key))


def check(chain, key, order):
    return json.loads(chain.call("check_order", key, order))


def test_feasible_and_order_checks(chain):
    def respond(request, index):
        assert TERMS.split("|")[0] in request["prompt"]
        symmetric = "APART ADA DAN" if index % 2 else "APART DAN ADA"
        return {"ok": {"rules": RULES[:2] + [symmetric]}}

    chain.respond = respond
    result = chain.vote(CAST, TERMS)
    assert result.status == TxStatus.FINALIZED and result.error is None
    assert result.votes == ["agree"] * 5
    assert len(chain.calls) == 6
    key = result.result
    assert chain.call("find_plan", "DAN,CORA,ADA,BEN", TERMS) == key
    assert hashlib.sha256(chain.call("get_plan", key).encode()).hexdigest() == key
    assert plan(chain, key)["result"] == {
        "status": "FEASIBLE", "order": ["ADA", "BEN", "CORA", "DAN"], "count": 1,
    }
    assert check(chain, key, CAST) == {"status": "PASS", "failed": []}
    assert check(chain, key, "ADA,DAN,BEN,CORA") == {"status": "VIOLATION", "failed": [3]}
    assert check(chain, key, "DAN,ADA,CORA,BEN")["failed"] == [1, 2, 3]
    assert check(chain, key, "ADA,BEN,BEN,DAN")["status"] == "INVALID_ROSTER"
    assert check(chain, "unknown", CAST)["status"] == "UNKNOWN_PLAN"
    assert len(chain.calls) == 6
    assert chain.call("register", CAST, TERMS) == key


def test_conflict_has_four_independently_checkable_witnesses(chain):
    use(chain, CONFLICT)
    result = chain.vote(CAST, FOUR)
    assert result.status == TxStatus.FINALIZED and result.error is None
    key = result.result
    report = plan(chain, key)["result"]
    assert report["status"] == "CONFLICT"
    assert report["core"] == [1, 2, 3, 4]
    assert [w["omit"] for w in report["core_witnesses"]] == report["core"]
    for witness in report["core_witnesses"]:
        assert check(chain, key, ",".join(witness["order"]))["failed"] == [witness["omit"]]
    for order in permutations(CAST.split(",")):
        assert check(chain, key, ",".join(order))["status"] == "VIOLATION"


def test_smallest_core_and_index_tiebreak(chain):
    # The first four clauses conflict. Two smaller conflicts involve clause 5.
    use(chain, CONFLICT + ["LAST ADA", "FIRST BEN"])
    key = chain.call("register", CAST, FOUR + "|ADA must be last.|BEN must be first.")
    result = plan(chain, key)["result"]
    assert result["core"] == [1, 5]
    for witness in result["core_witnesses"]:
        failed = check(chain, key, ",".join(witness["order"]))["failed"]
        assert set(failed) & {1, 5} == {witness["omit"]}


def test_different_direction_rejected_and_previous_plan_restored(chain):
    use(chain, RULES)
    old = chain.call("register", CAST, TERMS)
    before = chain.call("get_plan", old)
    chain.calls.clear()

    def disagree(_, n):
        rule = "NEXT CORA BEN" if n == 1 else "NEXT BEN CORA"
        return {"ok": {"rules": [RULES[0], rule, RULES[2]]}}

    chain.respond = disagree
    result = chain.vote(CAST, TERMS)
    assert result.status == TxStatus.UNDETERMINED
    assert result.votes == ["disagree"] * 5 and len(chain.calls) == 6
    assert result.result and result.result != old
    assert chain.read_restored("find_plan", CAST, TERMS) == old
    assert chain.read_restored("get_plan", old) == before
    assert chain.read_restored("get_plan", result.result) == ""


def test_ambiguous_term_cannot_authorize_an_order(chain):
    use(chain, ["FIRST ADA", "REVIEW"])
    key = chain.call("register", CAST, "ADA opens.|BEN should probably be near the start.")
    report = {"status": "REVIEW_REQUIRED", "review_clauses": [2]}
    assert plan(chain, key)["result"] == report
    assert check(chain, key, CAST) == report


@pytest.mark.parametrize(("clause", "rule", "count"), [
    ("ADA opens.", "FIRST ADA", 6),
    ("DAN closes.", "LAST DAN", 6),
    ("ADA appears before BEN.", "BEFORE ADA BEN", 12),
    ("BEN immediately follows ADA.", "NEXT ADA BEN", 6),
    ("ADA and BEN must be neighbors.", "TOGETHER ADA BEN", 12),
    ("ADA cannot be next to BEN.", "APART ADA BEN", 12),
])
def test_all_operators_against_every_order(chain, clause, rule, count):
    use(chain, [rule])
    key = chain.call("register", CAST, clause)
    report = plan(chain, key)["result"]
    accepted = [list(p) for p in permutations(CAST.split(","))
                if check(chain, key, ",".join(p))["status"] == "PASS"]
    assert report["count"] == len(accepted) == count
    assert report["order"] == min(accepted)


def test_largest_roster_and_ten_clauses(chain):
    roster = "ADA,BEN,CORA,DAN,EVE,FIN"
    use(chain, ["APART ADA BEN"] * 10)
    key = chain.call("register", roster, "|".join(["ADA cannot be next to BEN."] * 10))
    assert plan(chain, key)["result"]["count"] == 480


@pytest.mark.parametrize(("roster", "terms"), [
    ("ADA", TERMS), ("ADA,ADA", TERMS), ("Ada,BEN", TERMS), ("AA,BB,CC,DD,EE,FF,GG", TERMS),
    (CAST, ""), (CAST, "ADA opens.||BEN closes."), (CAST, "a" * 161),
    (CAST, "|".join(["ADA opens."] * 11)), (CAST, "ADA opens.\nBEN closes."),
])
def test_invalid_input_has_no_model_cost(chain, roster, terms):
    with pytest.raises(Exception, match="aliases|clauses"):
        chain.call("register", roster, terms)
    assert not chain.calls


@pytest.mark.parametrize("answer", [
    {"rules": ["FIRST ADA"]},
    {"rules": RULES, "order": CAST},
    {"rules": ["FIRST BEN"] + RULES[1:]},
    {"rules": [RULES[0], "NEXT BEN BEN", RULES[2]]},
    {"rules": [RULES[0], "NEXT BEN EVE", RULES[2]]},
    {"rules": [RULES[0], "LAST BEN", RULES[2]]},
    {"rules": [RULES[0], "BEHIND CORA BEN", RULES[2]]},
    {"rules": [[], RULES[1], RULES[2]]},
])
def test_malformed_or_ungrounded_model_answer_reverts(chain, answer):
    chain.respond = lambda *_: {"ok": answer}
    with pytest.raises(Exception, match="grounded rule"):
        chain.call("register", CAST, TERMS)
    assert chain.call("find_plan", CAST, TERMS) == ""
