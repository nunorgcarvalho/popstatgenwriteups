# The psgw web reader. See README.md.
PYTHON ?= python
DOC ?= ../writeups/statistical_genetics/relative_covariance/relative_covariance.tex
OUT ?= /n/scratch/users/$(shell echo $(USER) | cut -c1)/$(USER)/psgw_reader/$(basename $(notdir $(DOC)))
PORT ?= 8000

.PHONY: doctor build check test fixture test-interface shots serve clean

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

# The interface (task T3): a hand-made fixture page, its scripted acceptance run in a headless
# Chromium opened from disk, and screenshots at 1600, 1200 and 800 px in both themes.
FIXTURE ?= /n/scratch/users/$(shell echo $(USER) | cut -c1)/$(USER)/psgw_reader/fixture
SHOTS_OF ?= $(FIXTURE)

node_modules/playwright/package.json: package.json package-lock.json
	npm ci --no-audit --no-fund

fixture: node_modules/katex/package.json
	node tests/fixture/build.mjs $(FIXTURE)

test-interface: fixture node_modules/playwright/package.json
	node tests/interface/accept.mjs $(FIXTURE)

shots: node_modules/playwright/package.json
	node shots/shots.mjs $(SHOTS_OF)

serve:
	$(PYTHON) -m http.server $(PORT) --directory $(OUT)

clean:
	rm -rf $(OUT)
