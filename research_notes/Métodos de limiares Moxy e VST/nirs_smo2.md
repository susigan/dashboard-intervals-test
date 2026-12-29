# SmO2 / NIRS (Moxy) methods to detect BP1/BP2 (LT1/LT2, VT1/VT2, MLSS/CP)

Research-process note: pmc.ncbi.nlm.nih.gov, ncbi.nlm.nih.gov and link.springer.com could not be fetched from this session (DNS blocked). Full text was read only for Feldmann et al. 2022 (J Hum Kinet, via jhk.termedia.pl) and the abstract of Possamai et al. 2024 (Biol Sport, via termedia.pl). Every other figure below comes from search-result abstracts and snippets. Check those against the primary paper before using them in code or in final text.

## 1. Algorithms for NIRS/SmO2 breakpoints (with formulas)

### Takeaway
No method is standard. The most defensible automated method is segmented (piecewise) linear regression of SmO2 against time or power. It uses 4 knots (start, BP1, BP2, end) and minimizes the sum of squared residuals (SSE). Two other families also exist: Dmax and modified Dmax (mDmax) borrowed from lactate analysis, and rate-based methods (ΔSmO2/Δt per step, or the reoxygenation slope in the rest between steps). Studies that use visual breakpoints agree less well with the reference.

### Cited Findings
- **Segmented regression, 3 segments / 2 breakpoints (Feldmann 2022, Moxy):** "a completely automated segmented regression analysis to minimize the sum of square residuals was used for the SmO2 data; analogous to the method applied by Spencer et al. (2012)." It used four knots: the first and last are the start and end of the test, and the two in between are BP1 and BP2. "The first 60 s of every test were ignored", because abrupt starts produce artefact (6 of 10 running tests had a strong initial drop). — [Feldmann et al. 2022, J Hum Kinet 83:87-97](https://jhk.termedia.pl/Muscle-Oxygen-Saturation-Breakpoints-Reflect-Ventilatory-Thresholds-in-Both-Cycling,158727,0,2.html)
- **Phase model (Bhambhani 2004, as summarized by Feldmann):** Phase 1 is an initial rise or plateau. Phases 2 and 3 form a segmented-linear decline toward a minimum. Phase 4 is post-exercise hyperaemia. BP1 is the phase 1→2 deflection and BP2 is the phase 2→3 deflection. — [Feldmann 2022](https://jhk.termedia.pl/Muscle-Oxygen-Saturation-Breakpoints-Reflect-Ventilatory-Thresholds-in-Both-Cycling,158727,0,2.html)
- **BP2 can deflect either way.** In cycling, BP2 was a positive inflection (levelling off) in 7 of 10 tests and a negative inflection (steeper fall) in 3. In running it was positive in 2 and negative in 5, and 3 running tests showed only one clear BP. The authors suggest the direction may depend on how close SmO2 gets to 0%. — [Feldmann 2022](https://jhk.termedia.pl/Muscle-Oxygen-Saturation-Breakpoints-Reflect-Ventilatory-Thresholds-in-Both-Cycling,158727,0,2.html)
- **Double linear fitting of deoxy[Hb]:** Bellotti et al. 2013 (MSSE 45(6):1208-16) estimated MLSS with "double linear function fitting of deoxyHb during the incremental exercise". — [Bellotti et al. 2013, MSSE](https://journals.lww.com/acsm-msse/Fulltext/2013/06000/Determination_of_Maximal_Lactate_Steady_State_in.26.aspx)
- **Dmax / mDmax applied to NIRS:** Kirby et al. 2021 (n=14, recreationally active) concluded that "neither the Dmax nor mDmax threshold analyses should be used to estimate the LT due to the unreliable detection of the NIRS threshold from session to session". — [PubMed 34055167](https://pubmed.ncbi.nlm.nih.gov/34055167)
- **mDmax definition (lactate):** the reference line starts at "the measurement that precedes an increase of at least 0.4 mmol/L" (Bishop) instead of at the first point. In the lactate data of that study, mDmax had the best repeatability and predictive value. — [Jamnick/PLOS ONE 2018, repeatability of LT concepts](https://journals.plos.org/plosone/article?id=10.1371%2Fjournal.pone.0206846)
- **Comparison of methods on SmO2:** Sendra-Pérez et al. compared mathematical methods (including Dmax and mDmax) for detecting lactate thresholds from muscle-oxygenation data in a graded cycling test. They report that "any method was reliable for determining the first muscle oxygenation threshold when compared with the lactate threshold." — [ResearchGate: comparative analysis of mathematical methods](https://www.researchgate.net/publication/376444960_A_comparative_analysis_of_mathematical_methods_for_detecting_lactate_thresholds_using_muscle_oxygenation_data_during_a_graded_cycling_test); [Univ. Valencia repository](https://roderic.uv.es/bitstreams/50cae74a-5d25-4ce9-bcfe-c8b07b6b8220/download)
- **Speed skaters:** a 2024 study estimated lactate thresholds from SmO2 with modified Dmax among other methods. Inclusion required at least 5 full 3-min loads and final lactate above 8 mmol/L. — [J Clin Med 2024, 13:5340](https://doi.org/10.3390/jcm13175340)
- **Rate method, ΔSmO2/Δt per stage (Batterson et al. 2023):** the SmO2 rate correlated with blood lactate at every muscle site (r about −0.91 to −0.97). "Breakpoints in SmO2 rate were not significantly different from LT1 or LT2 at any muscle sites." — [Batterson et al. 2023, BORIS Bern](https://boris-portal.unibe.ch/items/c6382c5b-886e-4b15-8954-916f8704e435); [ResearchGate](https://www.researchgate.net/publication/371222120_Muscle_oxygen_saturation_rates_coincide_with_lactate-based_exercise_thresholds)
- **Reoxygenation between steps:** in NCAA Division I female rowers, "re-saturation rates [were] calculated as the slope of the first 30s of SmO2 data during each 1-min inter-step rest interval". Breakpoints were then compared with LT1. — [ResearchGate: NCAA D1 female rowers](https://www.researchgate.net/publication/389503575_Monitoring_skeletal_muscle_oxygen_saturation_kinetics_during_graded_exercise_testing_in_NCAA_division_I_female_rowers)
- **End-of-stage values:** Yogev et al. 2023 averaged SmO2 "over the last minute of each stage". With 5-min steps and 1-min passive recovery, test-retest ICC was 0.79-0.92, SEM 5-9% SmO2 and MDC 14-18% SmO2. — [Yogev et al. 2023, Front Sports Act Living](https://www.frontiersin.org/journals/sports-and-active-living/articles/10.3389/fspor.2023.1143393/full)
- **Critical oxygenation:** Feldmann & Erlacher (2021) proposed "critical oxygenation", an SmO2 counterpart to critical power calculated over several workloads and durations. — cited in [Possamai et al. 2024](https://www.termedia.pl/Comparison-of-NIRS-exercise-intensity-thresholds-with-maximal-r-nlactate-steady-state-critical-power-and-rowing-performance,78,51100,0,1.html) and [Sports Med 2022 review, PMC8936169](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC8936169/)
- **Which signal to use:** oxy[heme] is very sensitive to blood-volume changes in superficial tissue. deoxy[heme] reflects oxygenation only when total[heme] is stable, which "is highly suspect during whole-body exercise". SmO2 = oxy/(oxy+deoxy) combines both. — [Feldmann 2022](https://jhk.termedia.pl/Muscle-Oxygen-Saturation-Breakpoints-Reflect-Ventilatory-Thresholds-in-Both-Cycling,158727,0,2.html)

### Inferences
These are standard formulas written out for implementation. They are not quoted from a source.
- **Segmented, 2 breakpoints:** choose t1 < t2 to minimize SSE(t1, t2) = Σ over the 3 segments of (y − ŷ_seg)². The fit can be continuous (hinge basis y = b0 + b1·x + b2·(x−t1)+ + b3·(x−t2)+) or discontinuous. Search the grid of t1 and t2 with a minimum segment length of, for example, 2 stages. Use the x-axis as power (stage means) or time.
- **Dmax on SmO2:** fit a 3rd-order polynomial to SmO2 against power, draw the line L from the first to the last point, and take the BP at argmax of the perpendicular distance |ax + by + c|/√(a²+b²). SmO2 falls, so the sign is inverted relative to lactate. For an SmO2 version of mDmax, start L at the last stage before the first drop greater than a set ΔSmO2. The literature found gives no validated cutoff equivalent to "0.4 mmol". The 14-18% MDC above suggests that small ΔSmO2 cutoffs fall inside the noise.
- **Rate method:** per stage, slope_i = linear-regression slope of SmO2 over the last 60-120 s, in %·min⁻¹. Apply a 2- or 3-segment regression to slope_i against power. BP1 is where the slope turns negative, and BP2 is where it steepens.
- **Recommendation for this project:** use stage means over the final 60 s (this matches the "último minuto avg" idea for HR). Exclude rest periods and the first 60 s of each step. Run segmented regression and the rate method together, and accept a BP only if both methods agree within 1 stage.

### Gaps
- I could not confirm the exact Batterson 2023 formula (sample size, window, stage length), because the full text was not accessible.
- I did not find a validated "baseline − Δ" SmO2 rule (for example, BP1 = first stage with SmO2 below baseline − X%). I also found no peer-reviewed study of log-log or second-derivative methods on SmO2.
- Raleigh et al. 2018 (Int J Exerc Sci 11:391-403) is cited as using a saturation signal, but I could not retrieve its findings.

## 2. Validity and agreement with LT1/LT2, VT1/VT2, MLSS and CP

### Takeaway
Evidence is mixed. BP2 (about LT2/RCP) agrees reasonably well. BP1 is weak or unreliable, and SmO2 BP1 tends to come earlier than VT1. A pooled meta-analysis gives ICC 0.80 for the second threshold and 0.53 for the first, the latter from only 3 studies. Against MLSS and CP in rowing, NIRS breakpoints are not interchangeable. Positive results come mostly from small samples and from groups with ties to the device maker.

### Cited Findings
- **Meta-analysis (Sendra-Pérez et al., Sci Rep 2023, 15 studies):** pooled ICC between NIRS thresholds and ventilatory or lactate thresholds was 0.53 for the first threshold (3 studies only) and 0.80 for the second. — [Sci Rep 2023, s41598-023-39651-z](https://doi.org/10.1038/s41598-023-39651-z); summary in [MedSci 2025 narrative review](https://doi.org/10.3390/medsci14020317)
- **Feldmann 2022 (n=10, Moxy on vastus lateralis, cycling and running, heart-rate bias):** BP1 against VT1 in cycling: mean bias 15.4 ± 7.4 bpm (BP1 earlier). In running: 1.8 ± 5.6 bpm. BP2 against VT2: cycling 9.3 ± 7.8 bpm and running 4.2 ± 7.2 bpm (BP2 earlier). The difference was about one step in power or speed. Left and right legs agreed. Conflict of interest: the first author is a board member and minority shareholder of Fortiori Designs (the maker of Moxy). — [Feldmann 2022](https://jhk.termedia.pl/Muscle-Oxygen-Saturation-Breakpoints-Reflect-Ventilatory-Thresholds-in-Both-Cycling,158727,0,2.html)
- **Fernández-Jarillo et al. 2026 (EJAP, n=12 male national-level triathletes, outdoor TestVAM, vastus lateralis, visual BPs):** ICC(3,1) was 0.18-0.69. BPs occurred at higher speed and heart rate than VTs. Equivalence bounds were ±5 bpm and ±0.5 km/h, and the test failed them. The authors conclude SmO2 BPs "should not be used for determining exercise intensity domains." — [EJAP 2026](https://link.springer.com/article/10.1007/s00421-026-06357-9); [Essex repository PDF](https://repository.essex.ac.uk/43727/1/Visually%20identified%20breakpoints%20in%20muscle%20oxygen%20saturation%20are%20not.pdf). This contradicts the Feldmann 2022 conclusion.
- **Forot et al. 2026 (Exp Physiol, n=52 world-class Nordic skiers and biathletes, 29 male and 23 female, roller-ski treadmill incremental test, sensors on VL, BF, biceps brachii, triceps brachii):** BP1 was unreliable. BP2 against LT2 had heart-rate bias −0.6 bpm [−8.9, 7.8] for VL, +1.3 [−2.8, 4.2] for BF and +1.0 [−7.5, 9.5] for biceps brachii. Triceps brachii "performed poorly". The authors recommend BF and biceps brachii. — [Exp Physiol 2026, EP093311](https://physoc.onlinelibrary.wiley.com/doi/10.1113/EP093311); [PubMed 41674117](https://pubmed.ncbi.nlm.nih.gov/41674117/)
- **Possamai et al. 2024 (rowing, n=14 male rowers, discontinuous INC with 3-min stages and continuous INC with 1-min stages):** CP was 257 ± 39 W. [HHb]-BP was 205 W (3-min) and 207 W (1-min). TSI-BP was 218 W (3-min) and 222 W (1-min). MLSS was 187 ± 26 W. MLSS was lower than TSI-BP in power, with no differences in VO2. "The low level of agreement compromises the use of [HHb]-BP and TSI-BP for estimating MLSS and CP; therefore, these thresholds should not be considered interchangeable." — [Biol Sport 2024;41(2):123-130](https://www.termedia.pl/Comparison-of-NIRS-exercise-intensity-thresholds-with-maximal-r-nlactate-steady-state-critical-power-and-rowing-performance,78,51100,0,1.html)
- **Bellotti 2013 (cycling):** MLSS was accurately detected from the deoxyHb deflection in an incremental test. The mechanism was unexplained. — [MSSE 2013](https://journals.lww.com/acsm-msse/Fulltext/2013/06000/Determination_of_Maximal_Lactate_Steady_State_in.26.aspx)
- **Fontana et al. 2015 (n=118 males, cycling):** good agreement between the deoxy[heme] BP and RCP. **van der Zwaard 2016:** oxy−deoxy difference matched VT1. Both are as cited by Feldmann 2022. — [Feldmann 2022 intro](https://jhk.termedia.pl/Muscle-Oxygen-Saturation-Breakpoints-Reflect-Ventilatory-Thresholds-in-Both-Cycling,158727,0,2.html)
- **Elite cyclists (n=90, Humon Hex):** no difference between the SmO2 BP and LT2 in power or heart rate. — [Thieme IJSM 2022, a-1738-0252](https://www.thieme-connect.com/products/ejournals/html/10.1055/a-1738-0252)
- **Running, Humon Hex:** "does not seem to be useful in determining VT2". — [Front Physiol 2023, 1155037](https://www.frontiersin.org/articles/10.3389/fphys.2023.1155037/full)
- **Batterson 2023:** SmO2-rate BPs did not differ from LT1 or LT2. — [BORIS](https://boris-portal.unibe.ch/items/c6382c5b-886e-4b15-8954-916f8704e435)
- **Commentary:** the physiological basis of NIRS breakpoints is still unclear, so validity should be established before reliability. — [PMC11829915](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11829915/)

### Inferences
- For zoning, an SmO2 BP2 can plausibly be used as a supporting marker for LT2 or VT2. Expect about ±8-10 bpm of individual error, and in cycling BP2 sits about one step below VT2. An SmO2 BP1 should not drive the BP1 heart-rate or power zone on its own. Cross-check it with RPE, HR drift and ventilation.
- NIRS BPs fall between MLSS and CP in rowing, so they mark a "transition region" rather than a single boundary. This fits the user's idea of margin bands (a light/moderate band and a moderate/heavy band) better than single numbers.

### Gaps
- I found no study of SmO2 BPs on the Concept2 SkiErg specifically. Nordic-ski roller-ski data (Forot 2026) is the closest analogue.
- Limits of agreement in watts for most studies were not retrievable without full text.

## 3. Effect of step duration and muscle site

### Takeaway
Steps of at least 3 min let SmO2 reach a quasi-steady state; VL plateaus in about 60-120 s. In rowing, however, 1-min and 3-min stages gave similar NIRS BPs. Muscle site matters a lot: VL and gastrocnemius give different BPs. For skiing and upper-body work, biceps brachii and biceps femoris track LT2, but triceps does not.

### Cited Findings
- Vastus lateralis SmO2 deoxygenates rapidly at step onset and then reaches "a quasi-steady state within 60-120 s". Work steps are "ideally 3 min in duration or longer". SmO2 may "gradually rise at lower intensity, and gradually fall at higher intensity." — [Yogev et al. 2023](https://www.frontiersin.org/journals/sports-and-active-living/articles/10.3389/fspor.2023.1143393/full)
- In rowing, the 3-min and 1-min protocols gave similar BPs: [HHb]-BP 205 vs 207 W and TSI-BP 218 vs 222 W. — [Possamai 2024](https://www.termedia.pl/Comparison-of-NIRS-exercise-intensity-thresholds-with-maximal-r-nlactate-steady-state-critical-power-and-rowing-performance,78,51100,0,1.html)
- Feldmann 2022 used short ramps (30-s running steps, 60-s cycling steps). The authors note that results are "highly subject to protocols chosen". — [Feldmann 2022](https://jhk.termedia.pl/Muscle-Oxygen-Saturation-Breakpoints-Reflect-Ventilatory-Thresholds-in-Both-Cycling,158727,0,2.html)
- Wang et al. 2012 found BPs differed significantly between VL and gastrocnemius in cycling. Adipose tissue thickness (ATT) should be less than half the emitter-detector distance (about 15 mm for Moxy); 4 of 14 participants were excluded for ATT. — [Feldmann 2022](https://jhk.termedia.pl/Muscle-Oxygen-Saturation-Breakpoints-Reflect-Ventilatory-Thresholds-in-Both-Cycling,158727,0,2.html)
- In Nordic skiers, BF and biceps brachii were best for LT2 and triceps brachii was poor. — [Forot 2026](https://physoc.onlinelibrary.wiley.com/doi/10.1113/EP093311)
- Practitioner reports (anecdotal, not peer-reviewed) say triceps SmO2 drops markedly in double poling while the legs stay stable. — [Moxy forum: double-poling](https://forum.moxymonitor.com/post/another-crosscountry-skiing-assessment-doublepoling-8386550); [Muscle Oxygen Training blog](https://www.muscleoxygentraining.com/2018/05/xc-skiing-from-nirs-perspective.html)
- An NCAA rower study used 1-min rests between steps to compute reoxygenation slopes. — [ResearchGate](https://www.researchgate.net/publication/389503575_Monitoring_skeletal_muscle_oxygen_saturation_kinetics_during_graded_exercise_testing_in_NCAA_division_I_female_rowers)

### Inferences
- For the SkiErg, a Moxy on VL is likely to give a weak or odd SmO2 curve, because the legs contribute less. This could explain why SkiErg thresholds from VL look wrong. Biceps brachii or the latissimus/triceps region would be more task-specific, although the triceps evidence is negative.
- The analysis window should be the last 60 s of each step of at least 3 min. Steps of 1-2 min or interval efforts where SmO2 and HR have not plateaued should be excluded. This matches the user's instruction to ignore REST periods and very short intervals.

### Gaps
- I found no head-to-head study of 3 vs 4 vs 6-8 min steps for SmO2 BPs.
- I found no data for latissimus or upper-back sites.

## 4. Constant-load verification bouts with SmO2

### Takeaway
Steady-state behaviour of SmO2 during constant load separates the domains. Below the threshold (heavy domain at most, up to MLSS/CP), SmO2 stabilizes after about 1-2 min or drifts slightly upward. Above it (severe domain), SmO2 keeps falling toward its minimum. Constant-load levels of deoxyHb or StO2 have identified MLSS and CP accurately in some studies.

### Cited Findings
- "For constant-load heavy exercise, the maximal lactate steady state and critical power/speed were determined accurately by measuring the level of deoxygenated hemoglobin or StO2." — [Sports Med review 2022, PMC8936169](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC8936169/) (as quoted in search snippets)
- Within a step, SmO2 rises slightly at low intensity and falls gradually at high intensity. "A higher rate of O2 extraction over delivery will produce falling SmO2." — [Yogev 2023](https://www.frontiersin.org/journals/sports-and-active-living/articles/10.3389/fspor.2023.1143393/full)
- Critical oxygenation (Feldmann & Erlacher 2021) is the SmO2 analogue of CP, built from bouts at several intensities and durations. — cited in [PMC8936169](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC8936169/)
- MLSS (187 W) sat below the NIRS BPs (205-222 W) and CP (257 W) in rowers. — [Possamai 2024](https://www.termedia.pl/Comparison-of-NIRS-exercise-intensity-thresholds-with-maximal-r-nlactate-steady-state-critical-power-and-rowing-performance,78,51100,0,1.html)

### Inferences
- A practical verification rule follows from these findings, but it is not validated. Run 8-10 min at the candidate BP2 power. Compute the SmO2 slope from minute 3 to the end. A slope near 0 (|slope| ≤ about 1%·min⁻¹, which is about 1× SEM over the bout) with HR drift under about 5% suggests the power is at or below the threshold. A continued negative slope, with SmO2 approaching its test minimum, plus rising HR and RPE, suggests the power is above it. Repeat at ±5% power to bracket the threshold. The numeric cutoffs are suggestions only.

### Gaps
- I found no peer-reviewed SmO2-slope cutoff (%·min⁻¹) that formally defines "steady" against "non-steady".

## 5. Open-source code

### Takeaway
The main maintained open-source tool is the R package **mnirs** (Jem Arnold), which reads Moxy files and does processing and kinetics. I did not confirm that it has a dedicated breakpoint function. Generic segmented-regression libraries can be used instead.

### Cited Findings
- mnirs: GitHub [jemarnold/mnirs](https://jemarnold.github.io/mnirs), CRAN version 0.6.5. It imports, processes and analyses mNIRS data and auto-detects Moxy "SmO2 Live" channels. Example Moxy ramp and interval files are included. `analyse_kinetics()` fits oxygenation response kinetics with parametric and non-parametric methods. The README discloses that code-generation tools assisted. — [CRAN mnirs reference manual](https://cran.r-project.org/web/packages/mnirs/refman/mnirs.html); [news](https://cran.r-project.org/web/packages/mnirs/news/news.html); [vignette: reading mNIRS data](https://cran.r-project.org/web/packages/mnirs/vignettes/reading-mnirs-data.html)
- R `segmented` (Muggeo 2008) fits linear or GLM models with one or more breakpoints. — [segmented manual](https://search.r-project.org/CRAN/packages/segmented/segmented.pdf)
- respR `oxy_crit()` (aquatic PCrit) uses broken-stick or segmented methods and can serve as a template. — [respR oxy_crit docs](https://search.r-project.org/CRAN/refmans/respR/html/oxy_crit.html)

### Inferences
- In Python, the `piecewise-regression` package (Muggeo-style iterative method) or `ruptures` can implement the 2-breakpoint SmO2 fit. These were suggested by a search summary and their repositories were not verified here.

### Gaps
- I found no public GitHub repository that implements a validated SmO2 BP1/BP2 algorithm for Moxy data with lactate or VT validation.
- Marco Altini/HRV4Training writings on Moxy were not found. His public work is on HRV and DFA-α1, not NIRS.
