# The psgw web reader. See README.md.
PYTHON ?= python
DOC ?= ../writeups/statistical_genetics/relative_covariance/relative_covariance.tex
OUT ?= /n/scratch/users/$(shell echo $(USER) | cut -c1)/$(USER)/psgw_reader/$(basename $(notdir $(DOC)))
PORT ?= 8000

.PHONY: doctor build check test serve clean

node_modules/katex/package.json: package.json package-lock.json
	npm ci --no-audit --no-fund

doctor:
	$(PYTHON) -m psgw_reader doctor

build: node_modules/katex/package.json
	$(PYTHON) -m psgw_reader build --doc $(DOC) --out $(OUT)

check: node_modules/katex/package.json
	$(PYTHON) -m psgw_reader check --doc $(DOC) --out $(OUT)

test: node_modules/katex/package.json
	$(PYTHON) -m pytest -q tests

serve:
	$(PYTHON) -m http.server $(PORT) --directory $(OUT)

clean:
	rm -rf $(OUT)
