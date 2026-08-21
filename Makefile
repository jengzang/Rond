PY ?= python3

.PHONY: env records-xlsx photos encrypt build verify test serve

env:
	$(PY) scripts/ensure_env.py

records-xlsx:
	$(PY) scripts/release_pipeline.py records-xlsx $(if $(FORCE),--force,)

photos:
	$(PY) scripts/release_pipeline.py photos

encrypt:
	$(PY) scripts/release_pipeline.py encrypt

build:
	$(PY) scripts/release_pipeline.py build

verify:
	$(PY) scripts/release_pipeline.py verify

test:
	$(PY) -m unittest discover -s tests
	node tests/photos.test.mjs

serve:
	$(PY) -m http.server 8000
