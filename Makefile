.PHONY: setup reproduce test clean

setup:
	uv sync --extra dev

reproduce:
	uv run python run_all.py --config config.yaml

test:
	uv run pytest -q

clean:
	rm -rf results/*
