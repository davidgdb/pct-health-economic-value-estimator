# Two-Minute Live Demo Script

Draft for a student project, not medical or financial advice.

Target time: 2 minutes. An interactive 4-step **Guided Demo Tour** expander at the top of `app.py` mirrors these steps in English and German. Keep `python make.py` outputs (`out/pct_presentation.pptx`, `out/executive_summary.pdf`, `out/executive_brief.docx`, and `out/*.png`) ready as a backup if needed.

## Click Path and Spoken Script

1. **0:00 to 0:25 | Open Estimator (Basic Mode, US ICU Cost Table A, Stay Switch Off)**
   - Action: Point to the top disclaimer banner and the `English / Deutsch` toggle, then show the three selectors (`US ICU Sepsis - Cost Table A`, `SAPS 2016`, `Off (RCT consensus)`). Click `Load demo hospital (500 patients per year)` beside `Annual eligible patients` (which stays blank by default for real hospital entry and now persists across stay switches).
   - Say: "We built a transparent hospital budget tool, not a black-box calculator. With stay reduction turned off to match randomized trials, 500 ICU sepsis patients yield about +$46.56 direct cash net saving per patient, or +$23,282 per year, if adherence stays at 53%."

2. **0:25 to 0:55 | Show Pathway Table, What Must Be True, Break-Even Curve, and Probabilistic Run**
   - Action: Scroll through the Pathway Comparison table, the What Must Be True summary (44.6% adherence, 58.97 USD max test price, antibiotic days needed, setting-aware bed-days if cash is negative, and Tornado sign-flip drivers), hover over the Department Split (marked `2025 CPI-adj.` when CPI scaling is checked), Break-Even Adherence, and Tornado charts, and toggle the two-way table between Total Net and Direct Cash Net. Briefly open `Seeded Probabilistic Run (Monte Carlo)` to show the P5/Mean/P95 distribution across sourced ranges.
   - Say: "The lab pays -$248.30 upfront for five PCT tests, while pharmacy saves +$114.26 and avoided C. difficile saves +$180.60. Adherence decides everything: below 44.6%, PCT loses money. Across our sourced uncertainty ranges, the seeded Monte Carlo view shows the full P5 to P95 range without inventing missing inputs."

3. **0:55 to 1:25 | Toggle Length-of-Stay Switch and Open Compare Scenarios**
   - Action: Change `Length-of-stay reduction switch` to `Conservative (Balk 2017)` and then `As in published model (Mewes 2019)`. Point out the C. difficile pause notice and the split between `Direct Cash Net / pt` and `Bed-Day Accounting / pt`. Then click `Compare Scenarios` to show Cost Table A vs Cost Table B side by side, plus the B-minus-A delta metrics and optional annual cohort scaling.
   - Say: "When stay reduction turns on, our model pauses C. difficile savings automatically so extra stay days are never counted twice. It also separates cash savings from bed-day accounting capacity under fixed DRG payments. In Compare Scenarios, we can contrast Cost Table A (+$46.56/pt) against Slide 3 Cost Table B (-$68.46/pt) side by side, or switch to Germany G-DRG."

4. **1:25 to 2:00 | Validation & Sources Tabs + Slide/Doc Exports**
   - Action: Click `Published Validation`, point to Mewes 2019 (`$7,704.75` stay match, honest gap list), click `Sources & Assumptions` to show the 22-row source table (including active preset vs global default), then return to `Estimator` and point to `Export Deliverables` (CSV, localized EN/DE PDF, PPTX, DOCX).
   - Say: "In Validation, we match Mewes 2019 stay savings to the penny and list the exact missing inputs behind the remaining gap instead of faking a match. Every number traces back to a verified source and status, and one click exports the CSV, PDF, PowerPoint deck, and Word brief."
