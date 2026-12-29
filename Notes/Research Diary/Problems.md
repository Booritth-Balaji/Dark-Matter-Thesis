# Problems

Known problems in the code, the physics, and the project. Started 29/12/2026.

**How to use this file**
- Each problem has an ID (P1, P2, ...) that never changes, so it can be named in commits and notes ("fixes P1").
- Priority:
  - **High**: gives wrong numbers in the current Y4 grid.
  - **Medium**: must be dealt with before a planned next step, or may affect part of the current grid.
  - **Low**: precision or tidiness.
- When a problem is fixed, move it to "Fixed" at the bottom and add the commit hash.

Current Y4 grid (for judging priority): v/v0 from 0.1 to 20, md - mu from 2.04 to 7 MeV, start temperature 10 MeV (`Y4_calc.py`).

---

## A. Code bugs

### P1. K counts the neutron-decay phase space twice (High)
- **Where:** `WeakRate` in `bbn_core.py`.
- **Problem:** The weak rates are multiplied by a constant K. K is fixed by asking the rates to give the right neutron lifetime: `K = 1/(taun * f(q))`, where f(q) is the phase-space integral (it measures how much room neutron decay has, given Q = mn - mp and me). But the code also scales `taun` with `(Q0/Q)^5`, which is a rough version of the same phase-space change. So the Q-dependence of the phase space gets counted twice. In real physics K comes only from fundamental constants (K ∝ G_F² me⁵ ∝ me⁵/v⁴) and does not depend on Q at all.
- **Why it blows up:** As Q gets close to me (q = Q/me → 1), neutron decay runs out of room and f(q) → 0. The real lifetime then goes to infinity (the neutron becomes stable). But the code keeps `taun` finite, so `K = 1/(taun * f(q))` goes to infinity.
- **Effect:** The wrong extra factor is (Q/Q0)^5 × f(q0)/f(q). That is about 0.5 at md - mu = 7 MeV, 3.5 at 2.04 MeV and 860 at 1.75 MeV. This causes the Y4 spike at small md - mu and skews the rest of the contour plot too.
- **Fix idea:** Fix K once in our world and scale it only with the fundamental constants: `K = (v0/v)^4 / (880 s * f(q0))`, with q0 = Q0/me. Then the neutron lifetime comes out of the formula by itself (1/taun = K f(q)). An equivalent way: keep `K = 1/(taun f(q))` but compute `taun = 880 s * (v/v0)^4 * f(q0)/f(q)`, with the full f(q) instead of Q^5. Both give exactly the same numbers. Use the same taun everywhere in the code (see P2).
- **Decision (29/12/2026):** Use the version from my notes for now: `taun = 880 s * (v/v0)^4 * (me0/me)^5 * f_B(q0)/f_B(q)`, where f_B is Bedaque et al. 2011 Eq. 1.9 (phase space with the Coulomb factor), and `K = 1/(taun * I(q))`, where I(q) is the T → 0 limit of the rate integral (no Coulomb factor). This removes the blow-up: compared with a K that has no Coulomb factor anywhere, it is only 1.02 times larger at the grid edge (q = 1.61) and 1.10 times larger at q = 1.08.
- **On hold, to discuss with the professor** (write-up: "Weak-Rate Normalisation K", https://claude.ai/artifact/JTEYtHRzQjAr8sgfnUo6Jt):
  1. Should the antineutrino factor 1/(1 + exp(-(q - x) z_nu)) be kept in the K integral, or set to 1 (its T → 0 limit)?
  2. Should the Coulomb factor go inside the electron terms of the rate integrals instead? Then K = (v0/v)^4 (me/me0)^5 / (880 s * f_B(q0)) and no longer depends on q.
  3. Which form of the Coulomb factor is right: α/p (Bedaque) or α/β (the usual form)?
- **Found:** 25/11/2026 (code review); your 3/11/2026 note in Running Questions. Physics checked 29/12/2026 against Scherrer 1983.

### P2. The starting n/p value uses its own rough formulas (Medium)
- **Where:** `n_p_initial_abundance` inside `np_evolution`.
- **Problem:** The n and p fractions at the start (10 MeV) come from a simple freeze-out formula: n/p = exp(-Q/T_fo), with `T_fo = 0.9 * (v/v0)^(4/3)` MeV, plus neutron decay with `Gamma_n = (v/v0)^4 / 880 s`. These are separate, rough formulas. They don't use the actual weak rates from `WeakRate`. The decay rate has no Q-dependence, so it doesn't match the lifetime used elsewhere. T_fo has no M_pl dependence, so it will be wrong when M_pl is varied.
- **Effect:** For small v this doesn't matter. At 10 MeV the weak rates are still fast, so they quickly pull n/p to the right value whatever the start was. But for v above about 6 v0, T_fo is above 10 MeV. Then the weak reactions are already frozen when the run starts, and this rough formula alone sets n/p. That covers part of the current grid (up to 20 v0). The size of the error has not been measured.
- **Fix idea:** Start the run hot enough that the weak rates are still fast at the start, so n/p simply starts at its equilibrium value exp(-Q/T). (Watch out for P9 and P11 at high temperature.) Or compute T_fo from the actual rates (where Γ = H) instead of a fitted formula.
- **Found:** 25/11/2026; looked at again 29/12/2026.

### P3. NSE starting abundances get the temperature in the wrong units (Medium)
- **Where:** `BBN_evolution`, the calls `NSEAbundances(T9i, ...)`.
- **Problem:** `NSEAbundances` expects the temperature in MeV, but it is given T9i (units of 10⁹ K). At the start, T = 10 MeV, so it is given 116 instead of 10. This bug comes from the original BBN-simple code.
- **Effect:** The starting abundances of D, T, He3, He4, Li7 and Be7 are wrong. They are tiny at 10 MeV either way, and the network probably corrects them quickly, but this has not been checked.
- **Fix idea:** Pass the temperature in MeV (`T[0]`). Then compare Y4 before and after.
- **Found:** by you (Running Questions); carried over from BBN-simple.

### P4. Li7 and Be7 are swapped at the start (Low)
- **Where:** `BBN_evolution`. `X0[6]` is set to the Li7 value and `X0[7]` to Be7, but the network reads the list as (..., Be7, Li7).
- **Effect:** Li7 starts with Be7's value and the other way round. Both are tiny at the start, so Y4 is not affected. The final Li7 and Be7 may be slightly off.
- **Fix idea:** Swap the two lines.
- **Found:** 25/11/2026.

### P5. Two different Boltzmann constants (Low)
- **Where:** `K9toMeV`, `MeVtoK9`, `MeVtoK` use 1 K = 8.619e-5 eV. The constant `kB` is 8.617e-11 MeV/K.
- **Effect:** A 0.02% mismatch in temperature conversions. Very small, but the code should use one value.
- **Fix idea:** Use `kB` in all three functions (CODATA value: 8.617333e-11 MeV/K).
- **Found:** during the cleanup, December 2026.

---

## B. Accuracy and numerics

### P6. The background equation is solved with a loose tolerance (Low)
- **Where:** the first `solve_ivp` call in `np_evolution` (the Friedmann equation). It uses the default relative tolerance of 1e-3.
- **Effect:** The times t can be off by up to about 1%. A tighter solve changed Y4 by about 2e-6 at our-world values.
- **Fix idea:** Set `rtol` and `atol` explicitly, like the network solve already does.
- **Found:** 27/12/2026.

### P7. Some constants need checking or removing (Low)
- **Where:** constants at the top of `bbn_core.py`.
- **Problem:**
  - `G = 6.67e-45` MeV⁻² may be slightly off. G = 1/M_pl² with M_pl = 1.22e22 MeV gives about 6.709e-45 MeV⁻². Check against PDG before changing.
  - `c = 2.99e10` cm/s is rounded (2.998e10).
  - `mli6`, `gA`, `GF`, `RadConst` are never used.
- **Effect:** A G error of 0.6% changes the expansion rate by 0.3%. Small.
- **Found:** 28/12/2026.

### P8. The weak rates leave out several small corrections (Low for now)
- **Where:** `WeakRate` (the Scherrer 1983 formula, used by BBN-simple).
- **Problem:** The formula leaves out:
  - the Coulomb pull between the proton and the electron (the "Fermi correction");
  - radiative (QED) corrections, both at zero and at finite temperature;
  - the recoil and motion of the nucleon (it treats the nucleon as infinitely heavy).

  Scherrer mentions a rough ×0.98 factor for the Coulomb part. It is not used here, and it is unclear how it fits with normalising K to the neutron lifetime (see Wagoner 1973).
- **Effect:** BBN-simple (footnote 5) says these lower Y4 by about 2%, roughly 0.005. That barely moves contours at Y4 = 0.5–0.99, but it matters for precision work.
- **Options:**
  - A. Leave them out and say so. This assumes the shift is about the same everywhere in the grid, which has not been checked.
  - B. Compare Y4 at our-world values with a precision value (about 0.247) and add an offset or a rate factor.
  - C. Add the corrections from Lopez & Turner 1999 or Pitrou et al. 2018 (PRIMAT). Each one needs its v and Q dependence worked out.
  - D. Use a precision code, like the modified AlterBBN that Hall et al. used.
- **Decide:** depends on how precise the thesis needs to be. Ask the advisor.
- **Found:** 29/12/2026.

### P9. Nuclear reaction rates are frozen above T9 = 10 (Low, not measured)
- **Where:** `StrongRates`. T9 is clipped to at most 10, about 0.86 MeV, because the REACLIB fits blow up above it.
- **Problem:** Runs start at 10 MeV (T9 ≈ 116). So between 10 MeV and 0.86 MeV, every nuclear rate is evaluated as if T9 were 10.
- **Effect:** Probably small, because nuclei stay at tiny equilibrium abundances in that range. But the rates that break nuclei apart are then too small, and that has not been checked. This matters more if runs start hotter (P2).
- **Fix idea:** Check how Y4 changes if nuclei are only switched on below about 0.86 MeV, or compare with rates that work at high temperature.
- **Found:** by you (Running Questions).

---

## C. Physics limits for later stages

These are fine for our-world values but break when more parameters are varied.

### P10. K must scale with me⁵ when me is varied (Medium, before any me scan)
- **Where:** `WeakRate`.
- **Problem:** The real weak-rate constant is K = G_F² (1 + 3 gA²) me⁵ / (2π³). It grows as me⁵. The code has no me dependence in K (after the P1 fix it would only scale with v).
- **Effect:** None now, because me is fixed. Wrong as soon as me is varied, as in Hall et al. Fig. 8 (me = 5 and 10 times our value).
- **Fix idea:** `K = (v0/v)^4 * (me/me0)^5 / (880 s * f(q0))`. Note that q = Q/me also changes with me.
- **Found:** 29/12/2026.

### P11. The weak-rate formula breaks at high freeze-out temperatures (Medium)
- **Where:** `WeakRate`, and `Friedmann` (which particles are in the universe).
- **What freeze-out is:** The weak reactions turn neutrons into protons and back. Early on they are fast and keep n/p at its equilibrium value exp(-Q/T). As the universe cools, they slow down faster than the universe expands. Once they are slower than the expansion, n/p stops changing (apart from neutron decay). The temperature where this happens is the freeze-out temperature T_fo. In our world it is about 0.8 MeV.
- **Why T_fo moves:** A larger v makes the weak force weaker (G_F ∝ 1/v²), so the weak reactions lose the race earlier, at a higher temperature. A smaller M_pl makes the universe expand faster, with the same result. Roughly T_fo ∝ (v⁴/M_pl)^(1/3):

  | Case | T_fo (rough) |
  |---|---|
  | our world | 0.8 MeV |
  | M_pl = 10⁻³ of ours | 8 MeV |
  | v = 10 v0 | 17 MeV |
  | v = 20 v0 (edge of current grid) | about 45 MeV |
  | v = 30 v0 | 75 MeV |

- **What the formula assumes, and when it fails:**
  1. *The nucleon sits still and never recoils.* Real nucleons move with energy about T. The error is roughly T/m_N (m_N ≈ 939 MeV): 0.1% at 1 MeV, 2% at 17 MeV, 8% at 75 MeV.
  2. *Only electrons, positrons and electron neutrinos take part.* At tens of MeV the hot plasma also makes muons (mass 106 MeV). The fastest particles in the plasma have enough energy to create them even below that temperature. Muons can also turn n ↔ p (for example p + μ⁻ ↔ n + ν_μ), and they add energy, so the universe expands faster. Neither the rates nor `Friedmann` include muons. Pions (140 MeV) come next. Rough share of muons compared with electrons: a few % at 20 MeV, tens of % at 50–75 MeV.
  3. *Protons and neutrons exist as separate particles.* Above about 150 MeV (the QCD transition) they dissolve into quarks and gluons. The formula then has no meaning. Hall et al. use a different, quark-level method there (their Sec. 6). They say neither method is reliable for 30 < v/v0 < 100.
- **Why it may matter less than it sounds:** When T_fo is much larger than Q = 1.29 MeV, n/p freezes at exp(-Q/T_fo), which is already close to 1. A moderate error in the rates barely changes that. For example, a 10% rate error shifts T_fo by only about 3%, and at T_fo = 17 MeV that changes n/p by about 0.2%. So points 1 and 2 probably move Y4 only a little. Point 3 is a hard limit.
- **Effect now:** The current grid reaches 20 v0, where T_fo is about 45 MeV. So the top of the grid is already in this regime (and see P2). This was not looked at in detail.
- **Found:** 29/12/2026. Explanation to go over again later.

### P12. Neutrino decoupling depends on v, but the code assumes it doesn't (Medium, not checked)
- **Where:** `Friedmann`, which assumes the neutrinos are already decoupled (they just cool as 1/a). Also the To Do's note, which says the decoupling temperature is independent of v.
- **Problem:** Neutrinos decouple when their weak reactions become slower than the expansion. That is a weak process too, so its temperature moves with v the same way as T_fo, roughly ∝ (v⁴/M_pl)^(1/3). In our world neutrinos decouple at about 1 MeV, before electrons and positrons annihilate (T ≈ 0.2 MeV). For small v (or large M_pl) they decouple later. At v ≈ 0.3 v0 this overlaps with the annihilation. At v = 0.1 v0 it happens after it. Then the neutrinos share the annihilation energy, so T_nu ≠ (4/11)^(1/3) T, and the code's T_nu is wrong.
- **Effect:** May affect the low-v part of the current grid (down to 0.1 v0) and Hall et al.'s Fig. 9 (down to 0.1 v0). Y4 is small there anyway, so the effect may be small. Not measured.
- **Fix idea:** First estimate the neutrino decoupling temperature as a function of v. If it falls below about 0.5 MeV, treat neutrinos as coupled (T_nu = T) until then, or follow their temperature properly.
- **Found:** 29/12/2026 (new, not checked).

### P13. The neutron mass is kept fixed in the NSE starting abundances (Low)
- **Where:** `NSEAbundances` uses `mn`.
- **Problem:** When md - mu is varied, mn - mp changes, but the code keeps mn at our value.
- **Effect:** Your 3/11/2026 note argues this is negligible: the change in mn is tiny compared with mn itself, and the starting abundances are tiny anyway.
- **Found:** by you (Running Questions, 3/11/2026).

---

## D. Checked and OK

Kept here so we don't check them again.

### C1. Electron degeneracy is left out of the weak rates
The formula sets the electron chemical potential μ_e to zero. Charge neutrality forces μ_e/T ≈ 0.7 η (about 10⁻⁹), because extra electrons must balance the protons, and protons are only a tiny fraction of photons. Scherrer (1983, p. 685) says this is fine for η ≪ 1 and must be included only for η ≳ 1. Hall et al. vary η only up to 10 η0 (about 6×10⁻⁹). A numerical check (29/12/2026) gave μ_e/T ≤ 2×10⁻³ for all temperatures at η = 10 η0, and the largest value comes long after freeze-out. **OK.**

### C2. Neutrino chemical potential ξ_e = 0
This is the lepton asymmetry (more neutrinos than antineutrinos). Unlike μ_e, it is an assumption, not forced by physics. Standard BBN takes it as zero, and data limit it to a few hundredths (from memory, not checked against a paper). Hall et al. keep it fixed in Secs. 4–5. **OK** unless the lepton asymmetry is scanned (Hall et al. Sec. 6).

### C3. η and M_pl do not appear in the weak-rate formula
The rates depend only on T, T_nu, Q, me and K. Scherrer notes the rates "are independent of η". M_pl only changes the expansion rate H. So varying η or M_pl does not make the formula invalid. It only changes when freeze-out happens (see P11, P12). **OK.**

---

## E. Notes on sources

### S1. BBN-simple mislabels ξ_e
Below their Eq. 29, BBN-simple calls ξ_e "the chemical potential of the electrons". It is the electron-*neutrino* chemical potential divided by T_nu. In Scherrer's Eq. 9 it appears only in the factor that uses z_nu = me/T_nu, which is the neutrino's occupation factor. The electron factor (the one using z = me/T) has no chemical potential. No effect on our code, because both are zero. If one is ever added: an electron μ goes in the z bracket, a neutrino ξ in the z_nu bracket.

### S2. My notes have the wrong sign on ξ_e
- **Where:** `Notes/typst-files/notes.typ`, the weak-rate section (the λ_(n→p) formula and the K derivation, Eqs. 433–434 in the PDF).
- **Problem:** The notes write the neutrino factor as 1 + exp[(x − q) z_nu **+** ξ_e] (and + ξ_e in the second term too). Scherrer 1983, Eq. 9, has **− ξ_e**: 1 + exp[(ε − q) z_nu − ξ_e], and 1 + exp[−(ε + q) z_nu − ξ_e]. With a minus sign, a positive ξ_e means more neutrinos than antineutrinos, which is the usual meaning.
- **Effect:** None now, because ξ_e = 0. It would give the wrong answer if a lepton asymmetry were ever added.
- **Fix:** Change + ξ_e to − ξ_e in those equations in the notes.
- **Found:** 29/12/2026.

---

## Fixed

### F1. Li7 and Be7 spin factor
Your note said the code used 5. It should be 4 (spin 3/2, so 2s + 1 = 4). The code now has 4.

### F2. Compiled Python files were committed
`__pycache__/*.pyc` files were in git and there was no `.gitignore`. Fixed in 8a7c040.
