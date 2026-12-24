PYTHON := backend/.venv/bin/python

.PHONY: report studies data

# Rebuild all results, figures and the PDF from the data in the repository.
report: studies
	$(PYTHON) report/build.py

studies:
	$(PYTHON) analysis/study_pvcalc.py
	$(PYTHON) analysis/study_forecast.py
	$(PYTHON) analysis/study_sensitivity.py

# Download what is missing in analysis/data. Slow: the archives allow one request at a time.
data:
	$(PYTHON) analysis/download.py
