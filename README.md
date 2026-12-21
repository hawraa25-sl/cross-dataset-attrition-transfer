# Cross-dataset transfer of employee-attrition models

Code for the article:

> H. S. Sleiman and A. A. ElMoussaoui, "When Internal Performance Does Not Transfer: A Governed Cross-Domain Study of Employee Attrition Models," submitted to *IEEE Transactions on Computational Social Systems*, 2026.

The study tests whether attrition models, and their SHAP explanations, transfer between two public synthetic HR benchmarks in both directions: IBM HR (1,470 employees) and HRDataset_v14 (279 eligible employees). Logistic regression (P01–P04), CatBoost (CB01–CB04) and LightGBM (LG01–LG04) are developed on the source dataset only and evaluated on the other dataset.

## Repository layout

Folders follow the study steps in the order they were run.

| Folder | Step | Main content |
|---|---|---|
| `01_step2_label_harmonization` | Step 2 | Departure-target definitions for both datasets |
| `02_step3_feature_mapping` | Step 3 | Strict and Expanded shared representations, EDA and domain-shift checks |
| `03_step4_internal_modeling` | Step 4 | Source-only development, nested validation, uncertainty and subgroup audits |
| `04_step5_transfer` | Step 5 | Cross-dataset transfer of the logistic-regression procedures P01–P04 |
| `05_step5_supplementary_nonlinear` | Step 5 (Supplement S2) | CatBoost and LightGBM procedures CB01–CB04 and LG01–LG04 |
| `06_step6_explainability` | Step 6 | SHAP explanation stability, diagnostic tiers, dataset-origin diagnostic, figures |
| `07_freeze_and_numerical_audit` | Final | Publication freeze (SHA-256 manifest) and the independent numerical audit |
| `environment/` | – | Package versions recorded during the runs |
| `data/` | – | Download instructions and checksums (no data files) |

Inside each step folder, `notebooks/` holds the Colab notebooks and `code/` the Python modules they call. When a file changed during the project, the final version is in the main folder and earlier versions are kept in `history/` (named `<file>__<date>_<hash>`). `REPOSITORY_MANIFEST.csv` lists every file with its original location and SHA-256.

## How the code was run

All analyses were run in Google Colab with Google Drive mounted, under written analysis plans. Each run wrote its outputs to a new, timestamped folder and recorded the code, environment and input checksums. Notebook outputs were removed before publication because they may display dataset rows; the code cells are unchanged.

The scripts use the Google Drive paths of the original project (for example `/content/drive/MyDrive/Step6_Project/...`). To re-run a step, download the datasets as described in `data/README.md`, place them where the notebook expects them (or edit the path constants at the top of the notebook), and run the notebooks in folder order.

## Data

The datasets are not included. Both are public on Kaggle; see `data/README.md`. Neither dataset describes real employees.

## Results

All reported numbers come from frozen outputs (freeze `FINAL_FREEZE_FAST_20261210T110942Z`, 182,087 files). An independent numerical audit (`07_freeze_and_numerical_audit`) re-derived every number in the article from these outputs.

## License and citation

Code: MIT License (see `LICENSE`). If you use this code, please cite the article and the archived software (Zenodo:https://doi.org/10.5281/zenodo.25495958); see `CITATION.cff`.

## Contact

Corresponding author: Ali Ahmad ElMoussaoui, Lebanese University (ali.elmoussaoui@ul.edu.lb). First author: Hawraa Salim Sleiman (ORCID 0009-0004-1941-4032).
