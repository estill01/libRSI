# libRSI development handoffs

For ongoing work, use [main and its development guide](https://github.com/estill01/libRSI/tree/main/_dev). This separate branch preserves the original files from the shared workspace. These are historical development builds. All three carry version 0.3.0 and have different hashes.

| Package | Contents |
| --- | --- |
| [Exchange](handoffs/libRSI-exchange-implementation.zip) | Full reviewed source, Discovery, Exchange, distributions, server, evidence and START-HERE.md |
| [Standalone registry](handoffs/libRSI-exchange-server.zip) | Registry, dependency list and operator guide |
| [Discovery](handoffs/libRSI-discovery-implementation.zip) | Earlier source, qualification and release kit |
| [Sessions and adaptive search](handoffs/libRSI-implementation.zip) | Earlier patches, evidence, distributions and reports |
| [All downloads](handoffs/) | Reports, original patches, wheels, study records and checksums |

Use **Download raw file** to save an individual ZIP. For current development, start from main. Applying a historical patch to main would duplicate work.

## Recover the original shared directory

The [inventory](handoffs/SHA256SUMS) lists all 79 handoff files. Three source distributions are already inside their respective ZIPs, so the branch stores them there once. To restore those three files and verify everything, run the following from a clean checkout of this branch with Python 3.

```sh
python3 restore.py
```

The script reads the local ZIPs, writes only missing source distributions and checks every file against the inventory. It requires no network or installed libRSI package. Keep the historical build directories separate. Their original HTML reports work offline. Paths in older notes that mention a shared workspace refer to this branch's handoffs directory.
