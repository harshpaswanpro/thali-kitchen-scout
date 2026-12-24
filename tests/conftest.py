from pathlib import Path

import pytest

from thali import checks, study
from thali.city import load, settings

ROOT = Path(__file__).parents[1]


@pytest.fixture(scope="session")
def root():
    return ROOT


@pytest.fixture(scope="session")
def cfg():
    return settings(ROOT)


@pytest.fixture(scope="session")
def city(cfg):
    return load(ROOT, cfg)


@pytest.fixture(scope="session")
def found(cfg):
    out = study.run(ROOT, cfg)
    out["problems"] = checks.problems(out, cfg)
    return out
