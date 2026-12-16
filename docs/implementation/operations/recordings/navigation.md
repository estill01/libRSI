# Inspect a saved decision and reproduce the host check

[23b50bb receipt](navigation.json) · [Installed checks](../installed.md) · [Workspace](../workspace.md) · [Earlier viewer](delivery.md)

## Find the same investigation after checking its evidence

Use the [application walkthrough](../../../observatory.md#inspect-an-application).
With a reviewed label, the **Integer offset search** link should stay
visible as Observatory opens the journal. Wait for **Change verified at
pass end** and **18 adapter calls** underneath the name. Press Enter to
inspect the change from 4.5 to 1.5. Verification reused the two shadow
cases. The name, goal, outcome and strength of evidence convey different
information.

At 0d802b8 the completed check replaced the name with the outcome and
the task description. Reproducing the fresh installation from a review
bundle exposed the problem. In [23b50bb](https://github.com/estill01/libRSI/tree/23b50bb862b7e0a91b7595e95c690946564bd55f)
both Overview and Investigations keep the host name. A refreshed
Investigation list restores keyboard focus by identity while the entry
is still present.

The [browser driver](../browser.py) holds one real journal response
until the operator has focused the index link. It releases that response,
checks the name, cost, decision and focus, then follows the link using
the keyboard. The name check failed on the earlier wheel. The updated
one passed both routes at 360 and 1,360 pixels. A separate compressed
profile reopened with the approved captions on both widths. All 39
of its files remained byte identical. The ordinary live counter retained
its name and focus after completion. In that workspace check Chromium
issued 121 local requests and zero writes. Poll counts can vary.

From the checkout, with Playwright available to the driver and the
installed server in its own environment, run the two checks separately.

```sh
python -B -m docs.implementation.operations.browser --cli /path/to/bin/librsi \
  --browser /usr/bin/chromium --output /tmp/librsi-navigation --only learning
python -B -m docs.implementation.operations.browser --cli /path/to/bin/librsi \
  --browser /usr/bin/chromium --output /tmp/librsi-navigation --only workspace
```

## Check the files in the review bundle

Open `START.html` from the extracted folder. The three interactive
application records and separate demonstration catalog work offline.
Compare the bundle's `delivery.json` with [this independently available
receipt](navigation.json) before using the bundled code. Its SHA-256 is
`c3c5706aff82dfec5589ed065a7c300451896523f715d0bb31db965a10383630`.
Use the build-specific HTML and distribution hashes from that receipt.
The [catalog, application names, expected outcomes and verification
commands](delivery.md) remain the same.

The three full JSON files matched their original owners. With browser
networking disabled, the application viewers exposed all 39 steps at
both widths. Each intermediate export was also checked once against its
owner. The [separate demonstration check](../review_gallery.py)
reconciled 243 positions, opened two archived studies and checked thirteen
downloads. It rejected ten altered copies. These views preserve the
original observations. A new rendering of an old record provides no new
experimental outcome.

## Repeat a local check

The bundle contains the [installed driver](../installed.py) and its
four consumers. Start in the extracted directory with a fresh Python
3.12–3.14 environment. Installation needs dependencies from an index
or local cache. Choose a new output path without parent components.

```sh
python -m pip install './builds/librsi-0.3.0-py3-none-any.whl[server]'
python -IB docs/implementation/operations/installed.py --wheel builds/librsi-0.3.0-py3-none-any.whl --output ./audit
```

The MIT wheel with service support and normalized source distribution
with base dependencies installed into separate empty CPython 3.12.14
environments. Each matched the wheel's 479 library files and reproduced
the [five consumer decisions](../installed.md). Relative to 0d802b8, the
changed wheel entries were `history.js`, `workspace.js` and the wheel's
RECORD. The installed versions of dependencies stayed fixed on each
path. The [package comparison](../installed.py) gave
`1b177ca9fe1aa2612e7d3dad1ab595d1a5905f3af34c97e746132881c5e06963`.
The [485-input source digest](../local_review.py) was
`770f82a99299bbb3e92f79e1a545dbf50e2d60d032b3ecc8385b8d4a77b798e2`.
This evidence concerns the listed application checks. Production
qualification and independent effects have their own requirements.
