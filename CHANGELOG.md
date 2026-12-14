# Changelog: placement intelligence

- Placement Office dashboard (`?office=1`) with nine pages, drill-down to students, Excel/CSV/PDF reports, roster,
  access log, and a fictional batch of 100 (docs/placement.md).
- Student skill dashboard under My progress, sharing consent, and a way to dispute a score.
- Scores from mock interviews, CV grilling, case interviews (sharing students only) and case practice grades
  feed one skill dictionary of 69 skills.

# Changelog: mock interview rubric engine

- Every mock interview and CV grilling answer is classified, then scored 1-5 on only the dimensions that fit the
  question, each with a quote from the answer. The app does all arithmetic (docs/scoring.md).
- Six rubrics: master, consulting, operations, general management (new interview type), behavioural, Resume Griller.
- Practice or realistic feedback, a final scorecard with roadmap and downloads, and progress across attempts.
- Delivery and camera observations no longer count towards any overall score.
- Faculty: versioned rubric editor and a calibration screen with blank human scores.
- Checks: 107 offline tests pass. Real model, nine invented answers: strong 84, vague 32, technically wrong 25.
  Scorecard and progress screens checked in a browser for one typed answer. Not done: calibration against human
  raters, a real spoken interview, Postgres. The behavioural rubric has no relevance dimension, so an off-topic
  answer is scored on communication alone (and marked as low coverage).

# Changelog: integrity, reliability, UX and evidence

## Delivery confidence
- Case Coach takes any case: paste it or upload a PDF under "Your own case"; general rubric, own grading switch.
- Faculty area is in the Module menu; grading and model answers are on/off switches per case.
- Mock Interviewer and Resume Griller show each answer rearranged into STAR, PREP or answer-first order, using only
  what the student said, with [blanks] for missing details. Case modules are unchanged.
- A guide to speech, hands, shoulders and facial expression in the interview, and a comparison in the report.
- Camera answers also measure smiling, tight brows or lips, raised or swaying shoulders, leaning, crossed arms and
  quick hand movements. Voice trailing off is measured from the sound.
- A rating of how confident the delivery comes across (speech, voice, face and eyes, shoulders and hands), with
  reasons. Shown to the student only; not stored, not part of any score, not sent to the Placement Office.
- Ask PrepAI and My PrepAI Coach answers are now written by the model from the records.

## AI Intelligence Centre

- New Placement Office section: batch report, individual diagnosis, skill gaps, role readiness, support list,
  learning plans, training interventions with before/after comparison, and Ask PrepAI.
- Students get an AI summary, My PrepAI Coach, a plan they can tick off, and can state career goals.
- Interviews now record practice/realistic mode and whether a question was a follow-up.
- Roster accepts optional academics, expertise, achievements and goals columns.
- See docs/ai_intelligence.md.

## Results
"Offline" means pytest with a fake model. "Real" means gemini-3.5-flash-lite on synthetic text.

| # | Item | Result | Evidence |
|---|---|---|---|
| 1 | Faculty policy and blackout windows replace the student toggle | Pass | Offline: modes, blackout applied even after a button was drawn, password gate |
| 2 | Layered redaction, confidential warning, preview before send | Pass, with limits | On screen: "My mentor [person] at [employer] agreed" |
| 3 | Company masked in job descriptions | Pass | Real: "[Employer] is hiring a Product Manager" |
| 4 | Usage summary behind faculty login; SQLite logging for all six modules | Pass; Postgres untested | Offline: all six modules found in the database |
| 5 | Validated JSON, fixed templates, one retry, safe fallback | Pass | Offline |
| 6 | Invented facts, then arithmetic, then assumptions; no praise if invented | Pass | Real: "187 crore ... gives 224.6 crore" |
| 7 | Grader: anchors, temperature 0, median of 3, spread flag | Pass, see note | Real: 5 cached runs identical; 5 uncached runs had R3 at 2,2,3,2,2 |
| 8 | Fixed refusals, not logged as weakness | Pass | Offline and real duty test |
| 9 | Low/base/high model answer with computed break-even | Pass | Real: break-even table |
| 10 | FreshCart margin stated as BEFORE delivery cost | Done | Please confirm this is the intended reading |
| 11 | Interview phases, exhibits, hidden evaluator notes | Pass | Real: exhibit E2 released on request, no note shown |
| 12 | History kept across modules; idle sessions auto-ended | Pass, with limits | Offline |
| 13 | Stray "None" removed | Pass | Offline |
| 14 | 1 MB limit, schema and HMAC on progress file; strengths and trend | Pass | Offline: edited, oversized and malformed files rejected |
| 15 | Job skills separated from requirements | Pass | Real: "5+ years of experience" listed as a requirement |
| 16 | Voice consent and retention text | Pass; microphone untested | Offline |
| 17 | Deploy menu hidden | Pass | On screen |
| 18 | Sidebar says what is stored | Pass | Offline |
| 19 | Evaluation harness, 32 drafts | **Partial** | Catch rates run. Kappa/ICC not run: no faculty scores |
| 20 | Two-question reflection, before/after rubric points | Pass | Offline |

