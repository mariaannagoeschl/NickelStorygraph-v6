# Firmware 6.x Port – Design

## Intent

NickelStorygraph currently targets Kobo firmware 4.x (Qt 5, pgaskin/NickelHook, NickelTC). The owner has a device on firmware 6.x (Qt 6.5.2) and wants the plugin to run there. This repository (`NickelStorygraph-v6`) becomes a 6.x-only build. Qt 5 / firmware 4.x support is dropped here, not maintained in parallel.

The reference for how to do this is the experimental `qt6-support` branch of [nicoverbruggen/NickelMenu](https://github.com/nicoverbruggen/NickelMenu) together with its NickelHook fork (branch `qt6-support`).

## Goals

- `libstorygraph.so` builds against Qt 6.5.2 with the `arm-kobo-linux-gnueabihf-` toolchain and loads under firmware 6.x.
- All existing features keep working on 6.x: progress sync, auto-link, edition management, book status, journal, annotation sync, reviews, settings, home screen tab bar menu.
- A missing or changed Nickel symbol disables only the feature that depends on it, never the whole plugin. Each disabled feature is logged with the reason.
- A single install package the owner copies to `.kobo/` and that sets up everything (plugin, CLI, example config) on first start.
- Symbols are verified against the real 6.x `libnickel.so.1.0.0` before any hook code is changed.

## Non-goals

- Firmware 4.x / Qt 5 builds.
- Firmware 5.x specifically (may work as a side effect since 5.18 is also Qt 6.5.2, but is not tested).
- New features or UI changes.
- Changing the StoryGraph scraping logic in the Rust CLI, except where the Kobo database schema forces it.

## Anti-goals

- The plugin silently not loading at all because one non-essential symbol is missing. This is the failure mode approach A exists to prevent.
- Writing outside the paths the package or the first-start setup is supposed to touch, or corrupting Nickel memory through undersized allocations.
- Breaking NickelMenu (Qt6 fork) or other mods installed next to it.

## Constraints

- Target: Qt 6.5.2, C++17, `arm-kobo-linux-gnueabihf-` toolchain (kobuild images, as used by the NickelMenu fork).
- Packaging on 6.x: the package may only contain the plugin library (`usr/local/Kobo/imageformats/libstorygraph.so`). Files under `/mnt/onboard` must be created by the plugin on first start (NickelMenu fork uses `embed_resources.py` for this; it writes files as 0644).
- The `libnickel.so.1.0.0` of firmware 6.x is not available locally. It is obtained from an official Kobo firmware image (`rootfs.img`, zstd-compressed, extracted with `debugfs`), following the NickelMenu fork's CI.
- No device-side debugging beyond `nh_log` and the existing "Save system logs" setting. Testing happens only on the owner's device.
- Hook code keeps the existing `-Werror` flags; Qt 6 deprecation warnings must be fixed, not silenced, unless a fix is impossible (then suppress the single warning locally and note why in the commit).
- User rules for new code: arrow functions, no new comments, no emojis.

## Approaches

Considered:

- **A. Full port with per-feature symbol guards (chosen).** Port every feature, make every Nickel symbol and hook optional, gate each feature on its own dependencies (like the NickelMenu fork), take allocation sizes from Nickel's Qt metatype symbols where exported, embed the CLI in the plugin and make it executable on first start. More work, but no all-or-nothing failure on an unverified firmware.
- **B. Minimal port.** Switch build and packaging, fix only the symbols the check reports as missing, keep the 49 dlsyms and the `setVolume` hook mandatory. Faster, but any mismatch makes the plugin silently not load, which is the hardest failure to diagnose without device logs.
- **C. NickelMenu-config entry points calling the CLI, drop own hooks.** Rejected: loses all custom dialogs (journal, reviews, goals, feed).

The owner picked **A**.

## Decided parts of the how

### 1. Symbol check (first, before any other change)

- A script in `tools/` downloads a 6.x firmware image, extracts `libnickel.so.1.0.0` (zstd + `debugfs`, as in the NickelMenu fork CI), and compares it with `nm -D --defined-only`.
- Input: every `.sym` from `NickelStorygraphHook[]` and every `.name` from `NickelStorygraphDlsym[]` in `hook/src/nickelstorygraph.cc`, extracted from the source, not hand-maintained.
- Additionally checks metatype/size symbols for every type currently allocated with a fixed `calloc` (see 4).
- Output: a table of found / missing symbols. For missing ones, list candidate symbols in libnickel with the same class and method name (demangled), so changed signatures are easy to spot.
- The script runs in Docker (user rule), so it works on Windows.
- The firmware to check against is the owner's device: **Kobo Libra Colour, firmware 6.0.279225**.

### 2. Build system

- `hook/NickelHook` submodule switches to the NickelMenu author's NickelHook fork, branch `qt6-support`.
- `hook/Makefile`: `Qt6Widgets Qt6Network`, `NH_QT_MAJOR=6`, C++17, Qt 6 pkg-config.
- New toolchain image based on kobuild (as in the NickelMenu fork), replaces `.forgejo/nickeltc`. `tools/build.sh` from the NickelMenu fork is the template.
- Rust CLI target stays `arm-unknown-linux-gnueabihf` (rustls, bundled SQLite, no firmware library dependency); only the container it builds in changes.
- `justfile` recipes stay the entry point (`build-tc`, `build-package`, ...), adapted to the new image.
- CI: the existing Forgejo workflow is adapted to the new image. GitHub Actions per user rule is a follow-up, not part of this port.

### 3. Packaging and first-start setup

- Package is `Kobo.tgz` (the 6.x format used by the NickelMenu fork), extracted by the firmware into `/usr/local/Kobo`. It contains only `imageformats/libstorygraph.so`. Installed by copying it to `.kobo/` on the device.
- `config_example.ini` and the Rust CLI binary are embedded into the plugin as Qt resources (a second `.qrc`), not via NickelHook's `embed_resources`, because that mechanism only writes missing files as 0644 and never updates them (call made while planning).
- On plugin init, if `/mnt/onboard/.adds/NickelStorygraph/cli` is missing or differs from the embedded version, the plugin writes it and sets it executable with `QFile::setPermissions`. `config_example.ini` is (re)written the same way. `config.ini` and `settings.ini` are never overwritten.
- If writing or chmod fails, all CLI-dependent features are disabled and an error dialog explains it on first use; the plugin still loads.
- Uninstall (`NickelStorygraph_uninstall` file) keeps working and removes the written files.
- `uninstall_xflag` (`/mnt/onboard/.adds/NickelStorygraph`) is removed from `nh_info` (call made during design review). NickelHook uninstalls when that path is missing, and on 6.x the package no longer creates it, so a fresh install would remove itself before init. Deleting the folder no longer uninstalls; the README's "Alternatively delete `.adds/NickelStorygraph/`" uninstall path is replaced by the uninstall flag file only.
- Existing files from an earlier 4.x install (call made during design review): `config.ini` and `settings.ini` are kept and read as before; an existing `cli` is replaced because it differs from the embedded one.

### 4. Allocation

- The 12 fixed `calloc` sizes in `nickelstorygraph.cc` (TouchLabel, N3ButtonLabel, TouchCheckBox, NickelTouchMenu, MenuTextItem, KeyboardReceiver x2, TouchLineEdit, SettingContainer, TouchTextEdit, PowerTimer, MainNavButton) are allocated through the NickelHook fork's `nh_native_storage` helper (`native.h`), which the NickelMenu fork uses for MainNavButton, NickelTouchMenu and MenuTextItem and which uses Nickel's Qt 6 metatype information where available.
- Where no size symbol exists, keep a fixed size but raise it with a generous margin. MainNavButton at 256 bytes is the highest-risk one; it gets the metatype size or is disabled.

### 5. Hooks and symbols

- Every entry in `NickelStorygraphHook[]` and `NickelStorygraphDlsym[]` becomes optional, including `ReadingController::setVolume`.
- Features and their dependencies are grouped; each group checks its symbols at init and disables itself if one is missing:
  - Core UI (call made during design review): `MainWindowController::sharedInstance`, `currentView`, `pushView`. Every UI group below depends on it. If core UI or the dialogs group is off, errors that would show a dialog (e.g. CLI setup failure) are only logged.
  - Reading entry point and sync: `ReadingController::setVolume`, `Content::*`, `ReadingView::getCalculatedReadProgress`
  - In-book toolbar icon: `ReadingMenuView` constructors
  - Home screen tab bar: `MainNavView` constructor, `MainNavButton::*`
  - Dialogs / menus / keyboard / settings widgets: `N3Dialog*`, `NickelTouchMenu`, `MenuTextItem`, `TouchLabel`, `TouchLineEdit`, `TouchTextEdit`, `KeyboardReceiver`, `KeyboardFrame`, `SearchKeyboardController`, `SettingContainer`, `TouchCheckBox`, `N3ButtonLabel`, `ConfirmationDialog*`
  - Wi-Fi: `WirelessWorkflowManager::*`, `WirelessManager::sharedInstance`
  - Daily sync timer: `PowerTimer::*`
  - English (UK) locale: `SupportedLocales::supportedLocales`
- Changed signatures found by the symbol check are updated to the 6.x mangled names; Qt 6 type differences in parameters (e.g. `QList` vs `QVector`) are handled in the function pointer typedefs.
- The executable-memory check from the NickelMenu fork is adopted.
- All disabled groups are logged via `nh_log` once at init.

### 6. Coexistence

Mods on the owner's device: NickelMenu (Qt6 fork), NickelHome, NickelModManager. NickelHardcover is not installed and has no 6.x build.

- The NickelHardcover chaining (`_nh_ReadingController__setVolume`, `_nh_ReadingMenuView__constructor*` lookups via `libhardcover.so`) is deleted.
- The manual chaining into NickelMenu (`_nm_menu_hook2`) is removed. The NickelHook fork keeps previous hooks in the call chain, so calling the original is enough. The builder confirms this by reading the NickelHook fork's hook code before removing it. If the fork does not chain, the manual chaining stays and is adapted to the fork's library names.
- The builder reads the sources of NickelHome and NickelModManager and lists which Nickel symbols they hook. Any overlap with ours (especially `MainNavView` and `ReadingMenuView` constructors) must be covered by the fork's chaining and tested on the device with all three mods installed.

### 7. Rust CLI and Kobo database

- Builder compares the SQLite schema used by the CLI (reading position, annotations/bookmarks, content metadata) with a `KoboReader.sqlite` from the owner's 6.x device and adapts queries if columns or tables changed.

### 8. Docs

- README: installation, uninstall, building and architecture sections updated for 6.x; the firmware 5.x note replaced with a 6.x-only statement.

## Order of work

1. Symbol check script and report.
2. Build system and toolchain on Qt 6; plugin compiles.
3. Packaging and first-start setup.
4. Hook and symbol changes (optional symbols, feature groups, changed signatures, allocation sizes, coexistence).
5. Kobo database schema check in the CLI.
6. Device test on the owner's 6.x device, README update.

Device checkpoints (call made during design review): the owner installs a test build after step 3 (plugin loads, files are created, CLI runs) and after step 4 (each feature group), and sends the log from "Save system logs". For step 5 the owner copies `.kobo/KoboReader.sqlite` from the device via USB.

## Left to the builder

- Exact script language and Docker image for the symbol check.
- How the embedded CLI version is compared (hash or size + embedded version string).
- Exact margin for fixed allocation sizes without metatype symbols.
- Internal structure of the feature-group checks.
- How the Qt 6 deprecation fixes are done in detail.
