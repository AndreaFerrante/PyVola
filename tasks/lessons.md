# GEX Dashboard — Lessons Learned

A running log of patterns, mistakes, and corrections. Reviewed at the start of each session.

---

## L1: Gamma peaks ATM — OI alone doesn't determine the wall
**Context:** Phase 1, unit test for `_find_put_wall`.
**Mistake:** I wrote a test that assumed "more OI = wall" by stacking 5000 OI at strike 95
(below spot=100) vs. 1000 OI at 100. Expected the wall at 95.
**Reality:** Gamma per contract peaks at-the-money. The 1000 contracts at strike 100
produced more total dollar gamma than 5000 contracts at strike 95, because each ATM
contract has roughly 5x the gamma of a slightly-OTM one.
**Lesson:** When designing wall-detection tests, separate the two effects:
 - OI concentration (which strikes have the most contracts)
 - Gamma weighting (which strikes have the most per-contract gamma)
The "wall" is the *product* of these. To test "more OI at strike X = wall at X",
use strikes equidistant from spot (so per-contract gamma is similar) OR use very
large OI multiples that overwhelm the gamma curvature.
**Rule:** Real-world walls usually form just OTM (e.g. 105/110 calls when spot=100),
NOT at-the-money — because OI accumulates there as people target round-number resistance
levels and the gamma drop from ATM to slightly OTM is much smaller than the OI ramp.

---

## L2: Zero Gamma is the gamma-neutral PRICE, not a strike-crossing
**Context:** Phase 1, `_find_zero_gamma` first implementation.
**Mistake:** I implemented zero-gamma as "the strike where cumulative net GEX
crosses zero from negative to positive". With a put-dominated chain (totals: -$4.5B
net GEX), the cumulative was negative everywhere and never crossed -> returned None.
**Reality:** The canonical SpotGamma "zero gamma" / "gamma flip" is the
*hypothetical spot price S\** at which the **entire dealer book** would have
net-zero GEX. The flip moves with price: as spot rises, more strikes go ITM/OTM
and the total dealer gamma shifts. To find S\*, we must scan hypothetical spot
prices, recompute total GEX at each, and find where the curve crosses zero.
**Lesson:** Conceptually distinct things:
 - **Cumulative-strike crossing** = an aggregation-level metric (rarely useful)
 - **Gamma-neutral price** = the regime line traders care about; what determines
   whether market is in long-gamma or short-gamma regime *right now*
**Rule:** When computing the flip, always treat spot as the variable. The flip
answers: "at what price would dealers' total gamma equal zero?" — that price
is the regime boundary, not any individual strike.

---
