.PHONY: setup reproduce figures test clean

setup:
	uv sync --extra dev

reproduce:
	uv run python run_all.py --config config.yaml

figures:
	uv run python -m skyalibi.figures --config config.yaml

test:
	uv run pytest -q

clean:
	rm -rf results/* paper/figures/*
