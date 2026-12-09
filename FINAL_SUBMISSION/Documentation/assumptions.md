# Assumptions and Limitations

## Assumptions

| # | Assumption | Source / status |
|---|---|---|
| A1 | Measles-like disease: R0 = 12, latent period 10 d, infectious period 8 d | Hunter et al. 2018 |
| A2 | Vaccine effectiveness of 97%, acting as all-or-nothing protection | Hunter et al. 2018 |
| A3 | Closed population of 5000 agents, with no births, deaths or migration over the simulated year | Modelling simplification |
| A4 | Immunity after recovery is lifelong; there are no asymptomatic infections | Standard for measles |
| A5 | Household-size distribution, school and work sizes, and contact numbers per layer | **Illustrative assumptions**, explored in the sensitivity analysis |
| A6 | Contacts in a layer are re-drawn every day (no fixed contact network) | Modelling simplification |
| A7 | One-day time step; one imported index case | Modelling choice |
| A8 | Infants are protected by maternal immunity with probability 0.5; vaccination starts at age 1 | Level 2 assumption |

## Limitations

- The town is synthetic, and p is calibrated to an *assumed* R0, so the results show qualitative mechanisms and are not forecasts.
- The model has not been validated against outbreak data.
- The sensitivity analysis is one-at-a-time, so interactions between parameters are not quantified. Sobol indices are listed as future work.
- There is a single vaccine dose and no waning immunity or catch-up campaigns.
- Population: 5000 agents; small-town stochasticity may not carry over to cities.
