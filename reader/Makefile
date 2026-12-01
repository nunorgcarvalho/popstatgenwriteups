# The psgw web reader. See README.md.
PYTHON ?= python
DOC ?= ../writeups/statistical_genetics/relative_covariance/relative_covariance.tex
OUT ?= /n/scratch/users/$(shell echo $(USER) | cut -c1)/$(USER)/psgw_reader/$(basename $(notdir $(DOC)))
PORT ?= 8000

.PHONY: doctor build check test fixture test-interface test-verify shots contact serve clean

node_modules/katex/package.json: package.json package-lock.json
	npm ci --no-audit --no-fund

doctor:
	$(PYTHON) -m psgw_reader doctor

# BUNDLE: the verification bundle (reader.json); default: verification/report/reader.json beside
# the document, when there is one.
BUNDLE ?=
BUNDLE_ARG = $(if $(BUNDLE),--bundle $(BUNDLE),)

build: node_modules/katex/package.json
	$(PYTHON) -m psgw_reader build --doc $(DOC) --out $(OUT) $(BUNDLE_ARG)

check: node_modules/katex/package.json
	$(PYTHON) -m psgw_reader check --doc $(DOC) --out $(OUT) $(BUNDLE_ARG)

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

# The verification layer (task T6): the synthetic document tests/fixtures/verify/verify.tex built with
# the three synthetic bundles of tests/verify_bundles.py (full, toy, plan only), then its scripted
# acceptance run, with a screenshot of each state's card in $(VERIFY_SHOTS).
VERIFY ?= /n/scratch/users/$(shell echo $(USER) | cut -c1)/$(USER)/psgw_reader/verify
VERIFY_SHOTS ?= /n/scratch/users/$(shell echo $(USER) | cut -c1)/$(USER)/psgw_reader/shots/verify

test-verify: node_modules/katex/package.json node_modules/playwright/package.json
	$(PYTHON) tests/verify_bundles.py $(VERIFY)/bundles
	for b in full toy plan; do \
	  $(PYTHON) -m psgw_reader build --doc tests/fixtures/verify/verify.tex \
	    --bundle $(VERIFY)/bundles/$$b/reader.json --out $(VERIFY)/$$b || exit 1; \
	done
	node tests/interface/verify.mjs $(VERIFY) $(VERIFY_SHOTS)

shots: node_modules/playwright/package.json
	node shots/shots.mjs $(SHOTS_OF)

# F8: contact sheets of the numbered displays, the PDF beside the reader, one per section part.
F8 ?= /n/scratch/users/$(shell echo $(USER) | cut -c1)/$(USER)/psgw_reader/f8
contact: node_modules/playwright/package.json
	$(PYTHON) shots/contact_pdf.py $(OUT) $(F8)
	node shots/contact.mjs $(OUT) $(F8)

# 127.0.0.1 only, gzip-compressed; forward the port to view it from a laptop (README).
serve:
	$(PYTHON) -m psgw_reader serve $(OUT) --port $(PORT)

clean:
	rm -rf $(OUT)
