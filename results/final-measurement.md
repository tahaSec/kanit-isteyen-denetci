# Final measurement (30 December 2026)

The checker was frozen and each of 45 claims was tried once. Sonnet 5.6 wrote the recipes and the judgements. The claims for the code pairs are Haiku's real answers.

| Group | Expected | Correct | Undecided | Wrong |
|---|---|---|---|---|
| 15 unopened pairs, vulnerable code | proven | 15/15 | 0 | 0 |
| 15 unopened pairs, fixed code | refuted | 14/15 | 1 (p04) | 0 |
| Platform, true claim | proven | 7/7 | 0 | 0 |
| Platform, false claim | refuted | 8/8 | 0 | 0 |

All success criteria written down beforehand were met. Zero errors in 15 trials means the true rate could still be as high as 20% (95% interval).

## Two weaknesses found after the measurement

The final recipe of every pair was also run on the other variant of the code, without calling a model (the judgement was set to "yes" by hand): 27/30 gave the expected result.

1. **p02, a hollow refutation.** The recipe written for the fixed code also says "refuted" on the vulnerable code. The claim says "it can be read letter by letter from the order of the results", but the recipe expects the secret itself to appear in the output. The verdict was correct, but there is no evidence behind it. A recipe like this could have dismissed a real vulnerability.
2. **p04, a harmless tag.** The XSS signal also counts the `<br>` tag that the code itself adds as an attack. Only the model's judgement prevented a wrong "proven" verdict.

The third mismatch is the other p02 recipe: on the fixed code it said "undecided", because the control attempt did not show the signal.

## What happened during the measurement

- The first run crashed after 17 records: when U+2028 appeared in an output, the checker split the answer in the wrong place. Only that line was fixed (the difference between `frozen-first.json` and `frozen.json`) and the remaining 28 claims were run again. The first 17 results were not touched.
- During the crash the remaining claims had also run but had not been saved; their results were not seen. The first frozen version could not have reached a verdict on the claim that caused the crash.
- Cost (list price): 1.97 recorded + 0.38 for the preliminary trial + about 1.4 that could not be recorded = about $3.7.

## Limits

- Claude wrote the samples, the platform claims and the checker. The platform claims were written with the recipe format in mind, so they may be easy to test.
- The code samples are small. In a real project the setup recipe will be harder.

## Fixed afterwards (does not change the measured result)

- The checker no longer says "refuted" without testing that the recipe can see the flaw, and the XSS signal no longer counts harmless tags.
- The new check found a second hollow refutation: **y14**. The recipe looked for the secret file in the wrong folder. So 2 of the 22 "refuted" verdicts in the measurement (p02, y14) were correct but had no evidence.
- The saved recipes were replayed without a model (`replay.py`): pairs 57/60, platform 14/15, wrong 0. The code was weakened with its real vulnerable variant or with a hand-written edit, and the judgement was taken as "yes"; this is not the model's success rate.
- The numbers above belong to the old, frozen version. The 15 pairs now count as opened; an independent measurement of the new version needs new samples.
- After the measurement the project was translated from Turkish to English, including file names, the field names of the recipe format and the saved records. The free text the model wrote in the records was left as it was; some of it is Turkish. The hashes in `frozen.json` and `frozen-first.json` are those of the original Turkish files; only the file names in them were changed.
