# Developer shortcuts. Works with GNU make; on Windows use `make` from msys2 or run the commands directly.
PY ?= python
NPM ?= npm

.PHONY: install install-web test test-fast api web build-web train data docker clean

install:
	$(PY) -m pip install -r requirements.txt

install-web:
	cd web && $(NPM) install

test:
	$(PY) -m pytest -q

test-fast:
	$(PY) -m pytest -q -m "not slow"

api:
	$(PY) -m uvicorn pbr.api.main:app --reload --port 8000

web:
	cd web && $(NPM) run dev

build-web:
	cd web && $(NPM) run build

data:
	$(PY) -m pbr.prepare_data --synthetic 200 --out data --grid

train:
	$(PY) -m pbr.train --data data --steps 15000 --bs 16 --amp --out runs/v1

infer:
	$(PY) -m pbr.infer samples/brick-02.jpg --out out --zip

docker:
	docker build -t image-to-pbr .

clean:
	-rm -rf out runs demo_* .pytest_cache
