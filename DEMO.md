# Live Presentation Demo Script (20-Second and Two-Minute Paths)

Draft for a student project, not medical or financial advice.

## Pre-Demo Setup

Start the app from this project folder. It launches offline with zero internet and zero local model server needed:

```bash
streamlit run app.py
```

On startup, `Calculator` opens on `US ICU Sepsis - Cost Table A (input/us_cost_task_2_midterm.txt, 2017 USD)` with `Length-of-stay reduction` set to `Off`, showing **`+$46.56`** per patient (`Headline Net per Patient`) and **`44.6%`** (`Break-Even Adherence`).

If you also want to run live Step 2 literature search against a local model server on port `3950` with internet enabled, start with:

```bash
PCT_AI_BASE_URL=http://127.0.0.1:3950 PCT_AI_MODEL=llama3.2:latest streamlit run app.py
```

---

## Path A: 20-Second Click Path (For the 5-Minute Whole-Team Talk)

Use this 3-click path when software has 20 seconds inside the 5-minute group presentation:

1. **`0:00-0:07` (`Calculator`, default `US ICU Sepsis - Cost Table A`, Stay `Off`)**: Point to **`+$46.56`** per patient (`44.6%` break-even adherence, `$58.97` max test price). Every default is traced to team files (`seen in team file`) or flagged search summaries (`seen in search summary only`), and `Annual eligible patients` starts empty (`no source found`) instead of guessed.
2. **`0:07-0:14` (Click `Source finder` in left `Navigation`)**: Show the hybrid design. Step 1 searches 70 validated team sources offline and applies any hit in one click (`Apply source`). Step 2 runs the bounded Europe PMC literature agent with a visible audit trail, literal quote and number check, and mandatory human confirmation (`Use this value` and `Undo last applied source`).
3. **`0:14-0:20` (Click `Compare & Thresholds` in left `Navigation`)**: Point to `Cost Table A` (**`+$46.56`**) vs Slide 3 `Cost Table B` (**`-$68.46`** at `$95.81/test`, `seen in team file`) side by side, plus the `What Must Be True` threshold chart below.

> **20-Second Spoken Cue:** "Our calculator keeps every open clinical and cost choice transparent. US ICU sepsis saves $46.56 per patient on Cost Table A above 44.6% adherence and flips to minus $68.46 under Slide 3's $95.81 test price. In Source finder, users apply validated team sources offline in one click or run bounded literature extraction where code verifies every quote and link before a person confirms it."

---

## Path B: Two-Minute Click Path (Full Walkthrough, Beats 1 to 4)

In the left sidebar, check **`Guided Demo Tour (2-min script)`**, select `Beat 1` through `Beat 4` under `Tour step`, and click **`Apply this tour step settings`** on each beat to load its preset, stay switch, and screen automatically (with `English` / `Deutsch` cues). Or click manually as follows:

### Beat 1 (`0:00-0:30`): Base Case on Cost Table A and Hybrid Source Finder

- **Click Actions**: Start on `Calculator` (`Input mode` = `Basic`, `Scenario preset` = `US ICU Sepsis - Cost Table A`, `Length-of-stay reduction` = `Off: 0.0 ICU and 0.0 ward days`). Point to the 4 headline KPI cards, the 4 break-even cards, and the department table. Then click `Source finder` in `Navigation` to show all 22 parameters in Table 1, Step 1 offline hits, and Step 2 literature verification.
- **Exact Numbers on Screen**:
  - **KPI and Break-Even Cards (`Calculator`)**: **`+$46.56`** Headline Net, **`+$46.56`** Full Accounting, **`+$46.56`** Direct Variable Cash, **`0.00 days`** Freed Bed-Days, **`44.6%`** Break-Even Adherence, and **`$58.97`** Break-Even Test Price.
  - **Department Breakdown & Table 1 (`Source finder` / `Advanced` mode)**: `5.0` PCT tests at `$49.66` (`-$248.30`, `input/us_cost_task_2_midterm.txt#L65`, `seen in team file`), `2.0` antibiotic days saved from `7.0` usual days (`+$114.26` at `$57.13/day`, `input/us_cost_task_2_midterm.txt#L19-20,L62`, `seen in team file`) at `53.0%` adherence (`PARAMS.csv / evidence.jsonl#12`, `seen in search summary only`), and `1.6pp` C. difficile drop at `$11,287.72/case` (`+$180.60`, `PARAMS.csv / evidence.jsonl#36` & `input/us_cost_task_2_midterm.txt#L68`, `seen in search summary only` / `seen in team file`).
