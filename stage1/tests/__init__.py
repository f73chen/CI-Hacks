"""Tests for the Stage 1 prep code, run on fake data only.

Status: prep code written before kickoff, as inspiration. It isn't a design decision,
and nothing here is chosen for the team. This file makes stage1/tests/ a package, so
unittest discovery imports the tests as stage1.tests.<module>.
Tested: on fake data only, in a laptop copy of HDN's package versions (Python 3.10.17,
numpy 1.25.2, pandas 2.2.0, scikit-learn 1.4.0, scipy 1.11.4, statsmodels 0.14.1).

Assumptions, unchecked until confirmed after kickoff:
  * None beyond those in the modules under test.

Open choices (settings with no default, in config.py):
  * None in this file.

Run from the repo root:
    ~/.venvs/hdn-mirror/bin/python -m unittest discover -s stage1/tests -t .
"""
