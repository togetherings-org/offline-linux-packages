# Notes for working on this repository

- This offers Linux packages from an Internet-in-a-Box (IIAB): a page at `/downloads/linux`, and an apt repository at `/apt`.
  README.md says how it fits together, docs/how-it-works.md why, and docs/versions.md how to add things. The plan is
  togetherings-org/plans#89. Keep it up to date as work here starts and finishes.
- **No packages in this repository, and no private keys.** Each box makes its own signing key, which never leaves it.
- **Every package is checked against its maker's signed list,** from the internet and from a drive. Never add a way around that.
  Check a new maker's key in two places.
- **The address `/apt/ubuntu` must never change:** connected computers have it saved.
- **Never give the box's packages a higher priority than the internet's:** computers would stop getting newer ones.
- Never mix Debian's and Ubuntu's packages in one folder.
- **It has to work on any IIAB,** without Faya Spot or Front Desk, and never changes IIAB's own files or the box's own apt
  settings. Other projects have pages beside ours, so our web server settings never take all of `/downloads/`.
- Safe to run again: a second run changes nothing. A failed update leaves everything as it was.
- The program uses Python's standard library only, and Debian 13's Python, apt, and gpg.
- **Plain HTTP:** the boxes have no HTTPS. apt's signatures keep packages safe.
- Words people see: plain words, sentence case, active voice, and the Oxford comma in English. Change English and French
  together. Never add a language without asking the owner.
- Run `tests/page.py`, `tests/real.py`, ShellCheck, and yamllint. Then test on the test Pi, with a real Xubuntu laptop. Ask the
  owner before anything there that deletes data or can't be undone.
- **New issues** get the labels in togetherings-org/plans' README.
- Every change adds to the CHANGELOG. The version (`VERSION`) changes only in the first pull request after a release is
  published. Later ones add to that version's section (a plain `## X.Y.Z` heading).
- Changes reach `main` through pull requests whose **Checks passed** job is green. The owner merges, and publishes releases
  (tag `vX.Y.Z`). Never push to `main`.
