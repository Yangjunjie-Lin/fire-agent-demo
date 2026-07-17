# ESCP Integration Runtime Outputs

This directory is the local and CI destination for generated ESCP integration
evidence. Runtime JSON, JUnit, manifests, hashes, checkpoints, and reports are
ignored by Git; only this documentation and directory markers are versioned.

Generate fresh evidence with the scripts under `scripts/evaluation/escp/`.
Every manifest identifies the tested source commit, source `origin/develop`,
completion source, integration HEAD, generator runtime commit, and dirty-tree
fingerprint where applicable.

These outputs are development evidence. They are not formal or paper-ready,
do not authorize real-world execution, and do not imply expert review.
