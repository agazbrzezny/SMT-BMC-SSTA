# GitHub release checklist

1. Replace/update the current public repository contents with this corrected artifact tree.
2. Run `python -m unittest discover -s tests -v` and confirm all regression tests pass.
3. Run `python pipeline/expctl_ta_qest.py validate --exp <fresh-exp> --strict` and confirm all 20 families validate.
4. Commit the corrected tree.
5. Create immutable tag `mascots2026-camera-ready`.
6. Attach the release ZIP and, if desired, archive that GitHub release in Zenodo to obtain a DOI.
7. Only after the tag/DOI exists, replace the project-level URL in the paper with the immutable release URL/DOI if the proceedings deadline permits.
