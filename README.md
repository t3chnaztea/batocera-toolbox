# Batocera Toolbox

> **Unofficial.** A community-made add-on, not affiliated with, endorsed by, or
> supported by the [Batocera](https://batocera.org) project or its maintainers.
> It runs *on top of* Batocera; "Batocera" is their project's name. Report
> Toolbox issues here, not to the Batocera team.

A couch-friendly, gamepad-driven utility **Port** for [Batocera](https://batocera.org).
One app, eleven modules: **Backup**, **Restore**, **ROMarr Sync**, **ROM Audit**,
**BIOS Check**, **Shaders**, **Library (1G1R)**, **Performance**,
**RetroAchievements**, **Crash Logs**, and **Controller setup**. It installs into the PORTS menu and runs entirely on the
machine, so you maintain your cabinet from the couch instead of SSHing in.

It uses a RetroArch RGUI look (phosphor green on near-black, double-line border,
monospace), so it feels native next to the rest of Batocera.

![Batocera Toolbox main menu](screenshots/01-main.png)

## Why

Batocera is great, but a few recurring chores still send you to a terminal:
backing up saves before an OS upgrade, figuring out *why* a game won't boot
(usually BIOS), spotting systems with missing scrape data, or applying a CRT
shader to the right systems. The Toolbox puts those on screen, drivable with a
gamepad.

Two design choices keep it trustworthy:

- **Version-aware BIOS checking.** Instead of shipping a hardcoded list of BIOS
  hashes that goes stale on the next Batocera release, the BIOS Check parses
  `batocera-systems` (the tool that ships *with* the OS), so the report always
  reflects whatever version you're actually running.
- **Push-only, dry-run-first backups.** Backup and Restore are plain `rsync`
  over SSH and **never pass `--delete`**. They can only add or update files,
  never remove them. Restore previews (dry-run) by default.

## Screens

| Backup | Restore | ROM Audit |
|---|---|---|
| ![Backup](screenshots/02-backup.png) | ![Restore](screenshots/03-restore.png) | ![ROM Audit](screenshots/04-audit.png) |

| BIOS Check | BIOS detail | Shaders |
|---|---|---|
| ![BIOS Check](screenshots/05-bios.png) | ![BIOS detail](screenshots/06-bios-detail.png) | ![Shaders](screenshots/07-shaders.png) |

| Library (1G1R) | 1G1R preview | Performance |
|---|---|---|
| ![Library systems](screenshots/09-library-systems.png) | ![1G1R preview](screenshots/10-library-preview.png) | ![Performance](screenshots/12-performance.png) |

| RetroAchievements | 1G1R apply all | Crash Logs |
|---|---|---|
| ![RetroAchievements](screenshots/13-retroachievements.png) | ![1G1R apply all](screenshots/11-library-confirm-all.png) | ![Crash Logs](screenshots/14-crash-logs.png) |

## Modules

### Backup / Restore
On-demand `rsync` to a server you own, over SSH. **Push-only** (no `--delete`).
Three backup tiers:

| Tier | Contents |
|------|----------|
| Small | `saves` (saves + states) + `system/configs` |
| Medium | Small + `roms` only. **No cover art, videos, or manuals** (scraped media folders are skipped to stay lean; `gamelist.xml` files are kept, so their art paths point at files this tier does not carry). Use Everything to keep art. |
| Everything | the whole `/userdata` tree + ROMs |

Backups land in `<dest>/userdata/...` and `<dest>/roms/`. **Restore** is the
mirror image: it pulls a category (`saves`, `configs`, `roms`, or the whole
`userdata` tree) back to `/userdata`, lists only the categories that actually
exist on the server, and **defaults to dry-run** so the first action always
previews. A real restore of `configs`, `roms`, or `userdata` arms an
EmulationStation restart: ES keeps gamelists in memory and saves them over
`gamelist.xml` (and `es_settings.cfg`) on a normal exit, which would undo the
restore. When Toolbox closes, the launcher SIGKILLs ES (so that save never
runs) and Batocera respawns it with the restored files. Leave via Toolbox, not
ES's own quit or power menu, until ES has restarted. See [Configuration](#configuration) to point it at your server.

### ROMarr Sync

If you run [ROMarr](https://github.com/BlizzHacker/romarr) (the *arr for
games) on a server, this is the last hop: ROMarr verifies downloads against
your No-Intro/Redump DATs and files them into a staging directory; this module
drains that staging into the live `/userdata/roms` and offers an
EmulationStation restart so the new games appear. Request a game from your
phone, sync it in from the couch.

- **Move, not copy** (`--remove-source-files`): staging stays a clean queue,
  nothing syncs twice. Never `--delete`; the sync only adds files locally.
- **Dry-run by default.** The first press always previews.
- **Slug translation.** ROMarr's platform slugs are not Batocera folder names;
  `core/romarr_sync.py:SLUG_MAP` carries the differences
  (`genesis-slash-megadrive` -> `megadrive`, `sms` -> `mastersystem`, ...). A
  slug that is neither mapped nor an existing local system folder is skipped
  and shown, never guessed into a new folder. Arcade slugs are deliberately
  unmapped: MAME/FBNeo sets are romset-version-locked and must not be dropped
  in loose.

Configure it in `settings.json` beside the backup block (same server and SSH
key as Backup; only the staging path is ROMarr-specific):

```json
{
  "backup":  { "host": "192.168.1.10", "port": 22, "user": "backup",
               "dest": "/srv/backups/batocera" },
  "romarr":  { "staging": "/srv/media/ROMs" }
}
```

Until both are set, the module shows "Not configured yet."

### ROM Audit
Fast, read-only dashboard. Per system: ROM count, scraped %, missing artwork,
gamelist orphans/duplicates, same-name dup count. Reads the live tree +
`gamelist.xml` only: it does not hash or verify against DATs. The scan shows a
live `N/total` progress bar and `Esc`/`B` cancels it back to the menu; read-only
scans (audit/BIOS/restore-list/library) all run on a crash-safe worker that
surfaces an error screen instead of hanging if something goes wrong.

### BIOS Check
Reports which BIOS files are missing or have the wrong hash per system, so "why won't this game
boot" is one screen instead of a guess. **Version-aware by construction:** it
parses `batocera-systems`, so the check tracks the installed OS version (no
hardcoded MD5 list to go stale). The installed version is stamped on the report.

The default view shows only the systems you actually play that have a real
problem. `X`/Space toggles to all systems with any problem; Enter drills into a
system to list the exact offending files (`MISSING` or `WRONG MD5`, then the
path). Batocera 44 calls a wrong-hash file `UNTESTED`; the Toolbox counts it
as a problem.

**Core-aware suppression.** `batocera-systems` reports the BIOS need of a
system's *default* core even when you've selected a different core that needs no
BIOS, so a working system can show up red. The checker reads each system's
selected core from `batocera.conf` and, when it matches a known BIOS-free core
(e.g. `colecovision` → `gearcoleco`), drops it from the problem list and marks
it `*` / teal. The header notes how many were hidden this way.

### Shaders
Per-system shader picker. It lists the shader presets that actually exist
under `/usr/share/batocera/shaders` + `/userdata/shaders`, shows what each
system uses now, and writes only a real preset (an invalid value is rejected
*before* anything is written). How it writes depends on your Batocera version:

- **Batocera 44 and newer** read shaders only from a shaderset, so the Toolbox
  keeps its own: `/userdata/shaders/configs/toolbox/rendering-defaults.yml`.
  Picking a shader adds the system to that file and sets
  `<system>.shaderset=toolbox`. Clearing it removes both, but never touches a
  shaderset you set by hand or any other set's files.
- **Batocera 43 and older** use `<system>-renderer.shader=<path>`, so that's
  the key it writes there.

A timestamped `batocera.conf.bak-toolbox-*` is written before each conf edit;
every other conf line is preserved.

### Library (1G1R)
**1G1R** ("1 Game 1 ROM") collapses a No-Intro/Redump set, which ships many
regional/revision variants of each game, down to one preferred copy per game.
Instead of moving or deleting files, the Toolbox **hides** the non-winners in
`gamelist.xml` (`<hidden>true</hidden>`), which is in-place, reversible, and
respects the hide-based curation Batocera already uses.

Gamelist-first (like Audit): it parses the No-Intro filenames in each `<game>`
entry, groups by base title, and picks a winner per group with the policy
**region `USA > World > Europe > Japan > rest` -> latest revision -> English
tiebreak**, dropping Beta/Proto/Demo/Sample/Program/Pirate/Aftermarket from
winner candidacy (`Unl` is kept: often the only copy). Multi-disc winners keep
**all** discs of the winning release; only other regions' discs hide.

Per-system flow: pick a system (the picker shows eligible systems with a
`GAMES / TO HIDE / SKIPPED` count) -> scroll the exact list of variants that will
be hidden -> confirm. Applying one system **returns to the systems list** (that
system drops off, since it's now deduped) rather than exiting, so you can work
through several in a row. `X` on the systems list is **apply ALL**: one confirm
dedupes every eligible system in a single pass (a per-system gamelist backup is
still written for each). **Guards (always on):** additive only (it only ever *adds*
`hidden`, never un-hides, so manual curation is preserved); never hides a
**Favorite**; **skips** groups with an ambiguous winner (true tie, no tiebreak),
leaving them visible and counted; **arcade families excluded entirely**
(`arcade/mame/fbneo/naomi/...` use short-code names where 1G1R is meaningless). A
`gamelist.xml.bak-toolbox-*` is written before the edit; un-hide in EmulationStation
to revert. Read-only until you confirm; no files are ever moved or deleted.

### Performance
Per-system **run-ahead** and **overclock** toggles, the latency/speed knobs that
otherwise live deep in the RetroArch menus. Run-ahead uses the uniform key pair
(`<system>.runahead` + `.secondinstance`); overclock is offered only for systems
with a verified key map (`3do.cpu_overclock`, `nes.fceumm_overclocking`,
`snes.overclock_superfx`, `fbneo.fbneo-cpu-speed-adjust`) since each emulator
spells it differently. `X` toggles a row in memory; `Enter` applies all staged
changes at once, writing `batocera.conf` with a timestamped backup (same safety
as Shaders). Changes take effect on the next game launch (no ES restart).

### RetroAchievements
Read-only profile view. Reads the username + connect token from `batocera.conf`
and fetches a live summary (points / softcore) from RetroAchievements (a real
`User-Agent` header is sent, or the endpoint returns 403). The richer
recent-unlocks feed needs a separate **web API key** (from retroachievements.org
→ Settings → Keys); drop it in `settings.json` as
`retroachievements.web_api_key` and the view adds the unlock list. Network calls
run on a worker thread with a short timeout; the JSON parsers are unit-tested.
Writes nothing.

### Crash Logs
Read-only crash/log viewer, so "why did that game die" is one screen instead of
an SSH session. It leads with a **last-launch card**: it parses Batocera's
`es_launch_stdout.log` (the `emulatorlauncher.py` launch markers) for the most
recent launch and shows the game, `system / emulator`, and a colored verdict:
green `clean exit (0)`, red `FAILED (exit N)`, or amber `no clean exit recorded
(hang or hard crash?)` when the run never returned. The error lines come from
`es_launch_stderr.log`. Below the card is a newest-first list of every file in
`/userdata/system/logs`; Enter tails one (a bounded read, so a huge `backup.log`
never loads whole), `X` jumps straight to `es_launch_stderr.log`. The
`core/logs.py` parsers are unit-tested; the module writes nothing.

### Controller setup
Keyboard always works (arrows / WASD, Enter = confirm, Esc = back, Space =
select). For a gamepad, button numbering varies by device, so on first launch
with an unmapped gamepad a short wizard learns your OK, Back, and X buttons
(X = SELECT, used for the in-app toggles). The mapping saves to
`/userdata/saves/ports/toolbox/controls.json`; re-run it any time from the main
menu. Stick directions are read from Batocera's own `es_input.cfg` for the
connected device.

## Install

On the Batocera machine (recommended), from an SSH shell:

```bash
curl -fsSL https://raw.githubusercontent.com/t3chnaztea/batocera-toolbox/v0.4.2/install.sh | bash
```

It downloads the Toolbox, installs it into the PORTS menu with its icon and
description, and (in an interactive shell) runs a short onboarding wizard
(optional backup target + the bezel fix below). No `git` needed; Batocera
already ships Python, pygame, rsync, and curl. The wizard uses whiptail
when it's there and plain prompts when it isn't (Batocera 44 dropped it).

That one-liner pins to the **`v0.4.2`** release for a reproducible install. For
the rolling latest, swap `v0.4.2` for `main` (or set `TOOLBOX_REF=main`). As
with any `curl | bash` installer, this runs as root and trusts this repo. Read
[`install.sh`](install.sh) first if you'd rather not, or clone and run it
locally.

Lifecycle -- the same one-liner with a flag:

```bash
curl -fsSL https://raw.githubusercontent.com/t3chnaztea/batocera-toolbox/main/install.sh | bash -s -- --update      # re-pull latest (keeps your settings)
curl -fsSL https://raw.githubusercontent.com/t3chnaztea/batocera-toolbox/main/install.sh | bash -s -- --uninstall   # remove it (add --purge to also wipe settings.json)
curl -fsSL https://raw.githubusercontent.com/t3chnaztea/batocera-toolbox/main/install.sh | bash -s -- --config      # re-run the onboarding wizard
```

**Updating from the couch:** once a day the Toolbox asks GitHub for the latest
release. When there's a newer one, the title bar turns amber and the main menu
gets an **Update to vX.Y.Z** item, which runs that release's `install.sh
--update` for you. Your settings are kept, and EmulationStation restarts when
you close the Toolbox. That daily check is the only request the Toolbox makes
on its own; turn it off with `"update_check": false` in `settings.json`.

Or push from a dev machine instead:

```bash
./install.sh <your-batocera-ip>        # e.g. ./install.sh 192.168.1.50
```

**Bezel note:** Batocera applies a full-screen bezel to ports by default, which
overlays a frame on this app. If you see one, set `ports.bezel=none` in
`batocera.conf` so the Toolbox renders clean.

## Configuration

The Audit, BIOS, Shaders, and Controller modules need no setup. **Backup,
Restore, and ROMarr Sync** need a target server, which ships blank so nothing is assumed about
your network. Create
`/userdata/saves/ports/toolbox/settings.json` on the machine:

```json
{
  "backup": {
    "host": "192.168.1.10",
    "port": 22,
    "user": "backup",
    "dest": "/srv/backups/batocera"
  }
}
```

`dest` is the parent directory on the server; backup legs land in
`dest/userdata/...` and `dest/roms/`. Until this is set, Backup/Restore show a
"no backup target configured" message instead of doing anything.

Add `"update_check": false` to the same file to stop the daily update check.

## Architecture

```
toolbox/
  toolbox.sh            ES Ports launcher (installs to /userdata/roms/ports/Toolbox.sh)
  toolbox/              the python package (installs to /userdata/roms/ports/toolbox/)
    __main__.py         `python3 -m toolbox` entry; defers the pygame import
    core/               pure engine, no pygame, unit-tested
      config.py         paths + helpers (all roots env-overridable for tests)
      backup.py         rsync tiers, command building, progress parse, runner
      restore.py        pull a category back (mirror of backup, no --delete)
      audit.py          read-only ROM dashboard
      bios.py           version-aware BIOS check (parses batocera-systems)
      shaders.py        per-system shader picker (toolbox shaderset on v44+)
      library.py        1G1R dedup: hide redundant variants in gamelist.xml
      perf.py           per-system run-ahead + overclock toggles
      cheevos.py        RetroAchievements profile view (read-only)
      logs.py           crash-log viewer: parse last launch + tail logs
      romarr_sync.py    drain ROMarr's staging dir into /userdata/roms
      update.py         daily release check + in-app update
    ui/app.py           pygame state-machine UI (menu + all modules)
    ui/controls.py      keyboard + gamepad input, first-run button wizard
    assets/             bundled DejaVuSansMono.ttf
  tests/selftest.py     headless self-test (no pygame, no network)
```

The split is deliberate: every decision (rsync command building, BIOS parsing,
ROM classification) lives in pure `core/` functions that the self-test exercises
without pygame, a network, or a real `/userdata`.

## Test

```bash
python3 tests/selftest.py      # 287 assertions, no pygame/network needed
```

## More tiny tools for home labs

Agent skills: [unifi](https://github.com/t3chnaztea/unifi-skills) · [home-assistant](https://github.com/t3chnaztea/home-assistant-skills) · [batocera](https://github.com/t3chnaztea/batocera-skills) · [psn](https://github.com/t3chnaztea/awesome-psn-skills) · [arr-stack](https://github.com/t3chnaztea/arr-stack-skills)  
Retro cabinet: [batocera-holidays](https://github.com/t3chnaztea/batocera-holidays)  
Home server: [dell-ipmi-fan-control](https://github.com/t3chnaztea/dell-ipmi-fan-control) · [plex-preroll-roulette](https://github.com/t3chnaztea/plex-preroll-roulette)  
PlayStation: [awesome-psnstats](https://github.com/t3chnaztea/awesome-psnstats)  
Desktop: [fastfetch-macos-gradient-hud](https://github.com/t3chnaztea/fastfetch-macos-gradient-hud)

## License

MIT. See [LICENSE](LICENSE).
