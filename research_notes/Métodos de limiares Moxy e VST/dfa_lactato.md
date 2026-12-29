# DFA-α1 thresholds (HRVT1 = 0.75, HRVT2 = 0.50), their limits, and lactate-curve methods that can be re-used on other signals

> Method note: WebFetch could not reach pmc.ncbi.nlm.nih.gov, journals.plos.org or tandfonline.com from this session (DNS blocked by the session network policy). All findings below come from search-result abstracts and snippets of the cited pages, not from full texts. Where a number could only be seen in a snippet, the note says so. Formulas marked "(standard definition)" are written from the method descriptions in the cited sources. Their exact constants should be checked against the original papers or the `lactater` source code before they go into code.

## 1. DFA-α1: validity of the fixed 0.75 / 0.50 cut-offs vs VT1/VT2 across sports

### Takeaway
At group level, the fixed cut-offs (0.75 for HRVT1, 0.50 for HRVT2) agree well with VT1/VT2 in running and cycling. Meta-analyses report trivial mean bias. For a single athlete, the limits of agreement are wide (about ±10–12 bpm at VT1, and wider at the upper threshold), and between-person spread in the α1 value at VT1/VT2 is 28–40%. In rowing, HRVT2 performs better than HRVT1. No validation study exists for skiing or double poling.

