# Threshold detection from breathing rate (fR) and heart-rate behaviour (deflection, drift, decoupling), plus RPE anchors

Research note. Access caveat: full texts on pmc.ncbi.nlm.nih.gov, mdpi.com and www.frontiersin.org could not be fetched in this session (hosts not allowed by the network). Findings below come from search-engine abstracts/indexed excerpts of those papers plus pages that could be read. Numbers should be re-checked in the full text before being used as hard cut-offs in code.

## 1. Respiratory frequency (fR) as a marker of VT1/VT2 and of effort

### Takeaway
fR is the ventilatory variable most tightly linked to perceived effort (RPE), responds within seconds to workload changes (useful in intervals where HR and VO2 lag), and shows a disproportionate rise from ~VT1 and a second, steeper acceleration that drives the respiratory compensation point (~VT2). Breakpoints are usually found with piecewise (bi/tri-segment) linear regression or with the second derivative of a polynomial fit; wearable ECG/RR-derived fR is good at group level but individual errors can be several breaths/min.

### Cited Findings
- Nicolò, Massaroni & Passfield (2017, Front Physiol perspective): fR is "a strong marker of effort", more strongly associated with RPE than HR, VO2 or blood lactate across many exercise paradigms; its time course in incremental exercise resembles blood lactate; the "disproportionate and progressive increase in fR, which begins with attainment of VT1, may be used as a practical non-invasive method for estimating the ventilatory thresholds" (threshold claim rests on Cross et al. 2012) — [Frontiers 2017](https://www.frontiersin.org/articles/10.3389/fphys.2017.00922/full); [PMC5732209](https://pmc.ncbi.nlm.nih.gov/articles/PMC5732209)
- Same perspective: during HIIT, fR responds rapidly to work/recovery alternation, whereas VO2 and HR do not respond abruptly to such changes — [Frontiers 2017](https://www.frontiersin.org/articles/10.3389/fphys.2017.00922)
- Nicolò et al. 2014 (PLoS ONE, n = 14 competitive cyclists, continuous vs intermittent isoeffort/isotime protocols): nearly perfect fR–RPE relationship in all protocols; "during intermittent exercise respiratory frequency reflects physiological strain better than oxygen uptake, heart rate and blood lactate" — [PMC3988078](https://pmc.ncbi.nlm.nih.gov/articles/PMC3988078); [DOAJ](https://doaj.org/article/8afac7c580154db38353c923e3371cdc)
- Nicolò, Marcora, Bazzucchi & Sacchetti 2017 (Exp Physiol 102:934–949): during HIIT fR (not tidal volume) responds rapidly and proportionally to workload changes and is dissociated from metabolic markers; tidal volume is mainly regulated by metabolic stimuli, fR by "fast inputs" (central command/muscle afferents) — [Physiol Rep 2018 review, PMC6215760](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6215760/); [KAR Kent](https://kar.kent.ac.uk/62585)
- Sacchetti & Felici group (Front Physiol 2023): fR is a marker of physical effort and sensitive to changes in exercise tolerance — [Frontiers 2023](https://www.frontiersin.org/journals/physiology/articles/10.3389/fphys.2023.1226421/pdf)
- Eur J Appl Physiol 2024 (graded cycling, V-slope vs low-cost fR breakpoint method): the second acceleration in ventilation (RCP/VT2) is primarily driven by a much faster increase in fR, termed "fRT2" — [Springer 10.1007/s00421-024-05520-4](https://link.springer.com/10.1007/s00421-024-05520-4)
- Eur J Appl Physiol 2011 (cycling): in a subset of participants two separate accelerations in fR were observed during incremental work, both with small limits of agreement vs gas-exchange thresholds (i.e. not everyone shows two clear fR breakpoints) — [Springer 10.1007/s00421-011-2055-4](https://link.springer.com/content/pdf/10.1007/s00421-011-2055-4.pdf)
- Caveat: in wheelchair athletes with SCI, continuous (no-breakpoint) models fit respiratory data better than breakpoint models, i.e. breakpoints may not always exist — [PMC8664409](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC8664409/)
- Breakpoint method in practice: double or multi-linear regression with the intersection taken as threshold (patent description of VT determination) — [USPTO 9855007](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/9855007)
- Rogers, Schaffarczyk & Gronwald 2023 (Sensors 23:1973; n = 21, incremental cycling ramp): ECG-derived respiration (EDR) threshold computed from the second derivative of a 6th-order polynomial fit of fR vs time/HR; DFA-a1 threshold and EDR threshold each had only moderate agreement with gas-exchange VT individually; the "combined" threshold was the mean HR of both. Mean VT1 ≈ 141 bpm vs DFA-a1 threshold ≈ 152 bpm in the indexed excerpt; Pearson r with VT1 0.83 / 0.78 / 0.84 for the compared methods — [DOAJ](https://doaj.org/article/05bb4b5fee4141548dbcd34510715553); [Crossref](https://api.crossref.org/works/10.3390%2FS23041973); [PMC9967516](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC9967516/)
- Rogers, Schaffarczyk & Gronwald 2022 (Sensors 22:7156; n = 21 women and men, cycling ramp to failure, Kubios HRV Premium fR): Polar H10 RR-derived fR r = 0.85 vs gas exchange, max bias ≈ −3.9 br/min, LoA ≈ +8.2 to −16.0 br/min; Movesense Medical ECG r = 0.95, bias ≈ −2.0, LoA ≈ +6.1 to −10.0 br/min; authors judged it practically useful during endurance exercise — [PubMed 36236256](https://pubmed.ncbi.nlm.nih.gov/36236256/); [PMC9573071](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC9573071/)
- Wearable respiratory sensor (npj Digital Medicine 2024): estimated ventilatory thresholds in 17 adults on ramp tests, then applied to 107 recreational athletes in the field — [npj Digit Med 2024](https://link.springer.com/10.1038/s41746-024-01191-9)
- HRV-threshold meta-analysis (Sports Med Open 2024): HF-band peak frequency (fHF) correlates well with breathing frequency; HRV-derived thresholds showed trivial standardised differences vs reference thresholds (excerpt truncated) — [Sports Med Open 2024](https://sportsmedicine-open.springeropen.com/articles/10.1186/s40798-024-00768-8)
- Garmin: respiration during activities requires an RR-transmitting chest strap (HRM-Pro/Run/Tri/Dual); no published Garmin validation of exercise respiration rate was found; user reports of gaps/spikes — [the5krunner](https://the5krunner.com/garmin-features/physiology/respiration-rate/); [Garmin forum](https://forums.garmin.com/outdoor-recreation/outdoor-recreation/f/fenix-7-series/315918/respiration-rate-during-activity); [Garmin forum accuracy thread](https://forums.garmin.com/sports-fitness/running-multisport/f/forerunner-945/162625/accuracy-of-garmin-derived-respiratory-rate)

### Inferences
- For an incremental step test: smooth fR per stage (use last 60 s of each stage, not peaks), plot fR vs power and vs HR, fit a 3-segment piecewise linear model; breakpoint 1 ≈ VT1, breakpoint 2 (steep fR rise) ≈ VT2/RCP. Accept a breakpoint only if it improves fit meaningfully; otherwise report "no clear breakpoint".
- Because fR tracks RPE and reacts fast, it is a better intra-interval marker than HR for short intervals where HR has not reached steady state (consistent with the user's rule of excluding REST and very short intervals from HR analysis).
- Polar H10 RR-derived fR has LoA of up to ~±12 br/min individually: use it as a trend/breakpoint shape signal, not absolute values; average across a stage.
- Combining DFA-a1 HR threshold with fR threshold (mean of the two) is the published approach to improve robustness (Rogers 2023).

### Gaps
- Exact accuracy of combined DFA-a1 + EDR thresholds (bias/LoA) not retrieved (full text blocked).
- No validation of Garmin's exercise respiration metric found.
- Typical absolute fR values at VT1/VT2 (br/min) were not retrieved from primary sources.
- Marco Altini/HRV4Training blog index did not list fR-threshold posts; substack archive not searched.

## 2. Locomotor-respiratory coupling (rowing, SkiErg) and impact on fR and DFA-a1

### Takeaway
In rowing, breathing entrains to stroke rate at integer ratios (most often 2 breaths per stroke), so fR on an erg partly reflects stroke rate rather than metabolic drive; RR-derived fR and DFA-a1 may be biased by this. No validation of DFA-a1 or fR thresholds on rowing or SkiErg ergometers was found.

### Cited Findings
- Siegmund et al. 1999: 8 of 11 varsity male rowers entrained ventilation at integer multiples of stroke rate in a 2000 m erg test; 2:1 most common; ventilation impaired at stroke finish rather than catch — [Ventilation and locomotion coupling in varsity male rowers](https://acnpsearch.tweb-dev.unibo.it/singlejournalindex/63542965)
- Steinacker, Both & Whipp 1993 (Int J Sports Med): stroke frequency and breathing frequency rose together; all subjects entrained — [Thieme](https://www.thieme-connect.de/products/ejournals/pdf/10.1055/s-2007-1021217.pdf)
- Daffertshofer, Huys & Beek 2004: modelling of rowing data; effective lung volume explains frequency/phase locking — [Biol Cybern](https://link.springer.com/doi/10.1007/s00422-004-0462-x)
- Fabre et al. 2007: acute hypoxia raised ventilation/fR but did not change degree of coordination (~20%) at moderate rowing intensity; neuro-mechanical drive outweighs chemoreceptor input — [JSSM](https://www.jssm.org/jssm-06-526.xml-Fulltext)
- The rowing stroke elicits large beat-to-beat fluctuations in cardiac stroke volume (Aalborg project) — [AAU](https://projekter.aau.dk/projekter/files/306184166/Article_10105.pdf)
- DFA-a1 VT1 validations found were on treadmill/cycling; missed-beat artifact <5% had minimal effect on DFA-a1/HRVT1 with Kubios automatic correction — [Front Physiol 2020](https://www.frontiersin.org/articles/10.3389/fphys.2020.596567/full)

### Inferences
- On Row and SkiErg, fR breakpoints may track stroke-rate changes; analyse fR together with stroke rate (fR/SPM ratio) and treat a jump in fR at constant SPM as more meaningful than a jump coinciding with an SPM increase.
- Stroke-locked breathing and cyclic intrathoracic pressure changes can impose periodic structure on RR intervals, which plausibly distorts DFA-a1 (short-scale correlations) on Row/Ski more than on bike — this supports the user's observation that SKI thresholds look wrong and argues for RPE/power/HR anchoring there.

### Gaps
- No peer-reviewed study of locomotor-respiratory coupling on SkiErg found.
- No DFA-a1 or EDR validation on rowing/SkiErg found.

## 3. HR deflection point (Conconi), HR drift, HR slow component and aerobic decoupling

### Takeaway
The Conconi HR deflection point is protocol-dependent and unreliable; it should not be the primary threshold method. HR drift during constant load exists at all intensities, but its rate grows with intensity: roughly <0.5 bpm/min in the moderate domain (below LT1/GET) vs ~2–3 bpm/min in the heavy domain; ~6–13 bpm over 30–60 min near MLSS. Pw:HR decoupling <5% is a coaching heuristic (Friel), not a validated cut-off.

### Cited Findings
- Bodner & Rhodes 2000 (Sports Med review): validity of HRDP as anaerobic-threshold measure is uncertain, though strongly related to the second lactate turnpoint; degree of deflection highly protocol dependent — [PubMed 10907756](https://pubmed.ncbi.nlm.nih.gov/10907756/)
- Jones & Doust (1995, 1997) challenged Conconi reliability and validity; others disputed — [Wikipedia: Conconi test](https://en.wikipedia.org/wiki/Conconi_test)
- 2025 systematic review of HRDP protocols: original/modified protocols >90% identification rate in specific populations, field methods <50% sensitivity — [RICCAFD](https://revistas.uma.es/index.php/riccafd/article/view/21060)
- Coyle & González-Alonso 2001 (Exerc Sport Sci Rev 29:88–92): stroke volume declines progressively after ~10–20 min of exercise, attributed mainly to the HR rise rather than to rising skin blood flow — [Scilit](https://scilit.com/publications/b2c41c04695672f811b81cfb09bf4f36)
- Heaps, González-Alonso & Coyle 1994: drift graded to degree of hypohydration at 21 °C — [Int J Sports Med](https://www.thieme-connect.com/products/ejournals/pdf/10.1055/s-2007-1021023.pdf)
- Two-legged vs one-legged cycling: more active muscle mass → larger SV fall and HR rise (20–50 min) — [PMC3761905](https://pmc.ncbi.nlm.nih.gov/articles/PMC3761905)
- Teso/Pogliaghi group: HR rises over time at all intensities (including below GET), whereas VO2 slow component appears only above GET; HR slow component amplitude grows with relative intensity (r² = 0.66) and with body-temperature rise (r² = 0.52); HR targets cause an unintended drop in work rate over prolonged sessions; they propose an equation to adjust HR targets over time — [PMC8920010](https://pmc.ncbi.nlm.nih.gov/articles/PMC8920010); [ACSM blog](https://acsm.org/hr-drift-prolonged-aerobic-exercise/); [Sports 2025 13:45](https://iris.univr.it/bitstream/11562/1156407/1/sports-13-00045.pdf)
- Indexed excerpt (Teso et al. 2025, group/condition not confirmed): HR slow component ≈ 0.4 bpm/min (moderate) vs 2.4 bpm/min (heavy) in one group, ≈ 0.9 vs 2.9 bpm/min in another — [Sports 2025](https://iris.univr.it/bitstream/11562/1156407/1/sports-13-00045.pdf)
- Small study with constant loads 5% below vs mid-TH1: HR drift ~9.1% vs 8.9% — near identical (preliminary) — [CSUS thesis](https://scholars.csus.edu/esploro/outputs/graduate/The-effects-of-constant-load-exercise-at/99257831035001671)
- Murphy et al. 2009 (cyclists 95/100/105% MLSS, conference abstract): HR rose ≈ 6, 8, 9 bpm from steady state to min 30; <10 W differences produced significant differences in drift amplitude; only 3 finished 105% — [Coach Sci SDSU](https://coachsci.sdsu.edu/csa/vol165/murphy.htm)
- 60 min cycling at MLSS: HR +12.6 ± 3.2 bpm from min 10 to 60 — [QxMD 10953063](https://read.qxmd.com/read/10953063/physiological-responses-to-cycling-for-60-minutes-at-maximal-lactate-steady-state)
- Elite cyclists MLSS: HR 174 ± 5.4 at 10 min → 181 ± 6.2 at 30 min (~+7 bpm, computed from table) — [BMC Sports Sci Med Rehabil](https://bmcsportsscimedrehabil.biomedcentral.com/articles/10.1186/s13102-020-00219-3/tables/1)
- Aerobic decoupling (Pw:HR / Pa:HR): Friel's 5% rule of thumb ("anything in excess of 5% decoupling" excessive); TrainingPeaks: no hard research basis; 5–10% = moderate limitation/fatigue, >10% = likely above aerobic threshold or insufficient endurance — [TrainingPeaks](https://www.trainingpeaks.com/learn/articles/aerobic-endurance-and-decoupling/); [TrainingPeaks how-to](https://www.trainingpeaks.com/blog/how-to-use-aerobic-decoupling/)
- AUT 2025 (Eur J Appl Physiol, doi 10.1007/s00421-025-05815-0): change in power at VT1 after prolonged exercise correlated with HR decoupling (r_rm = −0.76) — HR and/or fR decoupling in controlled sessions is a practical durability marker — [AUT repository](https://openrepository.aut.ac.nz/bitstreams/6a14dfc9-f987-4977-aa5a-76a55713d834/download)

### Inferences
- Validation rule for constant-load bouts (≥10–20 min, after discarding first ~5–10 min): drift ≲0.5 bpm/min and Pw:HR <5% → consistent with below LT1/VT1; ~1–3 bpm/min with no plateau → heavy domain (between LT1 and LT2); continuous HR rise to near max / inability to sustain within ~20–30 min → above LT2. These are approximate bands, confounded by heat, hydration and muscle mass.
- For intervals: use mean HR of the last 60 s of each work interval (not peak, not whole-interval mean), and only for intervals long enough for HR to stabilise (≥ ~3 min); exclude REST. Drift across repeated intervals at the same power is an additional "above threshold" signal.
- For a "light" day, if HR drifts >5% (Pw:HR) the session was likely above LT1 — this is a way to detect users "going too hard on an easy day" and overestimating LT1 HR.
- Conconi deflection should be shown at most as a secondary curiosity, not used to set zones.

### Gaps
- Exact Teso et al. 2025 equation coefficients not retrieved.
- No study found that gives HR drift by domain specifically for rowing or SkiErg.

## 4. RPE at LT1/LT2 (Borg 6–20, CR10); session vs interval RPE

### Takeaway
LT1 corresponds to roughly Borg 10–12 (CR10 ≈ 3–4, "moderate") and LT2 to Borg ~13–15/16 (CR10 ≈ 5–7, "hard"); RPE at a given lactate depends on protocol (number/length of stages). fR tracks RPE closely, so RPE + fR are mutually reinforcing.

### Cited Findings
- Grummt et al. 2024 (Sports Med Open, large cohort): median Borg RPE 13 [IQR 11–14] at 2 mmol/L, 15 [13–16] at 3 mmol/L, 16 [15–17] at 4 mmol/L, 15 [14–16] at LT2; number of test stages was the only factor influencing RPE at each lactate level — [PMC (pmid 38856875)](https://pmc.ncbi.nlm.nih.gov/articles/pmid/38856875)
- Bok et al. review (cited by Grummt): RPE 10–11 demarcates LT1 (moderate/heavy boundary) and 13–15 demarcates LT2 (heavy/severe boundary) — [PMC (pmid 38856875)](https://pmc.ncbi.nlm.nih.gov/articles/pmid/38856875)
- Runners (Dantas et al. 2015 as cited): CR10 ≈ 4.3 at 2 mmol/L and ≈ 6.5 at 4 mmol/L — [ResearchGate PDF](https://researchgate.net/profile/Huber_Rossi/publication/265344518_Determination_of_Blood_Lactate_Training_Zone_Boundaries_With_Rating_of_Perceived_Exertion_in_Runners/links/5409ba570cf2d8daaabe9633.pdf)
- Borg stated his scale is not an interval scale (caution comparing values) — [PMC (pmid 38856875)](https://pmc.ncbi.nlm.nih.gov/articles/pmid/38856875)
- fR is strongly associated with RPE across continuous and intermittent exercise — [PMC3988078](https://pmc.ncbi.nlm.nih.gov/articles/PMC3988078)
- 2025 scoping review on RPE use/reliability in continuous sports — [Front Sports Act Living 2025](https://www.frontiersin.org/articles/10.3389/fspor.2025.1553998/full)

### Inferences
- The user's working hypothesis (RPE ≈ 4 on CR10 for light/BP1) is consistent with CR10 ≈ 3–4.3 at ~2 mmol/L / LT1; BP2 would sit around CR10 ≈ 6–7.
- Use interval RPE (end of each work interval) for threshold anchoring; session RPE (sRPE, 30 min post) is a load metric and should not be used to place thresholds.
- Shading charts with RPE bands (CR10 ≤3 light, 4–6 moderate, ≥7 hard) behind HR/fR/SmO2 curves is a sound visual cross-check.

### Gaps
- No systematic review with Seiler as author linking RPE to LT1/LT2 found.
- Rowing/SkiErg-specific RPE-at-threshold data not found.

## 5. Open-source code

### Takeaway
No ready-made repo combining fR thresholds, DFA-a1 and drift was found; components exist (Python EDR, PhysioNet EDR, HRV libraries).

### Cited Findings
- Open-source, documented Python algorithm estimating respiratory rate from single-lead ECG (Sci Rep 2024) — [PMC10762020](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10762020/); [Nature PDF](https://www.nature.com/articles/s41598-023-50470-0.pdf)
- PhysioNet EDR reference C program — [PhysioNet EDR](https://www.physionet.org/content/edr/1.0.0/)
- Comparison of ten single-lead EDR methods (Sci Rep 2020) — [s41598-020-62624-5](https://link.springer.com/10.1038/s41598-020-62624-5)
- 2025 runners study: DFA-a1 and ECG-derived fR during race-pace intervals vs metabolic cart — [PMC11792992](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11792992/)

### Inferences
- Practical pipeline from RR intervals (Polar H10/Garmin strap): RSA-based fR = dominant frequency in 0.15–0.7+ Hz band of a resampled (4 Hz) RR series over 30–60 s windows (Kubios-style), with the caution that during hard exercise fR can exceed the RR-sampling Nyquist-like limit (~HR/2); then piecewise regression vs power. Libraries such as neurokit2 provide DFA-a1 and RSP tools (not verified here).
- Drift/decoupling is trivial to compute: compare power/HR ratio of first vs second half after a warm-up exclusion.

### Gaps
- No GitHub repo with fR-threshold + drift validation logic found; neurokit2/hrv-analysis capabilities not verified in this session.
