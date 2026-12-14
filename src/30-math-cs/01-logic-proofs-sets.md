# Logic, Proofs, Sets, Relations and Induction

## The problem

A feature flag condition reads `!(isAdmin && !isTrial) || region == "EU"`, and nobody is sure when it is true. A loop is "obviously correct" until it fails on an empty list. A permissions check uses "any" where it needed "all". An interviewer asks why a recursive algorithm terminates. Mathematics in software is mostly not calculus. It is precise reasoning about conditions, collections, relationships and repetition. This chapter covers the discrete mathematics that engineers use every day, often without naming it.

## First principle: precise reasoning means stating exactly what is assumed and what is claimed, then deriving each step from rules — and the same rules (Boolean algebra, set operations, induction, invariants) let you simplify conditions, design data models and prove code correct

## Propositional logic

A **proposition** is a statement that is true or false. Propositions combine with operators:

| Operator | Symbol | Code | True when |
|---|---|---|---|
| Not | ¬p | `!p` | p is false |
| And | p ∧ q | `p && q` | both true |
| Or | p ∨ q | `p \|\| q` | at least one true |
| Implies | p → q | `!p \|\| q` | not (p true and q false) |
| If and only if | p ↔ q | `p == q` | same truth value |
| Exclusive or | p ⊕ q | `p != q`, `p ^ q` | exactly one true |

Implication confuses people. "If the user is an admin, they can delete" (admin → canDelete) says nothing about non-admins. It is false only when an admin cannot delete. Its **contrapositive**, ¬canDelete → ¬admin, is equivalent. Its **converse**, canDelete → admin, is **not** equivalent, and confusing the two is a classic reasoning error in access-control reviews.

### Laws for simplifying conditions

| Law | Statement |
|---|---|
| De Morgan | ¬(p ∧ q) ≡ ¬p ∨ ¬q;  ¬(p ∨ q) ≡ ¬p ∧ ¬q |
| Double negation | ¬¬p ≡ p |
| Distribution | p ∧ (q ∨ r) ≡ (p ∧ q) ∨ (p ∧ r) |
| Absorption | p ∨ (p ∧ q) ≡ p;  p ∧ (p ∨ q) ≡ p |
| Implication | p → q ≡ ¬p ∨ q |

Simplifying the flag from the problem statement:

```text
!(isAdmin && !isTrial) || region == "EU"
= (!isAdmin || isTrial) || isEU            (De Morgan, double negation)
= !isAdmin || isTrial || isEU
```

In words: the condition is true unless the user is a non-trial admin outside the EU. Writing it as `!(isAdmin && !isTrial && !isEU)` states that exception directly, and it is easier to review.

A **truth table** checks equivalence exhaustively. With n variables it has 2ⁿ rows: fine for 3–4 variables, and the reason SAT solvers exist for larger problems. **SAT** (Boolean satisfiability) was the first problem proved NP-complete (Cook, 1971), and modern SAT and SMT solvers (Z3, CVC5) solve industrial instances with millions of variables. They are used in package dependency resolution, hardware verification, compilers, and AWS's Zelkova, which verifies IAM policies.

### Short-circuit evaluation is logic plus order

`user != null && user.isAdmin()` relies on `&&` not evaluating its right side when the left side is false. Logically, `p ∧ q ≡ q ∧ p`, but in code the order also controls side effects and null safety.

## Predicate logic and quantifiers

**Predicates** take arguments: `paid(o)` is "order o is paid". **Quantifiers** range over a domain:

- ∀o ∈ Orders: paid(o) → hasPayment(o), meaning "every paid order has a payment". This is an invariant you can test with SQL: `SELECT count(*) FROM orders WHERE status = 'paid' AND payment_id IS NULL` must return 0.
- ∃u ∈ Users: admin(u), meaning "there is at least one admin".

**Negating a quantifier** swaps it: ¬∀x P(x) ≡ ∃x ¬P(x). To disprove "every request completes under 1 s", one counterexample is enough. In code:

```typescript
orders.every(o => o.status !== "paid" || o.paymentId != null);    // ∀
users.some(u => u.role === "admin");                                // ∃
[].every(x => false);   // true  — a universal statement over an empty set is (vacuously) true
[].some(x => true);     // false — an existential statement over an empty set is false
```

Vacuous truth causes real bugs. "All selected items are deletable" is true when nothing is selected, so the "Delete" button becomes enabled. Check emptiness explicitly when it matters.

Nested quantifier order matters. ∀user ∃role assigned(user, role) means "every user has some role". ∃role ∀user assigned(user, role) means "one role is shared by every user". These are very different policies.