### Cited Findings
- **Origin of the cut-offs.** Gronwald and colleagues (2020) proposed 0.75 and 0.5 as estimates of the aerobic and anaerobic thresholds. 0.75 is the midpoint between correlated (about 1.0) and uncorrelated (about 0.5) beat-to-beat dynamics. — [Gronwald et al. 2020 / update review, ResearchGate](https://www.researchgate.net/publication/343737898_Fractal_Correlation_Properties_of_Heart_Rate_Variability_A_New_Biomarker_for_Intensity_Distribution_in_Endurance_Exercise_and_Training_Prescription); [Physiology International 2026 citing it](https://www.akjournals.com/view/journals/2060/aop/article-10.1556-2060.2026.00932/article-10.1556-2060.2026.00932.xml)
- **Running, HRVT1 (Rogers et al. 2021a, Front Physiol, male recreational runners, treadmill ramp).** VT1 by gas exchange was 39.8 ml/kg/min at 152 bpm. HRVT (α1 = 0.75) was 40.1 ml/kg/min at 154 bpm. ICC was 0.99 for VO2 and 0.96 for HR. The study used Bland-Altman analysis, regression and t-tests. The sample size (often quoted as n = 15) did not appear in the snippets. — [Rogers et al. 2021, Front Physiol (d-nb.info PDF)](https://d-nb.info/1251242855/34); [ResearchGate](https://www.researchgate.net/publication/348049789_A_New_Detection_Method_Defining_the_Aerobic_Threshold_for_Endurance_Exercise_and_Training_Prescription_Based_on_Fractal_Correlation_Properties_of_Heart_Rate_Variability)
- **Running follow-up (2023).** Bland-Altman bias at VT1 was −0.5 ml/kg/min (95% LoA −6.8 to 5.8) and −0.9 bpm (LoA −12.2 to 10.5 bpm). — [PubMed 37916488](https://pubmed.ncbi.nlm.nih.gov/37916488/)
- **Running, HRVT1 and HRVT2.** In recreational runners on a treadmill, intensities at α1 = 0.75 and α1 = 0.50 agreed with VT1 and VT2. — [Rogers et al. 2021, Front Sports Act Living brief report](https://www.frontiersin.org/journals/sports-and-active-living/articles/10.3389/fspor.2021.668812/xml)
- **Cycling in women.** A ramp-cycling study set out to extend HRVT validity to female participants. — [PMC9894976](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC9894976/); [ResearchGate](https://www.researchgate.net/publication/364619430_Validation_of_a_non-linear_index_of_heart_rate_variability_to_determine_aerobic_and_anaerobic_thresholds_during_incremental_cycling_exercise_in_women). The exact numbers were not retrieved.
- **Cycling, 4-min step test in males.** HRVT2 agreed better with LT2/VT2 (smaller mean bias for power and VO2), but the limits of agreement were wide. — [PMC12910119](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12910119/)
- **Rowing (Held et al. 2025, Eur J Sport Sci).** HRVT2 vs LT2 (HR): MD −1 ± 8 bpm, p = 0.526, ICC 0.64, SEM 5 bpm, LoA 13 bpm. In power: HRVT2 LoA 35 W and MDC 16 W, vs HRVT1 LoA 46 W and MDC 32 W. HRVT1 differed significantly from LT1 and agreed poorly with it. Test-retest CV was 11.5% for HRVT1 and 5.9% for HRVT2 (ICC 0.83 and 0.93). HRVT1 variability was larger than the smallest worthwhile change. The authors say the 0.75/0.5 cut-offs were "directly adopted" from running and cycling and need rowing-specific validation. They also say a fixed 0.75 "does not account for individual variation in autonomic regulation patterns." The sample size was not visible in the snippets. Another snippet gives ±18 bpm for some comparison; it is not clear which. — [Held et al. 2025, Wiley](https://onlinelibrary.wiley.com/doi/10.1002/ejsc.70054); [PubMed 40922414](https://pubmed.ncbi.nlm.nih.gov/40922414/); [PMC12417567](https://pmc.ncbi.nlm.nih.gov/articles/PMC12417567/)
- **Swimming, cycling and running (Physiology International, 2026).** Mean α1 at VT1 and VT2 was numerically close to 0.75 and 0.50. Between-person CV was 27.9–39.7% across modality and threshold, highest for swimming at VT1. The authors conclude that the correspondence is "descriptive group-level", "rather than individual-level validity". — [Physiology International 2026](https://www.akjournals.com/view/journals/2060/aop/article-10.1556-2060.2026.00932/article-10.1556-2060.2026.00932.xml); [PubMed 42879206](https://pubmed.ncbi.nlm.nih.gov/42879206/)
- **Systematic review (Kaufmann et al. 2023, Sports Med Open 9:59).** HRVTlow and HRVThigh show small systematic bias but relatively wide LoA, especially for HR, power and speed at the higher threshold. HRVThigh vs LThigh agreed least. Agreement "strongly varies with the chosen reference method". — [Kaufmann et al. 2023](https://sportsmedicine-open.springeropen.com/articles/10.1186/s40798-023-00607-2)
- **Meta-analysis (Tanner et al. 2024, Sports Med Open 10:109).** 50 studies, 1160 subjects. HRVT1 vs LT1/VT1: SMD 0.08 (95% CI −0.04 to 0.19, n = 22). The authors say HRVTs "might thus serve as surrogates". — [Tanner et al. 2024](https://sportsmedicine-open.springeropen.com/articles/10.1186/s40798-024-00768-8); [PubMed 39379776](https://pubmed.ncbi.nlm.nih.gov/39379776/)
- **Upper-body work and skiing.** A 2024 agreement study notes that validation has been done mostly in running, and that rowing, swimming and similar modes "could have high interference in the ECG signal quality due to upper body activity". — [medRxiv 2024 (commercial algorithm validation)](https://www.medrxiv.org/content/10.1101/2024.08.14.24311967.full.pdf). No DFA-α1 threshold study for cross-country skiing, double poling or SkiErg was found.
- **A 2023 preprint view.** α1 values "may provide an indication of the physiological perturbation caused by incremental exercise … [but] may not necessarily provide an accurate indication of exercise thresholds". — [medRxiv 2023.12.19](https://www.medrxiv.org/content/10.1101/2023.12.19.23300234v1.full.pdf)

### Inferences
- With mean bias near 0 but individual LoA of about ±10–13 bpm, a fixed-cut-off HRVT should be shown as a **band** (for example HRVT ± 5–6 bpm, which is about the SEM) and not as a single line.
- HRVT2 (0.50) is more repeatable than HRVT1 in rowing (CV 5.9% vs 11.5%). For a multi-sport dashboard, HRVT2 is probably the more robust of the two. HRVT1 needs confirmation from another marker (lactate, VT, RPE, SmO2).
- For SkiErg or skiing, apply the cut-offs only provisionally. There is no validation, the signal comes from upper-body work, and breathing locks to the poling rhythm (see section 3).

### Gaps
- Sample sizes of Rogers 2021a, the women-cycling study and Held 2025 could not be read (full texts were blocked).
- No published reports were found of α1 "staying near 1.0 in rowing" or "dropping very low in upper-body/ski exercise". This remains anecdotal and unconfirmed.

## 2. Bias by sex and fitness, and how to individualize the cut-offs

### Takeaway
Disagreement between the fixed cut-offs and the ventilatory thresholds depends on sex and fitness. Bias is larger in males. DFA-α1 overestimates the threshold at low cardiorespiratory fitness (CRF) and underestimates it at high CRF. Individualization options with some evidence:
- Rogers 2024's "midpoint" cut-off: (early-ramp max α1 + 0.5) / 2.
- Calibrating against a lab or lactate test: use the α1 value seen at the measured threshold for that athlete, or read HR/power at that α1 from the α1-vs-HR/power regression.

### Cited Findings
- **Sex and CRF (J Sports Sci 2024).** Disagreement depended on sex and fitness: higher mean bias in males, thresholds overestimated by DFA-α1 at lower CRF and underestimated at higher CRF. The authors say validity "is questionable" and recommend fitness-based corrections. — [J Sports Sci 2024, doi 10.1080/02640414.2024.2421691](https://www.tandfonline.com/doi/full/10.1080/02640414.2024.2421691). Sample size and correction equations were not retrieved.
- **Individualized "midpoint" (Rogers et al. 2024, IJSPP 19 suppl 1, "Improving the Agreement Between the First HRV Threshold and the Gas-Exchange Threshold").** HRVT1c = α1 halfway between the early-ramp maximum and 0.5. Example: mean max α1 of 1.5 gives HRVT1c near 1.0. VO2 and HR at HRVT1c matched the GET better than the fixed 0.75. A secondary summary reports n = 14. A 2025 paper words the definition as "the highest DFA-α1 value at the start of the linear drop". The 2024 method "has not yet been independently validated against lactate thresholds." — [ResearchGate abstract](https://www.researchgate.net/publication/384482656_Improving_the_Agreement_Between_the_First_Heart-Rate-Variability_Threshold_and_the_Gas-Exchange_Threshold); [Held et al. 2025](https://onlinelibrary.wiley.com/doi/10.1002/ejsc.70054); [Muscle Oxygen Training, Sept 2024 (blog)](https://www.muscleoxygentraining.com/2024/09/)
- **Altini's revised view.** "The universal threshold of 0.75 does not identify the aerobic threshold with reasonable accuracy at the individual level." Breathing can move α1 by up to about 0.4 during a constant effort, while the whole aerobic-to-anaerobic span is only about 0.25. — [Marco Altini blog, "Updated view on HRV analysis during exercise and DFA alpha 1"](http://www.marcoaltini.com/www.marcoaltini.com/blog/updated-view-on-hrv-analysis-during-exercise-and-dfa-alpha-1)
- **How HRVT is computed in Rogers' work.** HRVT = the VO2, HR or power at which α1 reaches 0.75, found on the α1-vs-time or α1-vs-HR/power relation during a ramp. This applies to the cardiac population and to runners. — [Rogers et al. 2021, JCM, PubMed 34575188](https://pubmed.ncbi.nlm.nih.gov/34575188/)
- **Runalyze.** Implements an improved α1 estimate and aerobic-threshold estimation from training sessions (regression of α1 against HR). — [Runalyze: aerobic threshold estimation](https://blog.runalyze.com/features/aerobic-threshold-estimation-based-on-hrv/); [Runalyze: improved α1 estimation](https://blog.runalyze.com/features/hrv-improved-estimation-of-dfa-alpha1-values/)

### Inferences
Suggested individualization order for the app:
1. If a lactate, VT or VST/Moxy test exists for a modality, take the athlete's own α1 at that measured threshold and use it as the personal cut-off for that modality.
2. If not, use Rogers' midpoint: (max α1 in the first ramp stages + 0.5) / 2.
3. Fall back to 0.75 / 0.50 only as the last option, and show a ±1 SEM band.

Fit α1 against HR (and power) with linear regression over the falling segment only, roughly α1 from 1.0 to 0.4, and invert the fit at the chosen cut-off. This is less noisy than taking the first crossing of 0.75.

Because DFA-α1 overestimates the threshold at low CRF and underestimates it at high CRF, a user who over-performs on an "easy" day will look fitter. This matches the user's concern about thresholds coming out too high.

### Gaps
- The exact correction equations for sex and CRF (J Sports Sci 2024) were not visible.
- No peer-reviewed source was found that formally validates the regression-and-invert procedure against a single-crossing method. It is described only in practitioner tools (Altini notebook, Runalyze).

## 3. Artifacts, window length, step duration, breathing-locomotor coupling

### Takeaway
Keep artifacts below about 3% (reject above 5%). Use a 2-min window recomputed every 5 s. Because α1 needs about 2 min of data, stages must be long enough, or the window must sit inside a steady part of the stage. Breathing frequency and patterns locked to stroke or poling rhythm can shift α1 by an amount larger than the whole threshold span. This is the main plausible reason rowing and SkiErg values look odd.

### Cited Findings
- **Artifact levels (Rogers et al. 2021b, Sensors).** Missed beats were deleted at random at 1%, 3% and 6%. Bias was negligible at 1–3% with Kubios automatic or medium correction, and larger and proportional at 6% with the threshold method. α1 near 1 is barely affected; values near 0.5 are moderately affected; most bias is below 0.5. HRVT changed little even at 6%. — [Sensors 2021 (Semantic Scholar PDF)](https://pdfs.semanticscholar.org/8e7c/3e0b25fcddef870ad7ff80d49fc9ffd416f6.pdf); [Front Physiol 2022 review](https://www.frontiersin.org/journals/physiology/articles/10.3389/fphys.2022.879071/full)
- **Rejection rule and window.** The Frontiers brief report rejects data with more than 5% artifact and uses 2-min windows recomputed every 5 s (HRV Logger "workout mode"). — [Front Sports Act Living 2021](https://www.frontiersin.org/articles/10.3389/fspor.2021.668812/full); [PDF](https://www.frontiersin.org/journals/sports-and-active-living/articles/10.3389/fspor.2021.668812/pdf). Practitioner FAQs use 3% as the stricter limit. — [Muscle Oxygen Training FAQ](https://www.muscleoxygentraining.com/2021/01/dfa-a1-and-exercise-intensity-faq.html)
- **Breathing effect.** Controlled 0.1 Hz breathing changes α1 together with LF/(LF+HF) (r = 0.73), so breathing pattern alone moves α1. — [Francis et al. 2002, J Physiol, PubMed 12122157](https://pubmed.ncbi.nlm.nih.gov/12122157/)
- **Respiratory frequency during running.** In female and male long-distance runners, α1 stayed stable across marathon-pace intervals, and ECG-derived respiratory frequency was validated against a metabolic cart. — [Gronwald et al. 2025, Physiol Rep, PMC11792992](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11792992/)
- **Upper-body locomotor-respiratory coupling.** It has been studied little. It is unknown how heavy thoracic muscle loading (arm cranking) affects coupling, and cadence changes it. — [PMC5313582](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC5313582/)
- **Step duration and protocol.** Jamnick et al. (2018) show that GXT stage length changes threshold values for lactate methods (see section 5). For DFA-α1, the 4-min step-test cycling study still found wide LoA. — [PMC12910119](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12910119/)

### Inferences
- Rowing and SkiErg lock breathing to the stroke: 1–2 breaths per stroke at about 20–36 strokes/min. This forces a strong periodic RSA component, which could hold α1 up near 1 or push it down depending on the frequency. This is a hypothesis; no study has tested it.
- Practical rule for the app: also log breathing rate (the VST respiration channel, or ECG-derived) together with α1, and flag windows where breathing rate locks to cadence.
- Do not evaluate α1 during REST periods or intervals shorter than the 2-min window plus HR on-kinetics (about 3 min in total). This agrees with the user's own rule.

### Gaps
- No study tests stroke-rate-locked breathing against α1 in rowing or skiing.
- No direct study was found on how step duration changes DFA-α1 thresholds.

## 4. Open-source code for DFA-α1

### Takeaway
The reference implementation is Altini's Colab notebook (linked from the Rogers/Altini Frontiers paper). Several Python ports and tools build on it.

### Cited Findings
- **Altini notebook.** `hrv_thresholds.ipynb`, cited in the Frontiers paper as the open-source implementation. — [github.com/marcoalt/Colab/blob/main/hrv_thresholds.ipynb](https://github.com/marcoalt/Colab/blob/main/hrv_thresholds.ipynb); [Frontiers 2021](https://www.frontiersin.org/journals/sports-and-active-living/articles/10.3389/fspor.2021.668812/xml)
- **pgalko.** Computes α1 per activity and finds HR at α1 = 0.75. — [pgalko/Aerobic_Threshold_Estimation_from_DFA_Alpha1](https://github.com/pgalko/Aerobic_Threshold_Estimation_from_DFA_Alpha1)
- **Tommycode3/fractal-threshold.** CLI that reads FIT/RR files and outputs 0.75 and 0.50 thresholds. Its README notes the threshold mapping is not verified, because no gas-exchange data were available. — [Tommycode3/fractal-threshold](https://github.com/Tommycode3/fractal-threshold)
- **General DFA code.** pyHRV nonlinear module (returns α1) — [pyHRV docs](https://pyhrv.readthedocs.io/en/latest/_pages/api/nonlinear.html); pickus91/HRV DFA.py — [GitHub](https://github.com/pickus91/HRV/blob/master/DFA.py); JavaScript DFA port — [noduslabs/dfa](https://github.com/noduslabs/dfa)
- **Golden Cheetah.** A DFA-α1 chart script adapted from Altini's work. — [Google Groups thread](https://groups.google.com/g/golden-cheetah-users/c/-uJoz99SqT8)

### Inferences
- noduslabs/dfa is the JavaScript port, so it suits a browser dashboard. Use Altini's notebook as the reference for detrending and box sizes: n = 4–16 beats for α1.

### Gaps
- FatMaxxer (Android) and AI Endurance repositories were not surfaced in searches. No URLs are confirmed.

## 5. Lactate-curve threshold methods: algorithms, fitting and validity vs MLSS and LT1

### Takeaway
No single method is universally valid. Traditional Dmax and OBLA at 4 mmol did not estimate MLSS. The best MLSS estimate in Jamnick 2018 was the log-log-anchored modified Dmax from 4-min stages (MD 1.1 W, ICC 0.96). For LT1, log-log and Bsln+0.5 mark the "first rise" and sit well below MLSS. Bsln+0.5 is the most stable when one stage is left out (median change 1.7%). LTP1 is the least stable (23%).

### Cited Findings and algorithms

**Dmax (Cheng et al. 1992, Int J Sports Med 13:518).**
- Fit a 3rd-order polynomial to lactate vs intensity. Draw a line from the first point to the last point. The threshold is the point on the curve with the maximum perpendicular distance to that line. — [Cheng 1992 PDF, Thieme](https://www.thieme-connect.com/products/ejournals/pdf/10.1055/s-2007-1021309.pdf); [Forsyth et al. 2017](https://eprints.staffs.ac.uk/3017/1/__crwnshr3_staffj_jjf1_Research_Veteran%20Dmax_Forsyth%20et%20al.%202017%20Dmax%20vets%20fulltext206.pdf)
- Computation (standard definition): with f(x) = ax³ + bx² + cx + d and a line of slope m = (y_n − y_0)/(x_n − x_0), the distance f(x) − line(x) is largest where f′(x) = m. Solve 3a·x² + 2b·x + c − m = 0 and keep the root inside [x_0, x_n].

**Modified Dmax (Bishop et al. 1998).**
- Same as Dmax, but the line starts at the stage just before the first rise in lactate greater than 0.4 mmol/L. — [lactater reference](https://search.r-project.org/CRAN/refmans/lactater/html/lactate_threshold.html); [lactate.io methods](https://lactate.io/methods)

**Exponential Dmax.**
- Fit an exponential, a·e^(b·x) (or a + b·e^(c·x)), via log-linearization, then apply the Dmax rule. — [lactate.io methods](https://lactate.io/methods); [the-scientists-notebook](https://www.the-scientists-notebook.com/lactate-threshold/)

**Log-log (Beaver, Wasserman & Whipp 1985).**
- Take log(lactate) against log(intensity). Fit two linear segments; the breakpoint is the threshold (LT1, "first rise"). In `lactater`, log-log uses a fixed 3rd-order polynomial step together with segmented regression. — [lactater docs](https://search.r-project.org/CRAN/refmans/lactater/html/lactate_threshold.html); [lactater manual PDF](https://cran.r-project.org/web/packages/lactater/lactater.pdf)
- Breakpoint selection (standard definition): try each candidate breakpoint and pick the one that minimizes total RSS of the two regressions.

**Log-Poly-ModDmax and Log-Exp-ModDmax (Jamnick 2018).**
- Dmax where the line starts at the log-log breakpoint and ends at the last point, with a polynomial or exponential fit. — [lactate.io](https://lactate.io/methods); [lactater manual](https://cran.r-project.org/web/packages/lactater/lactater.pdf)

**Bsln+ (baseline + 0.5 / 1.0 / 1.5 mmol).**
- The intensity where the fitted curve exceeds baseline lactate by a fixed amount. `lactater` reports "Bsln + 0.5" and similar. — [lactater](https://fmmattioni.github.io/lactater/)
- Standard definition, not confirmed in a primary source here: baseline = the lowest or first-stage value, or the resting value. Then solve f(x) = baseline + Δ.

**OBLA (fixed concentrations).**
- The intensity where the fitted curve reaches a fixed value (2.0 / 2.5 / 3.0 / 3.5 / 4.0 mmol/L). — [lactater](https://search.r-project.org/CRAN/refmans/lactater/html/lactate_threshold.html)

**LTP1 / LTP2 (Hofmann et al. 1997; piecewise linear).**
- LTP1 is the first rise above resting levels. LTP2 is the second breakpoint, where accumulation accelerates. They come from a 3-segment linear regression. — [lactater reference](https://search.r-project.org/CRAN/refmans/lactater/html/lactate_threshold.html); [lactater manual](https://cran.r-project.org/web/packages/lactater/lactater.pdf)

**Jamnick, Botella, Pyne & Bishop (2018, PLoS ONE 13(7):e0199794).**
- MLSS was 264 ± 39 W, defined as the highest intensity with a lactate rise below 1.0 mmol/L between minutes 10 and 30.
- Traditional Dmax and OBLA 4.0 mmol/L were not valid estimates of MLSS. Log-Poly-ModDmax from 4-min stages (GXT4) was best: MD 1.1 W, ICC 0.96.
- A secondary source reports classic ModDmax at 2.9 W and ICC 0.91, and puts log-log 53–68 W and Dmax (4-min) 19–49 W below MLSS.
- A fragmented reprint suggests OBLA 3.0 mmol/L was also valid. This is unconfirmed.
- Sources: [PubMed 30059543](https://pubmed.ncbi.nlm.nih.gov/30059543/); [PLoS ONE](https://journals.plos.org/plosone/article?id=10.1371%2Fjournal.pone.0199794); [VU repository PDF](https://vuir.vu.edu.au/37432/1/Manipulating%20graded%20exercise%20test%20variables%20affects%20the%20validity%20of%20the%20lactate%20threshold%20and%20[Formula:%20see%20text].pdf); secondary figures from [lactatethreshold.online](https://www.lactatethreshold.online/methods)

**Other evidence.**
- **ModDmax in young male athletes.** It overestimated MLSS by 31.7 W. This is a different study from Jamnick. — [ResearchGate](https://www.researchgate.net/publication/328822936_Modifications_of_the_Dmax_method_in_comparison_to_the_maximal_lactate_steady_state_in_young_male_athletes)
- **Spread between variants.** In one ExPhyLab example, LT2 estimates ranged from about 216 to 323 W across Dmax variants. — [upsidestrength](https://upsidestrength.com/blog/lactate-threshold-interpretation/)
- **Stability (lactater leave-one-stage-out analysis on cycling tests).** Median change: Bsln+0.5 = 1.7%, Log-Poly-ModDmax = 8.6%, LTP1 = 23%. — [lactater zones article / docs](https://fmmattioni.github.io/lactater/articles/zones.html)
- **Sensitivity to training.** After MICT, Bsln+ and OBLA were most sensitive to fitness change. After HIIT, LTP2 and ModDmax were. — [German Sport University Cologne](https://fis.dshs-koeln.de/en/publications/the-sensitivity-of-lactate-threshold-methods-to-changes-in-fitnes/)
- **Faude et al. 2009 review.** It catalogued 25 threshold concepts in three groups: first rise above baseline (LT1-type), fixed concentrations, and MLSS-oriented or distinct change (LT2-type). — [Semantic Scholar](https://www.semanticscholar.org/paper/Lactate-Threshold-Concepts-Faude-Kindermann/33c8cd1e38cc74d5b9468ae1143f26750b04fd1d)
- **Rowing.** A 2025 systematic review covers lactate thresholds vs 2000 m ergometer performance. — [PMC11871166](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11871166/)

### Inferences
**Re-using these methods on other signals (SmO2/Moxy, VE or breathing rate from VST, HR):**
- **Dmax family and Bsln+.** These work on any monotone curve. For SmO2, which falls, invert the signal (use 100 − SmO2 or −SmO2) before fitting. "Baseline + Δ" becomes "baseline − Δ%".
- **Log-log and the 2- or 3-segment piecewise fit (LTP1/LTP2).** These are the natural tools for SmO2 or VE "breakpoints". This is the same idea as the published "SmO2 breakpoint" and VT segmented-regression methods.
- **Fitting.** Use a 3rd-order polynomial for Dmax-type methods, an exponential for Exp-Dmax, and segmented linear regression for log-log and LTP.

**Which method fits which threshold:**
- LT1 / bottom of the zone: log-log, or Bsln+0.5 (the most stable).
- LT2 / MLSS / top of the zone: ModDmax or Log-Poly-ModDmax, with stages of at least 4 min.
- Avoid OBLA 4 mmol and plain Dmax for MLSS.

**Data to use.** Use the mean of each stage's last minute (steady part) as the data point. Do not use peaks.

### Gaps
- Exact constants (Bishop's 0.4 mmol rule as implemented, the exponential model form used by `lactater`) and the full Jamnick results table (all methods × GXT durations, sample size) could not be read, because PLoS was blocked. Jamnick 2018's sample size was not confirmed.
- Hofmann's original LTP algorithm details (piecewise regression constraints) were not retrieved.

## 6. Combining markers and using threshold zones instead of points

### Takeaway
The literature points away from single-point thresholds and toward domains or ranges. Jamnick 2020 proposes prescribing intensity by exercise domain (moderate, heavy, severe), anchored by LT1/GET/VT1 and LT2/MLSS/CP. HRV-derived thresholds have small bias but wide individual LoA. A transition band spanning several markers is the defensible output.

### Cited Findings
- **Jamnick et al. 2020, Sports Med 50:1729–1756, "An Examination and Critique of Current Methods to Determine Exercise Intensity".** There is no agreed framework for construct validity. Methods should be judged by whether they produce disturbances consistent with the moderate, heavy and severe domains. There is some evidence that LT1, GET and VT separate moderate from heavy. Prescribing relative to maximal anchors (%HRmax, %VO2max) is not recommended. — [Google Scholar record, doi 10.1007/s40279-020-01322-8](https://scholar.google.com/scholar_lookup?title=An+examination+and+critique+of+current+methods+to+determine+exercise+intensity&author=N.+A.+Jamnick&publication_year=2020&journal=Sports+Medicine&pages=1729-1756&doi=10.1007%2Fs40279-020-01322-8); [Jamnick thesis](https://vuir.vu.edu.au/40459/7/JAMNICK%20Nicholas-thesis-Redacted.pdf)
- **Kaufmann 2023.** Agreement depends on the reference method, which supports reporting ranges across methods. — [Sports Med Open 2023](https://sportsmedicine-open.springeropen.com/articles/10.1186/s40798-023-00607-2)
- **lactater.** Builds training zones from several thresholds at once. — [lactater zones vignette](https://fmmattioni.github.io/lactater/articles/zones.html)

### Inferences
Proposed consensus scheme for the dashboard. These are inferences, not validated procedures.
- **Lower edge of the BP1 margin:** the lowest of the BP1 candidates (log-log or Bsln+0.5 on lactate, the SmO2 first breakpoint, HRVT1, the VE/breathing-rate first break, RPE about 3–4 of 10).
- **Upper edge of the BP1 margin:** the median of those candidates.
- **BP2 margin:** from the median to the highest of the BP2 candidates (ModDmax, HRVT2, the SmO2 second breakpoint or plateau, the VE/breathing-rate second break, RPE about 6–7).
- **Weighting:**
  - Give more weight to markers with lower test-retest CV (HRVT2 5.9% vs HRVT1 11.5%; Bsln+0.5 more stable than LTP1).
  - Give less weight to modalities without validation (SkiErg, rowing HRVT1).
  - Drop markers whose windows had more than 3–5% artifact.
- **Disagreement check:** flag cases where markers disagree by more than about the LoA (for example more than 10 bpm or more than 30 W).

### Gaps
- No peer-reviewed formal consensus or weighting algorithm for multi-marker thresholds was found. The scheme above is a design proposal.
