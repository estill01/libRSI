# Read the offline investigations

Use the [current review guide](navigation.md) and [receipt](navigation.json)
for the 23b50bb build. The [earlier comparison viewer](delivery.md) has
its own [receipt](delivery.json). The study data is identical to the
ab52039 collection. Check the HTML against the matching build.

The [installed application check](../installed.md) rebuilt this catalog
from the [ab52039 service wheel](https://github.com/estill01/libRSI/tree/ab52039e24010276354477a32cd3f89dd1a5fc97).
Use the [operational receipt](operational.json) for that collection.
All 243 positions agreed with the recorded originals. With browser
networking disabled, both studies opened and all thirteen JSON downloads
matched. Ten altered collections failed the independent check.

An earlier catalog was produced by the installed [5b91ba4 wheel](https://github.com/estill01/libRSI/tree/5b91ba4f38474105a8075f94532be1ed0e68299c). The [receipt](receipt.json) pins this particular collection. It is separate from [the earlier eight recordings](../../observatory/installation.md). Repeating a study can change its run ID, timing and hashes.

Open `observatory.html` from the recording directory. It has no host connection. Browser policies that block local HTML may require a static loopback server. In the extracted directory use `python -m http.server 8080 --bind 127.0.0.1 --directory records` and visit `http://127.0.0.1:8080/observatory.html`. The viewer includes all assets and original event bytes. No model service, account or application is needed.

Choose **Quick tour** to follow four decisions. Inspect the supplied rules, recorded attempts, cost and limitations before using the headline result. **Review saved steps** moves through observations that already exist. A JSON download contains only the selected prefix. The full download matches its corresponding file in `records`. The two model studies are archival evidence. Rebuilding the catalog runs the twelve packaged examples locally, including loopback traffic for the two-application example. It does not call either model.

## Check this copy

Run from the unzipped folder using Python 3.12 or newer. The standalone [checker](../../observatory/verify_replay.py) uses only the standard library.

```sh
python -ISB verify_replay.py records --receipt receipt.json
```

Compare the receipt in the extracted directory with the corresponding repository copy.
The ab52039 collection has these SHA-256 values.

| Material | SHA-256 |
| --- | --- |
| Installed MIT wheel | `b417c8ef204baf3d3da2e156b45fb8c61b49b171ce8f05631cb666d5e7419f94` |
| Offline HTML | `c3c6743518d56075c5859c41ded1ad9a7bf3c26092cca4f8deb2be6970f048df` |
| Collection receipt | `103132c16f98676b2f655be643299d4e3515c2a746a6c870bf1cc2a885102a3a` |

For the earlier 5b91ba4 collection use these values.

| Material | SHA-256 |
| --- | --- |
| Installed MIT wheel | `8421de13b0b1db747c25a29acc04f3abb8d1f374cb1b921559ffae5fea64ccb1` |
| Offline HTML | `345437bfada822851932926c5852fd71a4d2b515cee344da9be528c291a826a1` |
| Collection receipt | `3824dc17ff7304b6c2f0246a702fc06e551a54e14b2be571137eade09a649e25` |

Each demonstration used its key for idempotency and no private submission binding. The checker can therefore reconstruct the very first link as well as all later event hashes. It folds the usage patches and checks the complete expected frame at **each of 243 positions**, including timestamps, status, decision, header and running totals. It checks the active inventory, archived model data and text report references. A separate trusted receipt also pins HTML and report bytes. A consistent archive does not establish that a method will transfer to a new application.

## Rebuild and evaluate

From a checkout, select a fresh directory for each new recording. Use an environment with the server extra for the first command. The final optional check needs Playwright and an installed Chromium.

```sh
python -IB docs/implementation/observatory/replay.py local-records
python -ISB docs/implementation/observatory/verify_replay.py local-records --save-receipt local-receipt.json
python -B -m docs.implementation.operations.review_gallery local-records \
  --receipt local-receipt.json --browser /usr/bin/chromium --output screenshots
```

The [interaction and alteration check](../review_gallery.py) rejected ten changed copies, including early decisions and charges, added or missing events or recordings, changed limits, a writable profile, modified model data and an edited pinned text report. In headless Chromium with networking disabled, both studies opened and supported changing comparisons. All twelve JSON downloads and the four-step AdaptiveLoop prefix matched byte for byte. Checks alternated 375 and 1,360 pixel widths. No work could be started from a method or recording. These are local checks of one browser and build.

For the historical collection use `--receipt docs/implementation/observatory/receipt.json` with its original folder. This option is required to accept the older inventory. For [application or watched journal exports](../downloads.md), compare to the original owner or an independently retained file fingerprint.
