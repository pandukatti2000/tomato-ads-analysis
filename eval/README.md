# AI analyst accuracy

Model: gpt-4.1. Run it with `python eval/run_eval.py`, adding `business` or `unseen` for the other sets.
The newest answers and SQL are in the `*_results.json` files.

| Question set | First run | After fixes |
|---|---|---|
| 20 test questions | 19 of 20 | 20 of 20, twice |
| 15 business questions from the brief | 13 of 15 | 15 of 15, twice |
| 12 questions written after the first round of fixes | 12 of 12 | 12 of 12, twice |

The first-run numbers are the fairer guide to new questions, because the fixes were made after seeing those mistakes.
The first run of the 15 business questions was scored too kindly: the order value question passed with the number
of the wrong group. With today's stricter scoring it would be 12 of 15.

## Wrong answers and what fixed them

1. **CTR on viewable impressions came out as 306% (correct: 3.52%).** The SQL joined clicks to daily impressions,
   which repeated rows. The guard now blocks joining two fact tables and tells the model to total each one first.
2. **iOS sessions in Delhi returned nothing (correct: 175,846).** The SQL looked for `iOS`, but the data says `ios`.
   The prompt now lists the exact category values.
3. **The top 10% of advertisers came out as 16.16% (correct: 18.83%).** It ranked them by clicks, not by spend.
   The definition now says to rank by spend.
4. **The headline value was sometimes the wrong cell**, such as the GMV when the question asked which week.
   The model now picks the cell after the query has run, and the value is always read from the database.
