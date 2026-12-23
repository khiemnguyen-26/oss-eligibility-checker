# oss-eligibility-checker

A small, dependency-free Python script that checks a GitHub account against some of the public
criteria of the Claude for Open Source program. Unofficial; not affiliated with Anthropic.
Messages are printed in Vietnamese.

## Usage

```bash
python check_eligibility.py <username>
python check_eligibility.py <username> --repo owner/name --npm pkg --pypi pkg
```

Set `GITHUB_TOKEN` to raise the API rate limit. The result is written to `report.md`.

## What it checks

Account age, public activity in the last 90 days, an OSI-licensed repository, merged PRs to
other people's repositories, external contributors, and npm/PyPI downloads.

It does not verify that you own the repositories or packages you pass in. Dependents,
foundation membership and OpenSSF score must be checked by hand. Criteria can change,
so read the official terms: https://www.anthropic.com/claude-for-oss-terms

## Tests

```bash
python -m unittest discover -s tests
```
