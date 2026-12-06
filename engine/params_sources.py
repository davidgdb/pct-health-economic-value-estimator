"""Shared governance constants and extra traced benchmark sources from team files.

Draft for a student project, not medical or financial advice.
"""

from __future__ import annotations

DISCLAIMER = "Draft for a student project, not medical or financial advice."

STATUS_TEAM_FILE = "seen in team file"
STATUS_SEARCH_ONLY = "seen in search summary only"
STATUS_NO_SOURCE = "no source found"
STATUS_USER_ENTERED = "user entered"
STATUS_AI_UNCONFIRMED = "AI-found, not confirmed"
STATUS_AI_CONFIRMED = "AI-found, confirmed by user, not peer-checked"

EXTRA_TRACED_SOURCES: list[dict[str, str]] = [
    {
        "name": "slide3_cost_icu_day",
        "value": "1944.06",
        "unit": "USD/day (Slide 3; 2019 USD in cost.jsonl#6)",
        "source": "input/slides.txt#L65 (Cost Table B, Slide 3 cohort; 2019 USD year in cost.jsonl#6 search summary)",
        "status": STATUS_TEAM_FILE,
    },
    {
        "name": "slide3_cost_ward_day",
        "value": "1304.75",
        "unit": "USD/day (Slide 3; 2019 USD in cost.jsonl#2)",
        "source": "input/slides.txt#L69 (Cost Table B, Slide 3 cohort; 2019 USD year in cost.jsonl#2 search summary)",
        "status": STATUS_TEAM_FILE,
    },
    {
        "name": "slide3_cost_abx_day",
        "value": "174.02",
        "unit": "USD/day (Slide 3; 2019 USD in cost.jsonl#8)",
        "source": "input/slides.txt#L77 (Cost Table B, Slide 3 cohort; 2019 USD year in cost.jsonl#8 search summary)",
        "status": STATUS_TEAM_FILE,
    },
    {
        "name": "slide3_cost_pct_test",
        "value": "95.81",
        "unit": "USD/test (Slide 3; 2019 USD in cost.jsonl#15)",
        "source": "input/slides.txt#L73 (Cost Table B, Slide 3 cohort; 2019 USD year in cost.jsonl#15 search summary)",
        "status": STATUS_TEAM_FILE,
    },
    {
        "name": "slide3_cost_cdi_case",
        "value": "3909.25",
        "unit": "USD/case (Slide 3)",
        "source": "input/slides.txt#L81 (Cost Table B, Slide 3 attributable CDI event cost)",
        "status": STATUS_TEAM_FILE,
    },
    {
        "name": "ward_lrti_los_proact",
        "value": "4.7",
        "unit": "days/patient",
        "source": "input/MEWES_paper.txt#L73 (ProACT control hospital LOS 4.7d)",
        "status": STATUS_TEAM_FILE,
    },
    {
        "name": "schuetz_2018_abx_usual_and_saved",
        "value": "8.1 usual / 2.4 saved",
        "unit": "days/patient",
        "source": "input/us_cost_task_2_midterm.txt#L14-15 & input/MEWES_paper.txt#L30-36",
        "status": STATUS_TEAM_FILE,
    },
    {
        "name": "adapt_sepsis_2025_abx_usual_and_saved",
        "value": "10.7 usual / 0.88 saved",
        "unit": "days/patient",
        "source": "input/us_cost_task_2_midterm.txt#L25-26 (Dark et al. 2025)",
        "status": STATUS_TEAM_FILE,
    },
    {
        "name": "balk_2017_observational_stay_drop",
        "value": "0.2 ICU / 0.9 derived ward",
        "unit": "days/patient",
        "source": "input/us_cost_task_2_midterm.txt#L30-32 (5.3-5.1=0.2 ICU; 1.1-0.2=0.9 derived non-ICU ward)",
        "status": STATUS_TEAM_FILE,
    },
    {
        "name": "mewes_2019_published_sepsis_benchmarks",
        "value": "7704.75 stay / 11310.57 total",
        "unit": "USD/patient (2017)",
        "source": "input/us_cost_task_2_midterm.txt#L44 (Mewes et al. 2019 sepsis table)",
        "status": STATUS_TEAM_FILE,
    },
    {
        "name": "malley_2023_adherence_threshold",
        "value": "0.84",
        "unit": "proportion",
        "source": "input/us_cost_task_2_midterm.txt#L47 (Malley et al. 2023 ProACT analysis)",
        "status": STATUS_TEAM_FILE,
    },
    {
        "name": "prorata_2010_abx_usual_and_saved",
        "value": "9.9 usual / 3.3 saved",
        "unit": "days/patient",
        "source": "input/MEWES_paper.txt#L49-59 (Bouadma et al. 2010 ProRATA ICU sepsis RCT)",
        "status": STATUS_TEAM_FILE,
    },
    {
        "name": "zhang_2016_cdi_attributable_overall",
        "value": "21448.00",
        "unit": "USD/case (2015 USD)",
        "source": "input/us_cost_task_2_midterm.txt#L68-70 (Zhang et al. 2016 meta-analysis overall CDI cost)",
        "status": STATUS_TEAM_FILE,
    },
    {
        "name": "mewes_2019_lrti_abx_usual_and_saved",
        "value": "11.90 usual / 4.91 saved",
        "unit": "days/patient",
        "source": "input/MEWES_paper.txt#L88 & input/us_cost_task_2_midterm.txt#L35-36 (Mewes 2019 LRTI)",
        "status": STATUS_TEAM_FILE,
    },
]
