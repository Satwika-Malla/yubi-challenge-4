.PHONY: install test run docker-run clean

install:
	pip install -r requirements.txt

test:
	PYTHONPATH=src pytest -v

run:
	PYTHONPATH=src pytest -v && PYTHONPATH=src python -m voice_guard.cli --benchmark

docker-run:
	docker build -t yubi-challenge-4 . && docker run --rm yubi-challenge-4

clean:
	rm -rf __pycache__ .pytest_cache dist build *.egg-info audit_report.json
