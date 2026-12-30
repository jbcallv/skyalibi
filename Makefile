.PHONY: setup reproduce figures paper video web test clean

setup:
	uv sync --extra dev

reproduce:
	uv run python run_all.py --config config.yaml

figures:
	uv run python -m skyalibi.figures --config config.yaml

paper:
	tectonic paper/skyalibi_paper.tex

video:
	uv run python -m skyalibi.video --config config.yaml

web:
	uv run python -m skyalibi.web_export --config config.yaml

test:
	uv run pytest -q

clean:
	rm -rf results/* paper/figures/*