## Sets

A **set** is an unordered collection of distinct elements.

| Operation | Notation | SQL | Code |
|---|---|---|---|
| Union | A ∪ B | `UNION` | `new Set([...a, ...b])`, `a.union(b)` (ES2025) |
| Intersection | A ∩ B | `INTERSECT`, inner join on keys | `a.intersection(b)` |
| Difference | A \ B | `EXCEPT`, anti-join (`NOT EXISTS`) | `a.difference(b)` |
| Symmetric difference | A △ B | | `a.symmetricDifference(b)` |
| Membership | x ∈ A | `IN`, `EXISTS` | `a.has(x)` |
| Subset | A ⊆ B | | `a.isSubsetOf(b)` |
| Cartesian product | A × B | `CROSS JOIN` | nested loops |
| Power set | 𝒫(A), 2^\|A\| subsets | | bitmasks over n elements |

Set reasoning appears constantly:

- **Permission checks**: the user's permissions ⊇ the permissions the action requires.
- **Diffing configurations**: to-add = desired \ current, to-remove = current \ desired. Kubernetes controllers, Terraform plans and React's reconciliation all compute set differences of this kind.
- **Inclusion–exclusion**: |A ∪ B| = |A| + |B| − |A ∩ B|. If 6,000 users used search and 4,000 used filters, total engaged users is not 10,000 unless no one used both. With 1,500 using both, it is 8,500. Dashboards that add up overlapping segments overcount.
- **SQL NULLs are not set elements in the usual sense**: `x NOT IN (subquery)` returns no rows if the subquery contains a NULL, because `x <> NULL` is unknown. Use `NOT EXISTS` (Book 21).

## Relations and functions

A **relation** from A to B is a set of pairs (a, b). Database tables are relations, and that is where the name "relational model" comes from (Codd, 1970). Properties of a relation R on one set:

| Property | Meaning | Example |
|---|---|---|
| Reflexive | a R a for all a | "≤", "same team as" |
| Symmetric | a R b → b R a | "is friends with" (on most platforms) |
| Antisymmetric | a R b ∧ b R a → a = b | "≤", "is a subfolder of" |
| Transitive | a R b ∧ b R c → a R c | "is ancestor of", "depends on (transitively)" |

- An **equivalence relation** is reflexive, symmetric and transitive. It **partitions** a set into classes, for example "same email after normalization" (deduplicating accounts) or "connected" in a network. The union–find data structure maintains equivalence classes (Book 20, Chapter 5).
- A **partial order** is reflexive, antisymmetric and transitive. Task dependencies, version precedence and the happens-before relation in distributed systems (Book 22) are partial orders: some pairs are simply incomparable, meaning concurrent. A **topological sort** extends a partial order to a total order (build systems, Book 20).
- **Transitive closure** answers reachability questions such as "which services does a failure in X eventually affect?", "who reports to this VP, directly or indirectly?" and "can this user reach this resource through group memberships?". SQL computes it with recursive CTEs:

```sql
WITH RECURSIVE reports(employee_id) AS (
    SELECT id FROM employees WHERE manager_id = 42
  UNION
    SELECT e.id FROM employees e JOIN reports r ON e.manager_id = r.employee_id
)
SELECT count(*) FROM reports;
```

A **function** f: A → B relates each element of A to **exactly one** element of B.

| Kind | Meaning | Software example |
|---|---|---|
| Injective (one-to-one) | Different inputs → different outputs | A good ID encoding; a hash function is *not* injective (collisions are unavoidable when the output space is smaller — pigeonhole, Chapter 2) |
| Surjective (onto) | Every output is produced by some input | A load-balancing function that uses every backend |
| Bijective | Both; has an inverse | Encryption with a key; base64 encoding; reversible ID obfuscation |

**Pure functions**, whose output depends only on their inputs and which have no side effects, are functions in this mathematical sense. That is why they are easy to test, cache (memoize) and parallelize (Book 27, Chapter 1).

## Proof techniques

Engineers rarely write formal proofs. They constantly need the reasoning patterns to convince themselves and reviewers that code is correct.

| Technique | Pattern | Example |
|---|---|---|
| Direct | Assume premises, derive conclusion | "If both inputs are sorted, the merge output is sorted": each step takes the smaller head |
| Contrapositive | Prove ¬q → ¬p | "If a hash table never resizes, inserts eventually degrade": show bounded table + unbounded inserts → long chains |
| Contradiction | Assume the opposite, derive an impossibility | √2 is irrational; the halting problem is undecidable |
| Counterexample | One case disproves a universal claim | "Caching never hurts": a cache stampede on expiry |
| Induction | Base case + step from n to n+1 | Correctness of recursive and iterative algorithms |
| Invariant | A property true before a loop and preserved by each iteration | Binary search, two-pointer algorithms |

