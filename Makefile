PYTHON ?= python3

.PHONY: eval test inspect ask clean

eval:
	$(PYTHON) -m evals

test:
	$(PYTHON) -m unittest discover -s tests -v

inspect:
	$(PYTHON) -m enterprise_rag inspect-corpus

ask:
	$(PYTHON) -m enterprise_rag ask --user "$(USER_ID)" --question "$(Q)"

clean:
	rm -rf __pycache__ enterprise_rag/__pycache__ evals/__pycache__ tests/__pycache__ .pytest_cache
