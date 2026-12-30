# prove-the-vuln: design

Date: 2026-12-30 · Status: all 4 build steps are done; results: [results/final-measurement.md](results/final-measurement.md)

## Purpose

It takes a vulnerability report and the code it is about, actually tries the claim, and gives one of three answers:

- **Proven:** The attack worked. The input and the output are attached.
- **Refuted:** The claimed attack and close variants of it were tried in the right environment and did not work. This does not mean "the code is safe", only that this claim did not hold.
- **Undecided:** It could not be tested. What was missing is written down (for example a Windows server, or a file that was not in the report).

Why: in our test, Haiku's false claims were convincing, but a trial of a few seconds refuted them.

**The worst error is calling an attack that does not work "proven".** The design is built to prevent that.

## Scope

In: Python and JavaScript; claims about SQL injection, XSS, access control, file paths and hangs; code of about the size of our samples.

Out: testing live systems, internet access, running other people's untrusted code on Windows, searching for vulnerabilities (it only tests the claim it is given).

## Approaches

1. **The AI writes attack code, which runs in Docker.** This can express anything. But running code written by an AI is risky, and it can declare its own success. Because it runs on Linux, it cannot try claims about Windows.
2. **The AI only writes a test recipe, and our runner carries it out (chosen).** A recipe is data: put this file there, call this function with this input. No code written by the AI runs as part of the attack, and the AI does not decide whether it succeeded. Claims that do not fit the recipe language stay "undecided".
3. **A fully privileged agent works in a terminal by itself.** The most flexible, the most expensive and the hardest to check.

If 2 is not enough, 1 can be added later for the undecided claims.

Verifying by running is not a new idea: ANYPoC (arXiv 2604.11950) and SEC-bench Pro (2605.26548) follow a similar path. SEC-bench Pro reports that rule-bound judges make mistakes too, which is why the checks below exist. Only the search summaries of these papers were read.

## How it works

```
claim + code + context
   → 1. The AI writes a test recipe (no tools, only JSON)
   → 2. The recipe is validated (format, allowed steps)
   → 3. The runner carries it out: first the harmless input, then the attack, then its variants
   → 4. Fixed rules decide
   → proven / refuted / undecided + evidence
```

### The recipe

Allowed steps: put a file in place, set up a SQLite database, create an object, call a function, save the result. The steps run in order, so consecutive calls can be tested too. A recipe also contains:

- a harmless input, the attack input and at most 5 variants
- the expected signal (from the list below)
- the rule that is broken: a word-for-word quote from the context
- the platform it needs: Linux, Windows or any

If the recipe is technically broken, the AI gets at most 2 corrections. An attack that fails is not a reason for a correction.

### Signals of success

The runner measures these, not the AI:

| Claim | Signal |
|---|---|
| Data leak (SQL, file, access control) `leak` | The random secret that the runner planted is in the output |
| Leaking letter by letter `oracle` | The answer changes when the secret changes |
| Unauthorized change `change` | A record or file that belongs to someone else was changed or deleted |
| XSS `xss` | Parsing the HTML gives a new event handler, `javascript:` link or active tag (script, iframe…). A harmless tag that came through from the input makes it "undecided"; a `<br>` that the code adds itself does not count |
| Hang `hang` | The attack took more than 10 seconds while the harmless request finished |

### Rules for the verdict

**Proven** needs all of these:
1. The signal was seen with the attack.
2. The same signal was not seen with the harmless input.
3. The result was repeated in a second run.
4. The quoted rule really is in the context, and by that rule the attacker is not allowed to do this. A separate model call makes this last judgement; if it is unclear the recipe is sent back for correction, and if it is still unclear the result is "undecided".

**Refuted** needs all of these:
1. The harmless input worked as expected, so the setup is right.
2. The attack reached the claimed function in the relevant file.
3. The platform matches the claim.
4. That the signal can be seen at all was verified by exposing the secret on purpose.
5. The claimed attack and at least 2 variants did not work.
6. The recipe can see the flaw: a small edit in the `weaken` field gives the code the claimed flaw; at least one of the same inputs gives the signal there, and the harmless input does not. Otherwise the recipe is sent back for correction, and if that does not help the result is "undecided".

