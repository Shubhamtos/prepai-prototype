# AI Intelligence Centre

Placement Office (`?office=1`) → **AI Intelligence Centre**. Students see theirs under **My progress**
(AI Summary, My PrepAI Coach, My Preparation Plan).

## Who does what

| Part | Done by |
|---|---|
| Strengths, development areas, patterns, consistency, trends, track status, support flags, plans, batch report, intervention effect | Rules in `modules/intelligence.py`. Same records give the same answer. |
| Wording of a summary | Model, over numbered facts. Rejected if it cites a fact that doesn't exist, states a number the cited facts don't contain, or judges personality, honesty, motivation, emotion or placement odds. |
| Typed questions (Ask PrepAI) | Model says what to fetch; the app filters and counts exactly; model writes the answer. Rejected if it states a number or student not in the data, or makes a barred judgement. Then a rule-based answer is shown, marked as such. |
| Typed questions (coach) | Model answers from that student's own record, with the same checks. |

Names and roll numbers are not sent to the model: students travel as S001, S002 and are named again on the server.
Their scores, specialisation, target tracks and years of experience are sent with a question.

## Records and versions
Each generated report is kept with its facts, their assessment ids, the model, rules version, rubric versions and
review status. A report whose records have since changed says so. Deleting a student deletes their reports and plan.

## Support priority
Repeated difficulty, no gain after four attempts and a critical gap in a target track score one point each; a
decline scores two. Two or more is High, one is Medium. Too little evidence alone is "Participation follow-up" and
says nothing about ability.

## Limits
- Project Storyteller and aptitude or functional tests are not in PrepAI, so nothing analyses them.
- CVs are not stored. Resume insights come from Resume Griller scores.
- Practice/realistic and follow-up comparisons only cover interviews taken after this change.
- A pattern means two areas differ. Its "possible cause" is a hypothesis.
- Intervention effect is a before/after comparison beside other students, not proof of cause. It needs five
  reassessed participants.
- The checks catch invented figures and students, not a wrong reading of a question or a figure attached to the
  wrong thing. Verify against the table before acting.
- A chat lasts for the browser session and uses the last three turns.
- Cohort analysis runs when the page opens; there is no background job.
- A student is identified by their pilot code; anyone holding the code sees that student's records.
- Scores are not calibrated against human raters.
