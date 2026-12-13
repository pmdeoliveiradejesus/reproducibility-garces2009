# Independent reproductions of the bilevel TEP model of Garcés et al. (2009)

Source codes, input data and results of five of the seven independent implementations analysed in the paper

> P. M. De Oliveira-De Jesus et al., *Seven independent reproductions of a market-based bilevel transmission expansion planning model: what the paper does not say*, preprint, arXiv (eess.SY), 2026.

Each team implemented the market-based bilevel transmission expansion planning model of L. P. Garcés, A. J. Conejo, R. García-Bertrand and R. Romero, "A bilevel approach to transmission expansion planning within a market environment", IEEE Trans. Power Syst. 24(3):1513–1522, 2009, and tried to reproduce its Tables IV, V, VIII, IX and X on Garver's 6-bus system and the IEEE RTS-24. The projects were carried out in the course IELE4100 Power System Planning, Universidad de los Andes, second semester of 2026.

## Contents

| Folder | Team | Tools (see Table 1 of the paper) |
|---|---|---|
| `team_A/` | A | Pyomo (own package), Gurobi / HiGHS |
| `team_C/` | C | Custom layer on SciPy, HiGHS |
| `team_D/` | D | gurobipy, Gurobi |
| `team_E/` | E | Pyomo (own package), HiGHS |
| `team_G/` | G | Pyomo, Gurobi / HiGHS |

The letters are those used in the paper. Teams B and F did not take part in the publication; their codes are not included and they remain anonymous. Copyright holders are listed in `AUTHORS.md`.

Each folder is the code delivered by the team, as re-executed for the paper. Each has its own README (in Spanish) with requirements and run instructions; comments and identifiers are in Spanish. The projects also included a second part on uncertainty (the model of Heydari and Barforoushi, 2024), which is outside the scope of the paper but is kept as delivered.

## What was removed from the deliveries

- Course reports, signatures and student identification numbers.
- Copies of third-party publications (the paper of Garcés et al., the doctoral thesis of Garcés and other references) and images reproduced from them.
- Version-control folders, caches and editor files.

Some READMEs still mention those files; they are not needed to run the codes.

## Notes for reproduction

The paper documents data details that are not stated in Garcés et al. (2009) and that change the published numbers: the offer and bid blocks of the RTS-24 are exact shares of each bus total (40/30/30 % for offers and 80/10/10 % for bids), and the weight of each of the 21 contingency scenarios of Table IX is 1/28, not 0.0357. Each team handled these details in its own way, as described in Section 5 of the paper.

## Licence

MIT (see `LICENSE`). If you use these codes, please cite the paper and this archive (see `CITATION.cff`).
