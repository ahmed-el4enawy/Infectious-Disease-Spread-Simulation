import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from epidemic.config import ModelConfig  # noqa: E402
from epidemic.population import build_town  # noqa: E402


@pytest.fixture(scope="session")
def cfg() -> ModelConfig:
    return ModelConfig()


@pytest.fixture(scope="session")
def small_cfg() -> ModelConfig:
    return ModelConfig().with_updates(population={"n_agents": 1500})


@pytest.fixture(scope="session")
def town(small_cfg):
    return build_town(small_cfg.population, np.random.default_rng(7))
