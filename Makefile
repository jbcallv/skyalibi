.PHONY: setup reproduce figures paper test clean

setup:
	uv sync --extra dev

reproduce:
	uv run python run_all.py --config config.yaml

figures:
	uv run python -m skyalibi.figures --config config.yaml

paper:
	tectonic paper/skyalibi_paper.tex

test:
	uv run pytest -q

clean:
	rm -rf results/* paper/figures/*
