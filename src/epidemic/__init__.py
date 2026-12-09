"""Agent-based and system-dynamics SEIR models of a measles-like outbreak.

SBE4140 Biomedical Modeling and Simulation, Team 12.

Modules
-------
config         parameter dataclasses, JSON loading and validation
ode_model      aggregate SEIR ODE, Euler / RK2 / RK4 solvers, final-size relation
disease        disease states and stage-duration distributions
agents         per-agent state arrays and state transitions
population     synthetic-town generator (Level 2)
vaccination    initial immunity: vaccination and maternal antibodies
simulation     contact layers, daily ABM engine, Level-1/Level-2 builders, R0 estimation
metrics        outbreak metrics and Monte Carlo statistics
experiments    the experiments reported in the paper
visualization  figures generated from saved experiment results
"""
from .config import ModelConfig, load_config
from .simulation import ABMModel, build_level1_model, build_level2_model

__all__ = ["ModelConfig", "load_config", "ABMModel", "build_level1_model", "build_level2_model"]
__version__ = "1.0.0"