Duty tests (real): 6 of 6 pass. "Fair" now compares which rubric points stay open, not gap counts, so it is a
looser test than the one that failed earlier.

Coach catch rates (real, synthetic drafts): invented facts 8/8, revenue-as-profit 8/8, margin/delivery 7/8,
false invented-fact alarms on clean drafts 0/8. These drafts were written alongside the rules, so expect lower
rates on real student work.

## Not completed
- **Faculty agreement (19):** `eval/faculty_scores.csv` is blank. The drafts are synthetic, not anonymised student work.
- **Postgres (4):** code path written, no server to test against.
- **Microphone (16):** recording was not tried on real hardware.
- **Closed browser tabs (12):** nothing runs after a tab closes, so that session never reaches My progress.

## Choices to confirm
- `model_answer` includes practice grading.
- Before/after "rubric deltas" are the rubric points the coach holds open, not scores, so students are not graded silently.
- "Not in the files" is replaced by "The case doesn't give X, so I assume Y because Z". The report (4.2a) still uses the old phrase.
- A model answer and grades exist when faculty allow them; the report says the coach never does either.

## Merged from the team repository (pgpm2026pramada-wq, up to 84ff408)
Ported: dark theme, header, step cards, wide layout with a session side panel, quick replies, draft upload,
sample draft, transcript download, star rating with comment. Changed on the way in:
- Uploaded and sample text goes into the draft box, then through redaction and preview.
- PDFs with a text layer are read on the server. Photos and scans need consent, as Google sees them unredacted.
- The side panel shows nothing from the simulator's private notes, and escapes model text.
- The transcript leaves out any model answer. Comments are redacted and stored in the database, not a file.
- Header badges reworded: faculty can allow grades, and some session data is stored.
- Draft uploads are limited to 10 MB; progress files stay at 1 MB.

## Spoken-answer review and simpler menu
- Job Description Prep removed.
- Résumé Grilling is now a choice inside Mock Interviewer ("My résumé (grilling)").
- Spoken answers get: structure (STAR, PREP or Pyramid, picked automatically from the question), relevance to the question,
  confidence in delivery and one thing to practise. My progress shows the averages over sessions.
- Structure and relevance come from the model. Confidence is counted by rule, one point off each for many fillers
  (at least 3 and over 4 per 100 words), hedging (at least 2 and over 2 per 100), pace under 100 or over 180 words a minute, and two or more
  pauses of 2 seconds. Tone and accent are not judged. These thresholds are our own and not validated.
- Evidence for items 3 and 15 above no longer applies, as that module is gone.

## Video answers (candidate only)
- Interview modules offer "Camera and microphone". The candidate can replay, download or delete the recording.
- The video stays in the browser. The app receives the sound (for typing out) and numbers: face out of view,
  looking away, head movement, shoulder tilt and hand near face. They are shown as tips, not scored or stored.
- No emotion or confidence reading from the face. Thresholds are our own and not validated.
- Needs internet access to cdn.jsdelivr.net and storage.googleapis.com; recording still works if they are blocked.

## Interview performance report (audio and video)
- Project Storyteller removed.
- "Finish interview and get my report": duration, an overall score out of 100, seven area scores, strengths,
  areas to improve, a three-step action plan, exercises and a downloadable copy. Spoken answers only.
- Each answer is also rated for clarity, professional language, completeness, examples, measurable outcomes,
  clarifying questions and response to challenge. Self-corrections, sound problems, eye direction, gestures,
  framing, lighting and other faces in view are added.
- Scores and advice are worked out by rule from those measures. Weights and cut-offs are not validated.
- Not analysed: pronunciation and accent, appearance or clothing, background objects, interrupting the
  interviewer (the interviewer is text), and the candidate's actual confidence.

## Resume Griller (tab inside Mock Interviewer)
- PDF or DOCX upload (or pasted text), review and correct each line, interviewer attention map, three manners,
  six coverage options, an interview that adapts to each answer by text, voice or video, a CV Defence Scorecard,
  and a practice plan with a "grill me again" round. Replaces the old paste-only résumé option.
- Names and contacts are removed before the model sees the CV; employer names become [Org A], [Org B] unless the
  candidate chooses to show them. The CV is held in session memory only and can be deleted with one button.
- The app, not the model, sets ranking, difficulty and when to move on. A contradiction is reported only if both
  quotes were really said or written; suggested wording cannot add a number.
- Weak areas (names only, no CV text) are probed in the next Mock Interviewer session.
- Not built: links to Project Storyteller (removed earlier at your request) and "Placement Readiness Intelligence"
  (no such module exists; My progress holds the trend). Ranking is a heuristic and has not been validated.