### Induction

To prove P(n) for all n ≥ 0:

1. **Base case**: prove P(0).
2. **Inductive step**: assume P(k) and prove P(k + 1).

Example: 1 + 2 + … + n = n(n + 1)/2.

- Base case: for n = 1, the sum is 1 and 1·2/2 = 1.
- Step: assume the formula holds for k. Then 1 + … + k + (k + 1) = k(k + 1)/2 + (k + 1) = (k + 1)(k + 2)/2, which is the formula for k + 1.

This is the formula the compiler used to replace the summation loop with a closed form (Book 25, Chapter 5).

**Structural induction** applies the same idea to recursive data: prove a property for leaves, then for a node assuming it holds for its children. Correctness proofs of recursive tree algorithms, parsers and interpreters have this shape.

**Recursion correctness and termination**: a recursive function is correct if it handles the base cases and each recursive call is on a "smaller" input that eventually reaches a base case. "Smaller" is measured by a quantity such as list length, tree height or `high − low`. Infinite recursion is a failed termination proof.

### Loop invariants: binary search

```python
def first_at_least(a, target):
    """Index of the first element >= target in sorted list a (len(a) if none)."""
    lo, hi = 0, len(a)
    # invariant: every index < lo has a[i] < target; every index >= hi has a[i] >= target
    while lo < hi:
        mid = (lo + hi) // 2
        if a[mid] < target:
            lo = mid + 1          # a[mid] < target, so indices <= mid satisfy the left part
        else:
            hi = mid              # a[mid] >= target, so indices >= mid satisfy the right part
    return lo                     # lo == hi: by the invariant, lo is the first index with a[i] >= target
```

The proof has three parts:

- **Initialization**: the invariant holds trivially, because no indices are below 0 or at or above `len(a)`.
- **Maintenance**: each branch preserves the invariant, as the comments show.
- **Termination**: `hi − lo` strictly decreases, and when `lo == hi` the invariant gives the result.

Thinking in invariants avoids the classic off-by-one errors in binary search, which Jon Bentley found in most programmers' first attempts. It is also how property-based tests (Hypothesis, fast-check) and formal tools (TLA+, Dafny) are used (Book 22, Chapter 8).

## Formal methods in industry

Logic scales to verification of real systems:

- **TLA+** specifications of distributed protocols found subtle bugs in DynamoDB, S3 and other AWS systems before they shipped (Newcombe et al., 2015).
- **Model checkers** explore all states of a design. **SMT solvers** check properties of code and policies. AWS Zelkova answers "can any request make this S3 bucket public?" for millions of IAM policies.
- **Proof assistants** such as Coq/Rocq, Lean and Isabelle verify compilers (CompCert), operating-system kernels (seL4) and cryptographic code (HACL\*, used in Firefox and Linux).

Most engineers will not write proofs in these tools. Knowing that they exist, and writing precise invariants that tests can check, gives much of the benefit.

!!! summary "Chapter summary"
    - Propositional logic (¬, ∧, ∨, →, ↔, ⊕) and laws such as De Morgan simplify conditions; implication differs from its converse; SAT/SMT solvers decide large Boolean problems.
    - Quantifiers express invariants (∀) and existence (∃); negation swaps them; universal claims over empty sets are vacuously true; quantifier order matters.
    - Set operations model permissions, diffs, joins and deduplication; inclusion–exclusion prevents overcounting; SQL NULL breaks NOT IN.
    - Relations: equivalence relations partition, partial orders describe dependencies and causality, transitive closure answers reachability (recursive CTEs); functions can be injective, surjective or bijective, and pure functions are mathematical functions.
    - Proof patterns — direct, contrapositive, contradiction, counterexample, induction, structural induction and loop invariants — make correctness arguments rigorous; formal methods (TLA+, SMT, proof assistants) apply them at industrial scale.

!!! exercise "Exercises"
    1. Simplify three complex boolean conditions from a codebase you know using De Morgan and absorption, and verify equivalence with a truth table or a property-based test.
    2. Write SQL queries that check two business invariants of a database (∀ statements), and one that finds counterexamples.
    3. Implement configuration reconciliation: given desired and current sets of resources, compute creates, updates and deletes.
    4. Prove by induction that a complete binary tree of height h has 2^(h+1) − 1 nodes, and connect it to heap array sizes.
    5. Write a binary search for the last element ≤ target with an explicit invariant, and test it with Hypothesis or fast-check against a linear scan.
