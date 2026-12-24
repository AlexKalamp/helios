PYTHON := backend/.venv/bin/python

.PHONY: studies data

# Rebuild all results and figures from the data in the repository.
studies:
	$(PYTHON) analysis/study_pvcalc.py
	$(PYTHON) analysis/study_forecast.py
	$(PYTHON) analysis/study_sensitivity.py
	$(PYTHON) analysis/study_household.py

# Download what is missing in analysis/data. Slow: the archives allow one request at a time.
data:
	$(PYTHON) analysis/download.py
