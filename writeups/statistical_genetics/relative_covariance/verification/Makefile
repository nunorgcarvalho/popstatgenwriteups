# Verification of relative_covariance.tex by popstatgensim (simulation, pedigree) and pathMgr
# (symbolic). See README.md. Run from this directory:
#
#   make sync      what fell out of step between the translation and the .tex
#   make compile   the compiled plan (psgs.plan/1) under $(OUT)
#   make toy       plan, run and judge the toy profile (seconds to minutes, local)
#   make full      the same at report sizes (hours; see README.md for running it on Slurm)
#   make symbolic  pathMgr's check of the claims that list the symbolic method
#   make report    the verification report into report/ (committed, D-0037)
#
# The variables are named so as not to collide with the environment (TeX sets TEX).
# The .tex is only read. Heavy outputs (plan, measurement records, results) go to $(OUT),
# outside the repository; only the report is written here.

PYTHON   ?= python
PSGS     ?= $(PYTHON) -m popstatgensim
PATHMGR  ?= $(PYTHON) -m pathmgr
DOC      ?= ../relative_covariance.tex
MACROS   ?= ../../../../tex/macros.sty
JOBS     ?= 4
REPORT_PROFILE ?= full
USER_ID  := $(shell id -un)
OUT      ?= /n/scratch/users/$(shell id -un | cut -c1)/$(USER_ID)/psgw_verification/relative_covariance
COMMIT   := $(shell git log -1 --format=%h -- $(DOC) 2>/dev/null)
PLAN     := $(OUT)/plan.json
REPORT   ?= report

.PHONY: all sync sync-strict compile toy full symbolic report clean

all: sync compile toy

sync:
	$(PSGS) check sync . --tex $(DOC)

sync-strict:
	$(PSGS) check sync . --tex $(DOC) --strict

compile:
	mkdir -p $(OUT)
	$(PSGS) check compile . --tex $(DOC) $(if $(COMMIT),--commit $(COMMIT)) -o $(PLAN)

toy: compile
	$(PSGS) check run $(PLAN) --profile toy --jobs $(JOBS) --out $(OUT)/toy --overwrite

full: compile
	$(PSGS) check run $(PLAN) --profile full --jobs $(JOBS) --out $(OUT)/full --overwrite

symbolic: compile
	$(PATHMGR) check $(PLAN) -o $(OUT)/symbolic.jsonl

# The report of the last run of $(REPORT_PROFILE), with pathMgr's results when they exist. Full by
# default; `make report REPORT_PROFILE=toy` gives a look at the toy run, not to be committed.
report:
	$(PSGS) check report $(PLAN) $(OUT)/$(REPORT_PROFILE)/results.jsonl $(wildcard $(OUT)/symbolic.jsonl) \
	  --macros $(MACROS) --title "relative_covariance.tex: verification ($(REPORT_PROFILE))" -o $(REPORT)

clean:
	rm -rf $(OUT)
