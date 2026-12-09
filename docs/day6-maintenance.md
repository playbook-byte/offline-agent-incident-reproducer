# Independent incident-bundle verification

Export now writes `inventory.json` after replaying an exclusively new bundle. It pins every input, manifest and retention disclosure by length and SHA-256 and records the failure identity. An independent CLI is installed:

```sh
offline-agent-incident-export --input examples/day5.json --destination /tmp/new-synthetic-bundle --include-recorded-content
offline-agent-incident-verify --bundle /tmp/new-synthetic-bundle
```

Verification rejects added/missing files, duplicate inventory paths, traversal, symlinks, hardlinks, special files, overlarge trees and content drift; it then repeats local stub replay and checks the failure identity. Exit 0 means inventory agreement and reproduced failure; 1 means disagreement; 2 means malformed/unsafe metadata or I/O failure. It never executes recorded tools or providers. Receipts omit values and failure bodies.

Each metadata file is bounded at 2 MiB, inventory at 64 KiB, tree at 64 files/eight visited directories, aggregate inventoried bytes at 8 MiB; replay inputs retain their tighter existing limits. The root and ancestors are trusted caller selections; hostile concurrent modification is outside this contract. Empty extra directories are immaterial unless linked or beyond bounds.

An unsigned inventory cannot establish authenticity: someone rewriting both content and inventory can recompute hashes. `signature_verified` is always false. Export still retains raw input/state/event bodies and requires explicit acknowledgement; inventory hashes do not anonymize them. Existing Day 5 bundle fixtures without inventory remain replayable through the ordinary CLI, but the independent verifier requires the new inventory.
