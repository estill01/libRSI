# libRSI Exchange server kit

Use this kit when the machine sharing a registry does not run the optimizer. It contains the same Python payload, command line and browser files as the reviewed libRSI 0.3.0 candidate. The launcher exposes only the registry commands. It needs Python 3.12, 3.13 or 3.14, SQLite and the 14 locked web dependencies. Use a fresh environment for the registry. Keep full libRSI application installations separate.

## First look

Unpack the server kit, change into its directory and check its SHA-256 list against the copy you received. Do that before creating any environments or databases. On Linux with Python, venv and pip installed, run the following from the kit directory. Installing the web libraries may require access to your Python package index.

```sh
umask 077
sha256sum -c SHA256SUMS
python3 -m venv .server
.server/bin/python -m pip install --require-hashes --only-binary=:all: -r requirements.txt
.server/bin/python -m pip check
.server/bin/python -IB librsi-exchange.pyz demo demo.sqlite
.server/bin/python -IB librsi-exchange.pyz serve demo.sqlite
```

Open [the local registry](http://127.0.0.1:8700/). Select a package, inspect its study ranges and try **Check fit**. The ten sample packages are simulated. **Demo is public-read.** Keep it on loopback. Stop with Ctrl+C. For another visit, use only the final command. If a database already exists, creation refuses to replace it.

## Start a private group

Create a fresh database in its own directory outside the kit. An application can contribute a lesson and another can independently try it. Use a separate curator identity for review. Choose a new directory if you already have a group at this location.

```sh
umask 077
team="$HOME/librsi-team"
mkdir "$team"
run_librsi_exchange() { .server/bin/python -IB librsi-exchange.pyz "$@"; }
run_librsi_exchange init "$team/registry.sqlite" --name "Team research"
run_librsi_exchange info "$team/registry.sqlite" > "$team/registry.json"
run_librsi_exchange grant "$team/registry.sqlite" north --organization lab --role contributor --output "$team/north.key"
run_librsi_exchange grant "$team/registry.sqlite" east --organization lab --role contributor --output "$team/east.key"
run_librsi_exchange grant "$team/registry.sqlite" reviewer --organization lab --role curator --output "$team/reviewer.key"
run_librsi_exchange serve "$team/registry.sqlite"
```

Open the same local address and use **Connect** with the key for the intended role. Pass each application its own identity and the destination printed by `info` through your protected configuration channel. An application may share only what its owner authorized for that audience. A private sibling result can block a recommendation. It cannot count toward a requirement for an outside organization.

**Reading a package changes nothing in an application.** Before letting a result steer an investigation, the recipient registers two existing methods, budgets and runs a paired trial on fresh groups, then explicitly approves the recorded result. New evidence and expiry can prevent renewal. Only aggregates travel. Review descriptions, declared features and distribution rights before submission.

## Operations

The [operator guide](../../exchange-operations.md) describes membership, backups, restore, API requests and a separate public-read setup. For this kit, replace the prefix `python -m librsi.exchange` with `.server/bin/python -IB librsi-exchange.pyz`. The sample service in that guide uses the full installation. The server kit also includes `librsi-exchange-server.service` for a dedicated deployment. For that unit, provision the server environment under `/opt/librsi`, place the application at `/opt/librsi/librsi-exchange.pyz` and initialize `/var/lib/librsi-exchange/registry.sqlite` as the `librsi` service account. Review the paths and run a restore drill before enabling a service. The sample unit was checked offline on Linux. No daemon was installed.

After stopping the private example, with the same shell and a fresh backup destination, run

```sh
run_librsi_exchange verify-log "$team/registry.sqlite"
run_librsi_exchange backup "$team/registry.sqlite" "$team/backup.sqlite"
run_librsi_exchange verify-log "$team/backup.sqlite"
```

Save the verified log head separately. A snapshot includes membership grants and retained results. Check the audience, compare the head and reconcile later withdrawals before replacing an active database. Use local storage with a single authority for writes. A public registry needs a new database, separate audience, independent curator organization, moderation, HTTPS termination, limits and monitoring. This kit starts no Internet service.

## Connect applications

Install the reviewed **full** libRSI wheel with the server extra in a separate application environment to run the HTTP [working example](../../../examples/shared_learning.py). It runs a temporary registry and four identities with generated packing problems. The [user guide](../../exchange.md) covers contribution, quantitative suitability, direct client use, grants and withdrawal. Browser calculations send the entered profile to the registry. Use local Python assessment for private assumptions.

The product and this kit use the MIT license. Python dependencies keep their own licenses. The archive includes no application data, keys, downloaded methods, optimization backends or local databases.