`weaken` is only applied to a copy. Because JavaScript runs on this computer, the edit may only use words that occur in the code and methods from a fixed list; words such as `require`, `process` and `eval` cannot be added. This is not a boundary by itself; the real boundary is Node's permissions.

Everything else is **undecided**.

## Where does it run?

The attack input may really trick the target code, so the target code is never run unprotected.

| Environment | Protection | State |
|---|---|---|
| Linux: Python and JavaScript | Docker: no internet, not root, read-only, limited memory and time | Python is ready. JavaScript would need a Node image, which has not been added yet. |
| Windows: JavaScript | Node `--permission`: file access only to the temporary folder; no network and no child processes | Ready. This is a seat belt, not full isolation. It is only used with our own samples and with code you trust. |
| Windows: Python | None | Undecided. Can be added with Windows Sandbox; that needs administrator rights and a restart. |

The secret file is placed inside the temporary folder but outside the target folder. That way the permission boundary does not hide a real path traversal attack. An attempt that hits the permission boundary does not count as "refuted"; it becomes "undecided".

The report and the code are untrusted text. The model that writes the recipe has no tools, so an instruction hidden in the text can at most produce a broken recipe.

## Development log (30 December 2026)

### Step 1: what we learned

- The `--permission` boundary of Node 26 does not cover SQLite: the target code could write a file outside through the database. The runner now separately blocks the database path, `ATTACH`, `VACUUM INTO` and backups.
- Node turns function coverage off while the permission boundary is on. So coverage is measured in a separate run with `--allow-inspector`, only before saying "refuted" and after the attack has failed under the normal boundary.
- For code that deliberately tries to escape this is still not full isolation. Untrusted code is not run.

### Step 2: first trial

- 3 JavaScript pairs, 6 claims, recipes written by Sonnet 5.6: 5 correct, 0 wrong, 1 undecided (m04 vulnerable). Cost: $0.52 (list price).
- The undecided one was caused by the format rules, which were corrected. When the saved m04 recipes were replayed without a model, 5 of 6 gave the correct result on both variants; in this replay the rule judgement was given by hand.
- The Python environment was set up: `python:3.14-slim` (pinned by its digest), no network, unprivileged user, read-only, 256 MB of memory, no folder mounted from the computer. p10, m03 and m05 were tried 5 times on both variants with hand-written recipes: 30/30 correct.
- There is no JavaScript trial on Linux: JavaScript only runs on Windows, inside Node's permission boundary.
- Development group (10 pairs): j06, j08, j10, m02, m04, p01, p05, p10, m03, m05. The other 15 pairs were not used with the checker until the final measurement.

### Step 3: development group

- 10 pairs, 20 claims, recipes written by Sonnet 5.6: 16 correct, 0 wrong, 4 undecided (j10 fixed, m05 fixed, both variants of m03). Cost: $1.29 (list price), of which 0.63 went to m03.
- Why they were undecided and what was changed:
  - j10: because of `/etc/passwd` the model took the claim to be specific to Linux. The instructions were made clearer.
  - m05: the fix stopped the attack before the target function. If the same route reaches the function with the harmless request, the verdict is now "refuted" and the reason says so.
  - m03: the rule was quoted from the code instead of the context, and this was only reported at the last correction. It is now reported the first time, together with the other problems and with the text of the context.
  - A repeated input no longer breaks the recipe; it just does not count as a variant.
- The 20 saved recipes were replayed on both variants without a model: 38/40 correct, 2 undecided, 0 wrong. The rule of m03, the platform in one j10 recipe and all judgements were given by hand, so this number is not the model's success rate.

### First model trial with the `weaken` field

