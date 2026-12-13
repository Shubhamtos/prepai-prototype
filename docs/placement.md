# Placement Intelligence and Student Skill Analytics

Placement Office: choose it under **Module** in the sidebar, or open `?office=1`. Password: the `PLACEMENT_PASSWORD` secret (cannot edit interview rubrics), or
`FACULTY_PASSWORD`. Students see their own dashboard under **My progress**.

## Setting it up with real students
1. Competency & Rubric Settings, Student roster: upload a CSV (`code,name,roll_no,batch,specialisation,tracks,
   work_experience_years`; tracks split by `;`). Blank codes are generated and offered for download once.
2. Give each student their code privately. The code is the only key to their data.
3. The student enters it as the pilot code and ticks **Share my assessment scores with the Placement Office**.
4. Switch the dashboard's Data to **Live**. Until then it shows 100 invented students, never written to the database.

## Where scores come from
| Module | When it contributes |
|---|---|
| Mock Interviewer | every assessed answer |
| Resume Griller | every answer assessed at the end of the grilling |
| Case Interview Simulator | on finishing, only for sharing students; scored on the consulting rubric (one extra model call). Auto-closed sessions are not scored |
| Case Coach | only when faculty allow practice grades and the student asks for one |
| New assessment types | produce the shape described in `records.observations_from` and map their areas in `rubrics/skills.json` |

Project Storyteller is not part of the app.

## Calculations (`modules/analytics.py`)
- **Observation:** one skill in one attempt = mean of that attempt's 1-5 scores for it.
- **Skill level:** mean of the last 3 attempts. **Change:** latest minus first; needs 2 attempts.
- Only attempts on the newest version of each rubric are compared over time.
- **Category:** mean of assessed skills. **Index:** mean of assessed categories / 5 x 100.
- **Role index:** weighted mean over assessed track skills / 5 x 100; coverage = weight assessed.
- Unassessed is absent, never zero.
- **Segments** (first target track; General management if none): insufficient evidence if under 2 attempts or 40%
  role coverage; Strong: index 75+ and no skill below 3; Near ready: 65+, at most 2 below 3 and none below 2.5;
  Developing: 50+; otherwise intensive support.
- **Improving / declining:** mean change of +/-0.25 or more.
- **Completion:** share of roster students with 3 or more assessments.
- **Insights, actions, roadmaps** are rules over these figures. No model writes them.

Thresholds and role weights are editable and versioned. They are starting values, not validated standards.

## Skills
`rubrics/skills.json`: 69 skills with ID, definition, criteria and the rubric areas feeding each. 19 have no
assessment yet (for example finance and marketing knowledge, listening to audio, negotiation, company awareness).
The dashboard shows them as not assessed. Finance and marketing role profiles are therefore thin.

## Data
Tables: `students`, `consents`, `assessments`, `flags`, `access_log`, `placement_config`. Answers are not stored.
Retention is applied by a button, not on a schedule. Students can dispute a score; an upheld dispute excludes it
from calculations and keeps the record.

## Not done
No single sign-on or student accounts; no self-assessment comparison; response time and voice measures are not in
the profile; the dashboards use the app's dark navy theme. Postgres is untested.
