# How mock interview scoring works

1. **Classify** the question into one of 12 types. The type decides which dimensions can fairly be judged
   (`EXCLUDED` in `modules/evaluator.py`). Follow-up dimensions are judged only on follow-ups.
2. **Read** the answer against each dimension's five descriptions. The model proposes a whole number 1-5 with words
   copied from the answer, or says there is not enough evidence. A score of 2 or more with no verifiable quote is dropped.
3. **Calculate** in the app (`modules/scoring.py`), never by the model:
   - weighted points = score / 5 x weight
   - answer score = points earned / weight assessed x 100
   - interview dimension score = mean of its scores across answers
   - final score = sum(dimension / 5 x weight) / weight assessed x 100
   - coverage = weight assessed. Under 70% the score is marked not comparable. Missing is never zero.
4. **Bands:** 85+ Exceptional, 70+ Strong, 55+ Meets expectations, 40+ Developing, below Needs significant work.
5. **Confidence:** high at 80% coverage and 5 answers; medium at 70% and 3; otherwise low.
6. **Follow-ups:** one probe after a strong answer, two after a weak one, then a new topic. Difficulty moves up after
   75+ and down under 50.
7. **Delivery and video** are reported separately and never change the score.

Rubrics: `rubrics/defaults.json` is version 1. Faculty edits (`?faculty=1`) are new versions in the database. Each
assessment keeps its rubric id and version, and old scores are never recalculated. The JSON download from a
scorecard contains the rubric, scores and quotes needed to reproduce it.

**Not yet calibrated.** The descriptions, weights for the behavioural rubric and cut-offs are first drafts.
