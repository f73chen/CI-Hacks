"""Stage 1 prep code as a package, so modules import each other as "from stage1 import config".

Status: prep code written before kickoff, as inspiration. It isn't a design decision,
and nothing here is chosen for the team. This file only makes stage1/ a package.
Tested: on fake data only, in a laptop copy of HDN's package versions (Python 3.10.17,
numpy 1.25.2, pandas 2.2.0, scikit-learn 1.4.0, scipy 1.11.4, statsmodels 0.14.1).

Assumptions, unchecked until confirmed after kickoff:
  * In HDN, the notebook runs from the folder that holds stage1/, so "from stage1 import
    config" works there (pending HDN check).

Open choices (settings with no default, in config.py):
  * None in this file. config.list_open_settings() prints every empty setting at once.

Importing the package loads nothing else. Each module imports what it needs.
"""
