# prove-the-vuln

English | [Türkçe](README.tr.md)

When an AI says "this code has a vulnerability", don't take its word for it: run the attack. This small tool tests one claim at a time and answers **proven**, **refuted** or **undecided**.

It does not search for vulnerabilities. It only checks a claim you give it.

> **Warning**
> - `samples/` and `platform_claims/` contain **deliberately vulnerable code**. Do not use it in a real project.
> - Python code runs in Docker without network access. **JavaScript runs directly on your computer** under Node's permission model, which is not full isolation. Only test code you trust.
> - **If the code under test is malicious, do not trust the verdict.** It runs in the same process as the measurement and can fake the result.
> - Only test code you own or are authorized to test. The code is sent to the model so that it can write the test recipe.
> - This is an experiment, not a replacement for a security review. "Refuted" does not mean "safe".

## How it works

1. A model writes a **recipe** that tests the claim: setup, a harmless request, the attack and variants of it. The model runs nothing itself.
2. A fixed program follows the recipe and measures the effect. Did a secret leak? Did someone else's data change? Did a script get into the page?
3. If the attack worked, a separate model call judges whether the attacker was allowed to do that.
4. If the attack did not work, the recipe has to test itself. The same attack is run on a copy with the flaw added. If it does not show up there either, the recipe is blind and the tool will not say "refuted".

Details: [DESIGN.md](DESIGN.md)

## Results (30 December 2026)

| Measurement | Result |
|---|---|
| Final measurement, 45 claims (the version **before** step 4 was added) | 44 correct, 1 undecided, 0 wrong |
| Of those 44, correct verdicts with hollow evidence | 2 |
| Real vulnerability: mistune, CVE-2017-16876 | Proven on the vulnerable version, refuted on the fixed one |

The current version has not been measured on samples it had not seen during development. The project was translated from Turkish after these measurements, including the field names in the recipes. Replaying the saved recipes gives the same verdicts, and in a small trial with the English format on 6 known claims the model got 5 correct, 1 undecided and 0 wrong. Zero errors in 15 trials still allows a true error rate of up to about 20%. Full results: [results/final-measurement.md](results/final-measurement.md)

Claude wrote almost all of the samples, the checker and the documentation, directed by a human. They may share the same blind spots.

## Requirements

- Python 3.14 and Node 26 (the versions tested; no extra packages). The checker has only been tested on Windows 11.
- To test Python code: Docker and this image:

```
docker pull python@sha256:6d1ef73b35eb9aa9e2e268517bc82e2e8ec7a74dbac397b46c70b020331084d0
```

- To run with a model: the [Claude Code](https://claude.com/claude-code) command (`claude`), signed in. Model calls count against your usage or balance.

## Try it without calling a model

```
python prove.py              # verifies the flaws in the 25 code pairs
python check_samples.py      # 6 hand-written recipes
python replay.py platform    # saved recipes: platform, pair or development
python -m unittest           # tests
```

## Test your own report

```
python check_report.py my-report
```

The first run creates an empty template in `my-report/`. Replace all of the placeholder text:

- `report.md`: one claim from the report. Who can do what, and why?
- `context.md`: 2-4 sentences on what the app is, who calls the code, which inputs an attacker controls, and the rule that must hold.
- `code/`: the relevant source files, in one language.

Then run the command again. This pre-check sends nothing to the model. It looks for passwords, keys and unsupported packages, but it cannot catch everything.

To run the test (this sends the code to the model and costs money):

```
python check_report.py my-report --run --limit 1.00
```

`--limit` is a spending limit in US dollars: no new model call starts once it is reached, so the last call can go slightly over. JavaScript also needs `--trusted`, which confirms that you trust the code. Folders whose names start with `my-report` are ignored by Git.

Not supported yet: extra packages such as Flask and Express, JavaScript that uses `import/export`, and real database servers.

## License

[MIT](LICENSE). mistune is not included in this repository; `example_report/download.py` downloads it from PyPI, and it is covered by its own BSD license.
