# Credit Order

A production coordinator has promised top billing to one performer, consecutive credits to two others, and separation to a fourth. Can everyone fit on one screen in a single sequence? If the answer is no, **Credit Order** identifies a smallest set of clauses that cannot all hold. It provides an example order for each clause removed from that set.

[Single-file GenLayer contract](contracts/credit_order.py) · [GenLayer Studio](https://studio.genlayer.com/) · [Test suite](tests/test_credit_order.py)

## Verified Studionet deployment

[Open the contract in GenLayer Explorer](https://explorer-studio.genlayer.com/address/0x35665651B22CFdCa4f4056D81E60e96Ae090D15E) · [Deployment transaction](https://explorer-studio.genlayer.com/tx/0x4f4ddddc8f7871b596fc4418490d081f51a77b0dd3e9120d4dda4a491913055a)

On **December 13, 2026**, the deployment and both registrations reached `FINALIZED` with `SUCCESS` in normal consensus mode on chain 61999. The deployed source matches [credit_order.py](https://github.com/Perf89/credit-order/blob/547e868b280612b536e9027c2155e3468bb61107/contracts/credit_order.py).

| Operation | Result | Plan ID |
| --- | --- | --- |
| [Three clauses](https://explorer-studio.genlayer.com/tx/0xdbc0b732288e8ec8516abab3d3d7e06a02aba712fa0a2dd6030066e2cfbcb6b1) | One valid order | `29283eec40aea0f5f38dc45fe91230a95064d86b6ce704d50d253adec26f9ac1` |
| [Four clauses](https://explorer-studio.genlayer.com/tx/0xa7c4e7004651f72206ab6bed826bed81aaeed3e258a6563ed73af8b296870bb4) | Four-clause conflict | `29d933edbd1850070eb96805e24e854c75aa1b9b240e5bd2b0f8f1c8997a044e` |

Twelve finalized reads verified both plan lookups, the two receipts, all four Case A checks and all four Case B witnesses. To replay without writing, use the IDs above with `get_plan` and `check_order`. In Case B, each witness failed exactly its omitted clause.

~~~text
Address   0x35665651B22CFdCa4f4056D81E60e96Ae090D15E
SHA-256   2dd518f103b66e9f037aa6838a97e3515e2282be7e1c5773cf7bf7ae978d5507
~~~

## Studio walkthrough

Deploy the Python file with the first-line runner comment and **no constructor arguments**. Use the fictional aliases below. The strings are public and are stored in the receipt. Keep private negotiations and real agreements out of the inputs.

### Case A · One possible sequence

Call `register` in Write. Paste these values as two plain strings, without surrounding quotes.

**roster**

~~~text
ADA,BEN,CORA,DAN
~~~

**clauses**

~~~text
ADA has top billing.|CORA must follow BEN immediately.|DAN must not be next to ADA.
~~~

After finalization, take the 64-character `plan_id` from the result. You can also call `find_plan(roster, clauses)` with the same inputs for the most recently registered interpretation. Open `get_plan(plan_id)` and inspect the rules before relying on the result.

| Clause | Expected rule | Meaning |
| --- | --- | --- |
| 1 | `FIRST ADA` | ADA opens |
| 2 | `NEXT BEN CORA` | CORA immediately follows BEN |
| 3 | `APART ADA DAN` | ADA and DAN cannot be neighbors |

Those rules leave exactly one feasible order. Try these read-only calls to `check_order(plan_id, order)`.

| order | Expected status | Failed clauses |
| --- | --- | --- |
| `ADA,BEN,CORA,DAN` | `PASS` | None |
| `ADA,DAN,BEN,CORA` | `VIOLATION` | 3 |
| `DAN,ADA,CORA,BEN` | `VIOLATION` | 1, 2, 3 |
| `ADA,BEN,BEN,DAN` | `INVALID_ROSTER` | Repeated alias |

### Case B · No possible sequence

Call `register` again with the same roster and the following **clauses**.

~~~text
ADA has top billing.|CORA must follow BEN immediately.|DAN must not be next to ADA.|BEN must appear after DAN.
~~~

The fourth rule is `BEFORE DAN BEN`. Look up the **new** plan ID. With this interpretation the result is `CONFLICT`, the count is zero and the smallest conflicting set is `[1,2,3,4]`. Removing any single requirement from this set gives a checkable example.

| Clause omitted | A valid order for the remaining three |
| --- | --- |
| 1 | DAN, BEN, CORA, ADA |
| 2 | ADA, CORA, DAN, BEN |
| 3 | ADA, DAN, BEN, CORA |
| 4 | ADA, BEN, CORA, DAN |

For example, check `ADA,CORA,DAN,BEN` against the second plan. It breaks exactly clause 2. In larger examples a witness only satisfies the remaining clauses **inside the reported set**. Other clauses in the full plan may still conflict.

## How it works

1. A caller supplies 2–6 distinct uppercase aliases of 2–12 letters and 1–10 English clauses, separated by vertical bars. Each clause has at most 160 printable ASCII characters. Use one unconditional rule and one mention per relevant alias. A comma separates names.
2. The leader and each validator independently translate the same text into an ordered list of rules through `gl.nondet.exec_prompt`. The supported operators are `FIRST`, `LAST`, `BEFORE`, `NEXT` (immediately before), `TOGETHER` (adjacent in either order), and `APART` (nonadjacent).
3. The [equivalence check](https://docs.genlayer.com/developers/intelligent-contracts/equivalence-principle) requires the same grounded operands and operator for each clause. It canonicalizes symmetric pairs and whitespace. Reversing a directed rule changes the vote. Each accepted rule must match the exact uppercase aliases in its own clause. A `REVIEW` item blocks every order check with `REVIEW_REQUIRED`. Malformed answers cannot create a plan.
4. Deterministic code enumerates up to 720 permutations. Each rule has a bit mask of the orders it allows. Intersecting masks yields the exact count and first alphabetical solution. If the intersection is empty, the solver checks clause subsets in increasing size, then input index order. At most 1,023 nonempty subsets exist. The first empty intersection is a minimum-cardinality conflict.
5. The receipt stores the sorted roster, original trimmed clauses, normalized rules, result and schema version. Its SHA-256 is the plan ID. A new interpretation can change the lookup in `find_plan` while old receipts remain addressable. Pin the ID returned by your own transaction. `check_order` is deterministic and requires no model call.

## Limits

The solver is exact for the recorded rules. Validators can share a language error or disagree on a subtle instruction. Always inspect the translation. An empty lookup indicates an unknown plan. `check_order` returns `UNKNOWN_PLAN` for an unrecognized ID. The contract assumes one linear slot per alias. Shared cards, type size and timing are outside its scope.

## Local verification

Use Python 3.12 in a fresh virtual environment. The first run downloads the pinned SDK.

~~~sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
GENVM_VERSION=v0.2.16 genvm-lint check contracts/credit_order.py
python -m pytest -q
~~~

The 29 cases use controlled model outputs in the [GenLayer simulator](https://docs.genlayer.com/developers/intelligent-contracts/testing). They cover all six operators, the maximum roster, conflicting interpretations, malformed output, and every sequence of the four-name demo. Five validator callbacks accept equivalent symmetric operands and reject a reversal. GLSim 0.29.2 keeps its old Python proxy after a rejected proposal, so the rollback assertion reads the restored storage root directly. The fixture defers temporary file cleanup on Windows. The separate live Studio run above used network validators and their own models.