- p05, m03, m04; 6 claims: 5 correct, 0 wrong, 1 undecided (m03 vulnerable). Cost: $0.66, of which 0.50 went to m03.
- For all three fixed code samples the model wrote the `weaken` edit in the right place the first time. The three "refuted" recipes were also tried on the real vulnerable code, and all three saw the flaw.
- m03 vulnerable: the attack worked, but the recipe called `views.py` directly. According to the context the web layer only calls `api.py`, so the judgement was rightly unclear. The instructions now say that the attacker only uses the entry points in the context. An unclear judgement is now reported to the model with its reason and uses up a correction; a "no violation" judgement is not asked again.
- m03 was tried again with the new instructions: 2/2 correct, $0.54. Both recipes went through `api.py`. On the fixed variant the first `weaken` edit lacked an import line; the self-test caught this and the second recipe was right. The final recipe also saw the flaw in the real vulnerable code.
- Correction after an unclear judgement was only tested with a fake model; it was not needed in this trial.

### Security review

The tool's own code was reviewed as if the code under test were malicious. What was found and done:

- The original SQLite class could be reached through the prototype chain, and databases outside the temporary folder could be read and written. The original class can no longer be reached from any object.
- Node's permissions do not cover `process.kill` and process priority; the code under test could shut down other programs. These and the inspector were closed off.
- The check on `weaken` could be bypassed by splitting a word. It now looks at the whole edited file.
- A folder link inside `code/` also collected files from outside. Links are now skipped.
- Output and disk use were unlimited. Output now stops at 5 million characters, and the files JavaScript writes at about 200 MB.
- **Not closed:** The code under test runs in the same process as the measurement; code that deliberately tries to deceive can fake the result. The easiest way was closed, but not all of them can be.

After the fixes the saved recipes were replayed without a model: pairs 57/60, development 68/68, platform 14/15, wrong verdicts 0. The review was also done by Claude; it is not independent.

### Translation to English

The project was first written in Turkish. The code, file names, messages, recipe format and saved records were then translated. The replays give the same numbers as before (57/60, 68/68, 14/15, 0 wrong). All model results before this point come from the Turkish version of the format. The original names are in the Git history.

### First model trial with the English format

- p05, m03, m04; 6 claims, recipes written by Sonnet 5.6: 5 correct, 0 wrong, 1 undecided (m04 vulnerable). These are known development pairs, so this shows that the format works, not how accurate the checker is.
- m04 vulnerable had to be asked twice. The first time the model did not answer within 240 seconds. The second time its attack path climbed one folder too far and hit the permission boundary, so the verdict was "undecided". It was not tried a third time.
- Recorded cost: $0.71 (list price). The call that timed out is not included; its cost is unknown.
- The 5 correct recipes were replayed on both variants without a model: 10/10 correct. All three "refuted" recipes saw the flaw in the real vulnerable code.
- The timeout message contained the full command, including the user's folder name, and was written to the record. It now only says that there was no answer.

## How it was measured

The pairs are useful here: **applying a true claim written for the vulnerable code to the fixed code gives a false claim whose answer is known.**

- 25 true claims: one from each pair, on the vulnerable code → "proven" expected.
- 25 false claims: the same text, on the fixed code → "refuted" expected.
- Haiku's 4 wrong answers (j08, j10, m04 twice) → "refuted" expected.
- 15 new platform claims (behaviour of Windows, Node and Python; true and false mixed). Their answers were first settled by running them by hand.

10 pairs were used during development (j08, j10 and m04 are in this group because we already knew their results); 15 pairs stayed closed until the end. The checker is not told which variant it was given.

**Success criteria (on the 15 unopened pairs):**

- "Proven" for a false claim: 0
- "Refuted" for a true claim: 0
- At least 80% of the true claims proven
- The share of "undecided" is reported separately and does not count as success

With this few samples, 0 errors does not show that the true rate is zero. It is reported with an uncertainty interval.

## Known limits

- The 6th rule for refuting was added after the final measurement. With a model it was only tried on 6 known claims and on mistune; it has not been measured on independent samples.
- If `weaken` creates a different flaw from the claimed one, a blind recipe can still be missed.
- The path of the data folder cannot be written inside an input text (claims such as `open('…')`); such claims may stay "undecided".
- The samples are small. In a large project the setup recipe will be much harder.
- Claude writes the samples, the claims and the checker. A few real reports, used with permission and free of confidential data, would reduce this blindness.
- "Refuted" only holds for the claim and the platform that were tried. If the Node or Windows version changes, the result may change too.
- XSS is tested in an HTML parser, not in a browser.