- **Spoken Lines**: "With zero hospital-stay reduction, saving 2 antibiotic days and lowering C. difficile risk yields plus $46.56 per patient above 44.6% adherence. In Source finder, users apply validated team sources offline or run bounded literature search where code checks every quote before a person confirms it."

### Beat 2 (`0:30-1:05`): Side-by-Side Cost Table B Flip and DRG Cash vs Bed Capacity

- **Click Actions**: Click `Compare & Thresholds` in `Navigation` (`Scenario A` = `Cost Table A`, `Scenario B` = `Cost Table B`). Then click `Calculator` in `Navigation`, set `Length-of-stay reduction` to `Conservative: 0.2 ICU and 0.9 derived ward days (Balk 2017 - us_cost_task_2_midterm.txt)`, and toggle `Headline accounting basis` between `Full accounting cost difference (includes bed-day capacity value)` and `Direct variable cash savings (pharmacy, lab, infection spend only)`.
- **Exact Numbers on Screen**:
  - **`Cost Table B` (Stay `Off`)**: **`-$68.46`** per patient (`-$115.03` vs Cost Table A; `61.8%` break-even adherence, `$82.12` max test price; `input/slides.txt#L65-81`, `seen in team file`).
  - **`Cost Table A` + `Conservative` stay (`1.10 days` freed)**: **`+$1,388.11`** Full Accounting vs **`-$134.04`** Direct Variable Cash (the stay-inclusive `$11,287.72` C. difficile credit is paused by the double-count guard).
- **Spoken Lines**: "Slide 3's $95.81 test price flips zero-stay value to minus $68.46 per patient. Turning on Balk's 1.1-day stay drop raises Full Accounting to plus $1,388.11 while Direct Cash shows minus $134.04 after pausing stay-inclusive C. difficile cost so hospital days are never counted twice."

### Beat 3 (`1:05-1:35`): Sensitivity Drivers, Seeded PSA, and Germany G-DRG Template

- **Click Actions**: Reset `Length-of-stay reduction` to `Off: 0.0 ICU and 0.0 ward days` and `Headline accounting basis` to `Full accounting cost difference (includes bed-day capacity value)`. Click `Charts & Sensitivity` in `Navigation` to show Charts 1 to 5. (Note: if clicking `Beat 3` in the Guided Tour button, visit `Charts & Sensitivity` first because Beat 3 loads the Germany template on `Calculator`.) Then click `Calculator` in `Navigation`, select `Germany ICU under G-DRG Payment (input/Tab_1.txt - local EUR unit costs required)` under `Scenario preset`, and switch `Language / Sprache` to `Deutsch`.
- **Exact Numbers on Screen**:
  - **`Charts & Sensitivity` (Cost Table A, Stay `Off`)**: Chart 1 Tornado ranks ICU days saved (`0.0` to `3.6d`), general ward days saved (`0.0` to `0.7d`), C. difficile case cost (`$3,427` to `$34,157`), PCT test price (`$27.22` to `$95.81`), antibiotic days saved (`0.05` to `5.83d`), and adherence (`39.4%` to `90.8%`). Chart 2 marks the `Malley 2023 (84%)` threshold (`input/us_cost_task_2_midterm.txt#L47`, `seen in team file`).
  - **`Germany ICU under G-DRG Payment`**: Switches to `EUR` and `Direct variable cash savings` with all 6 EUR unit tariffs empty (`no source found` in `input/Tab_1.txt`).
- **Spoken Lines**: "Charts and Sensitivity ranks tornado drivers, exact break-even curves with the 84% Malley line, and a seeded Monte Carlo check. Selecting Germany ICU under G-DRG switches to Euros and Direct Cash with all six Euro tariffs left empty for real hospital numbers."

### Beat 4 (`1:35-2:00`): Mewes Validation, Source Trace, and Project Disclaimer

- **Click Actions**: Switch `Language / Sprache` back to `English`, select `US ICU Sepsis - Cost Table A (input/us_cost_task_2_midterm.txt, 2017 USD)` in `Scenario preset`, and click `Validation` and `Sources` in `Navigation`.
- **Exact Numbers on Screen**: Mewes 2019 stay saving **`$7,704.75`** vs **`$7,704.75`** published (**`0.00%` gap**, `input/us_cost_task_2_midterm.txt#L44`, `seen in team file`); partial total **`$7,789.51`** vs **`$11,310.57`** (**`-31.13%` gap**) with all 5 missing sub-table inputs listed (`no source found`).
- **Spoken Lines**: "On Validation, our engine reproduces Mewes 2019's $7,704.75 stay saving with a 0.00% gap and openly reports the minus 31.13% gap on total savings rather than inventing five unrecorded sub-tables."
