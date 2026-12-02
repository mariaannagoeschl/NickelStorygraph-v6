# Firmware 6.x Port Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build and run NickelStorygraph on Kobo firmware 6.0.279225 (Qt 6.5.2, Libra Colour) with every Nickel dependency optional per feature.

**Architecture:** The Qt/C++ hook moves to the NickelHook `qt6-support` fork and the kobuild Qt 6 toolchain. The Rust CLI and `config_example.ini` ship inside the plugin as Qt resources and are written to `/mnt/onboard` on init. Every hook and dlsym is optional; features check their own symbols and switch off alone.

**Tech Stack:** C++17, Qt 6.5.2 (Widgets, Network), NickelHook fork (`https://github.com/nicoverbruggen/NickelHook`, branch `qt6-support`), `ghcr.io/nicoverbruggen/kobuild:qt6-v0.5.3`, Rust (`arm-unknown-linux-gnueabihf`, rusqlite), Python 3 for tooling, Docker, just.

**Spec:** [docs/2026-12-02-firmware-6-port-design.md](2026-12-02-firmware-6-port-design.md)

## Global Constraints

- Target firmware: Kobo Libra Colour, 6.0.279225, Qt 6.5.2. No Qt 5 / firmware 4.x build remains.
- Toolchain: `arm-kobo-linux-gnueabihf-`, `-std=gnu++17`, `NH_QT_MAJOR=6`.
- Keep `-Wall -Wextra -Werror`. Fix Qt 6 deprecations; suppress a single warning locally only if a fix is impossible.
- Package: `Kobo.tgz` containing only `imageformats/libstorygraph.so`.
- Never overwrite `config.ini` or `settings.ini`.
- A missing symbol disables only its feature group; the plugin always loads.
- New code: arrow functions (lambdas for local helpers), no comments, no emojis.
- All tooling runs in Docker so it works from Windows.
- Per user rule: after each task, stop and give the user a commit message (conventional commit, subject line only). The user commits.

## Review Focus

1. Fresh install on a device without `.adds/NickelStorygraph`: plugin must install itself, create the folder and files, and must not uninstall itself. Covered in Task 3, device checkpoint.
2. Install over an earlier 4.x copy: existing `config.ini` and `settings.ini` stay byte-identical, the old `cli` is replaced and executable. Covered in Task 3, device checkpoint.
3. Onboard storage not writable at init (USB session, full storage): plugin loads, CLI features off, reason in log, no crash. Covered in Task 3, device checkpoint.
4. NickelMenu fork and NickelHome loaded together with ours: NickelMenu's tab bar button and ours both appear; NickelHome still hides its widgets. Covered in Task 6, device checkpoint.
5. Opening a book when only the toolbar symbols are missing: progress sync still runs. Covered in Task 4, device checkpoint (log shows `toolbar=off`, `reading=on`, sync succeeds).

---

### Task 1: libnickel symbol check

**Files:**
- Create: `tools/symcheck/Dockerfile`
- Create: `tools/symcheck/symcheck.py`
- Create: `tools/symcheck/test_symcheck.py`
- Create: `docs/2026-12-02-libnickel-6.0.279225-symbols.md` (generated report, committed)
- Modify: `justfile` (recipe `symcheck`)
- Modify: `.gitignore` (`tools/symcheck/cache/`)

**Interfaces:**
- Produces: `extract_symbols(source: str) -> list[tuple[str, str]]` returning `(kind, mangled)` with kind `hook` or `dlsym`; `check(symbols, exported: set[str]) -> list[Result]`; `just symcheck <firmware-url> <sha256>` writes the report. Tasks 4 and 5 read the report.

- [ ] **Step 1: Write failing tests in `tools/symcheck/test_symcheck.py`**

```python
def test_extracts_hook_and_dlsym():
    src = '''{ .sym = "_ZN17ReadingController9setVolumeERK6VolumeRK8Bookmark", .sym_new = "x" },
             { .name = "_ZNK7Content5getIdEv", .out = y },'''
    assert extract_symbols(src) == [
        ("hook", "_ZN17ReadingController9setVolumeERK6VolumeRK8Bookmark"),
        ("dlsym", "_ZNK7Content5getIdEv"),
    ]

def test_real_source_has_all_entries():
    src = open("hook/src/nickelstorygraph.cc", encoding="utf-8").read()
    syms = extract_symbols(src)
    assert len([s for s in syms if s[0] == "hook"]) == 5
    assert len([s for s in syms if s[0] == "dlsym"]) == 54

def test_missing_symbol_lists_candidates_by_class_and_method():
    exported = {"_ZN18ConfirmationDialog7setTextERK7QStringb"}
    [r] = check([("dlsym", "_ZN18ConfirmationDialog7setTextERK7QString")], exported)
    assert r.found is False
    assert r.candidates == ["_ZN18ConfirmationDialog7setTextERK7QStringb"]
```

Also extract and check the size/metatype symbols `nh_native_storage` needs for each of the 12 calloc'd types (TouchLabel, N3ButtonLabel, TouchCheckBox, NickelTouchMenu, MenuTextItem, KeyboardReceiver, TouchLineEdit, SettingContainer, TouchTextEdit, PowerTimer, MainNavButton); read `hook/NickelHook/native.h` (after Task 2 switches the submodule, or from the fork on GitHub now) to learn which symbol names it looks up, and add a test for that list.

- [ ] **Step 2: Run tests, expect FAIL** (`docker run ... python -m pytest tools/symcheck`): `extract_symbols` not defined.

- [ ] **Step 3: Implement `symcheck.py`**

Regex on `.sym = "..."` and `.name = "..."`. Candidates: demangle with `c++filt`, match exported symbols with the same `Class::method` prefix. Firmware pipeline exactly as the NickelMenu fork CI:

```sh
curl --fail --location --retry 3 --output firmware "$URL"
echo "$SHA256  firmware" | sha256sum --check
unzip -p firmware update.tar > update.tar
tar -xOf update.tar rootfs.img | zstd -dq -o rootfs.img
debugfs -R 'dump /usr/local/Kobo/libnickel.so.1.0.0 libnickel.so.1.0.0' rootfs.img
nm -D --defined-only libnickel.so.1.0.0
```

Dockerfile: `python:3-slim` plus `binutils-multiarch zstd e2fsprogs unzip curl`, `pytest`. Cache the extracted `.so` in `tools/symcheck/cache/<sha256>/`. Report is a markdown table: kind, mangled, demangled, found, candidates.

- [ ] **Step 4: Run tests, expect PASS.**

- [ ] **Step 5: Get the firmware URL.** Ask the user for the Libra Colour 6.0.279225 download URL and SHA-256. If they have none, use the Clara Colour image of the same version from the NickelMenu fork CI (`https://ereaderfiles.kobo.com/firmwares/kobo12/Oct2026/qt6-update-6.0.279225.zip`, SHA-256 from that repo's `.github/workflows/qt6-firmware.yaml`) and say in the report header that it is a different device of the same firmware build.

- [ ] **Step 6: Run `just symcheck <url> <sha256>`**, commit the generated report. Expected: report lists all 59 entries plus size symbols, each found or with candidates.

- [ ] **Step 7: Stop.** Summarise missing symbols to the user. Commit message: `feat: add libnickel symbol check for firmware 6.x`

---

### Task 2: Qt 6 toolchain and build

**Files:**
- Modify: `.gitmodules`, `hook/NickelHook` (submodule to `https://github.com/nicoverbruggen/NickelHook.git`, branch `qt6-support`, pin the commit the NickelMenu fork pins: `03abed0`)
- Modify: `hook/Makefile`
- Modify: `justfile` (`build-tc`, `build-hook`, `build-cli`, `build`, `clean`)
- Modify: any `hook/src/**` file that fails to compile under Qt 6

**Interfaces:**
- Produces: `just build-hook` -> `hook/libstorygraph.so` (ARM, Qt 6); `just build-cli` -> `cli/target/arm-unknown-linux-gnueabihf/release/nickel-storygraph-cli`.

- [ ] **Step 1: Switch submodule** and `git submodule update --init`.

- [ ] **Step 2: Makefile.** `NH_QT_MAJOR = 6`; `PKGCONF += Qt6Widgets Qt6Network`; keep current CFLAGS/CXXFLAGS warnings; add the `MOC`, `RCC` and `NICKELHOOK` overrides `NickelHook.mk` requires for Qt 6 (copy from NickelMenu fork `Makefile`).

- [ ] **Step 3: justfile.** `build-hook` runs make inside `ghcr.io/nicoverbruggen/kobuild:qt6-v0.5.3` pinned by the digest from the NickelMenu fork's `tools/build.sh`, invoked like that script (`--network none`, `--entrypoint sh`, `make clean all strip`). `build-cli` keeps the existing `.forgejo/nickeltc` image (Rust only). `build-res` unchanged.

- [ ] **Step 4: Run `just build-hook`.** Expected first run: compile errors (Qt 6 API, deprecations). Fix each at its source; re-run until it links.

- [ ] **Step 5: Verify:** `file hook/libstorygraph.so` -> `ELF 32-bit LSB shared object, ARM`; `arm-kobo-linux-gnueabihf-readelf -d hook/libstorygraph.so | grep NEEDED` lists `libQt6Widgets.so.6` and no `libQt5*`. `just build-cli` succeeds.

- [ ] **Step 6: Stop.** Commit message: `build: switch hook to qt6 nickelhook fork and kobuild toolchain`

---

### Task 3: Packaging and first-start install

**Files:**
- Create: `hook/res/payload.qrc` (prefix `/nickelstorygraph/payload`, files `cli`, `config_example.ini`)
- Create: `hook/src/install.h`, `hook/src/install.cc`
- Modify: `hook/Makefile` (`QRCS += res/payload.qrc`)
- Modify: `hook/src/files.h` (add `config_example`)
- Modify: `hook/src/nickelstorygraph.cc` (remove `.uninstall_xflag`; call install in `nickelstorygraph_init`; uninstall also deletes `config_example.ini`)
- Modify: `justfile` (`build` copies the CLI binary to `hook/res/cli` before `build-hook`; `package` builds `Kobo.tgz`; `copy-package`, `clean`)
- Modify: `.gitignore` (`hook/res/cli`, `Kobo.tgz`)
- Modify: `.forgejo/workflows/build.yml` (run `just build package`, upload `Kobo.tgz`)

**Interfaces:**
- Produces: `namespace Install { bool run(); bool cliReady(); }` in `install.h`. `cliReady()` is false if the CLI could not be written or made executable. Task 4 gates CLI-dependent features on it.

- [ ] **Step 1: Implement `Install::run()`.** `QDir().mkpath(Files::adds_directory)`. For each payload file: compare SHA-256 (`QCryptographicHash`) of the resource with the file on disk; if missing or different, write with `QSaveFile`, then `QFile::setPermissions` (`cli`: owner/group/other read+exec plus owner write; `config_example.ini`: 0644). Log each action and every failure with `nh_log`. Never touch `config.ini`/`settings.ini`.

- [ ] **Step 2: Package recipe.** `tar -czf Kobo.tgz --transform="s,hook/libstorygraph.so,imageformats/libstorygraph.so," hook/libstorygraph.so`. Verify: `tar -tzf Kobo.tgz` prints exactly `imageformats/libstorygraph.so`.

- [ ] **Step 3: Build:** `just build package`. Expected: succeeds; `Kobo.tgz` < 32 MiB.

- [ ] **Step 4: Device checkpoint 1 (user).** Ask the user to run these and send the "Save system logs" output:
  - a. Fresh: remove `.adds/NickelStorygraph`, copy `Kobo.tgz` to `.kobo/`, eject. Expected: after reboot the folder exists with `cli` and `config_example.ini`; plugin still installed after a second reboot.
  - b. Upgrade: put back an old `config.ini` + `settings.ini` and a dummy `cli`, reboot. Expected: config files unchanged (compare hashes), `cli` replaced, "Sync now" runs the CLI.
  - c. Uninstall: create `NickelStorygraph_uninstall`, reboot. Expected: plugin and folder gone.
  - Log must show `Install::run` results. Device behaviour for Review Focus 3 (storage not writable) is checked by reading the log path for a failed write; if it cannot be reproduced, say so in the summary.

- [ ] **Step 5: Stop.** Commit message: `feat: ship cli in plugin and package as Kobo.tgz for firmware 6.x`

---

### Task 4: Optional symbols, feature groups, allocation

**Files:**
- Create: `hook/src/features.h`, `hook/src/features.cc`
- Modify: `hook/src/nickelstorygraph.cc` (all entries `.optional = true`; calloc sites; init logs features)
- Modify: call sites that use gated symbols (`menucontroller.cc`, `synccontroller.cc`, `cli.cc`, `settings/*`, `widgets/*`, dialogs). Find them with `grep -rn "<pointer name>" hook/src`.

**Interfaces:**
- Consumes: `Install::cliReady()` (Task 3).
- Produces in `features.h`:

```cpp
namespace Features {
bool coreUi();
bool reading();
bool toolbar();
bool homeNav();
bool dialogs();
bool wireless();
bool dailySync();
bool ukLocale();
void validate();
void log();
}
```

Group membership exactly as spec section 5 ("Hooks and symbols"). `reading()` also requires `Install::cliReady()`. `dialogs()`, `toolbar()`, `homeNav()` also require `coreUi()`.

- [ ] **Step 1: Mark every `nh_hook` and `nh_dlsym` entry optional.**

- [ ] **Step 2: `Features::validate()`** sets each resolved pointer to `nullptr` if it is not in executable memory, using the NickelHook fork's executable check (`nh_executable` / `nh_native_range(ptr, 2, PF_R | PF_X)` as NickelMenu `nm_init` does). Called first in `nickelstorygraph_init`, followed by `Features::log()` which prints one line: `features: coreUi=on reading=on toolbar=off ...`.

- [ ] **Step 3: Gate call sites.** Each entry point checks its group and returns early with an `nh_log` line. When `dialogs()` is off, error paths only log (no `ConfirmationDialogFactory` call). `PowerTimer` setup only when `dailySync()`. Wi-Fi connect only when `wireless()`; otherwise CLI runs without connecting and reports network errors as before.

- [ ] **Step 4: Allocation.** Replace each of the 12 `calloc(1, N)` in `nickelstorygraph.cc` with `nh_native_storage("<Type>", <fallback>)` from `NickelHook/native.h` (check its exact signature there). Fallbacks: twice the current value (MainNavButton 512, others 1024 or 4096 accordingly). If `nh_native_type("MainNavButton").isValid()` is false, `homeNav()` is off.

- [ ] **Step 5: Build:** `just build package`. Expected: builds without warnings.

- [ ] **Step 6: Stop.** Commit message: `feat: make nickel symbols optional with per-feature gating`

---

### Task 5: Apply changed 6.x signatures

**Files:**
- Modify: `hook/src/nickelstorygraph.cc` (mangled names, function pointer typedefs)
- Modify: `docs/2026-12-02-libnickel-6.0.279225-symbols.md` (re-run)

**Interfaces:**
- Consumes: report from Task 1.

- [ ] **Step 1:** For every symbol marked missing in the report: if one candidate matches, update the mangled name and the typedef parameters to match the demangled signature (new trailing `bool` etc.; pass the value Nickel's own callers pass, found in the NickelMenu fork source if it uses the same function, otherwise `false`/default and note it in the commit summary to the user). If there is no candidate, leave it; its feature stays off.

- [ ] **Step 2: Re-run `just symcheck`.** Expected: every remaining missing entry is listed in the user summary with the feature it disables.

- [ ] **Step 3: Build:** `just build package`.

- [ ] **Step 4: Stop.** Commit message: `fix: update nickel symbols for firmware 6.0.279225`

---

### Task 6: Coexistence

**Files:**
- Modify: `hook/src/nickelstorygraph.cc` (remove NickelHardcover and NickelMenu chaining: `nmHandle`/`nmMenuHook2`/`nickelMenuDetected`, `hcHandle`/`hc*` pointers, the related comment blocks and branches in the hooks)
- Modify: `hook/src/files.h` (remove `nickelmenu_config_entry` and its uninstall call)

- [ ] **Step 1: Confirm chaining in the fork.** Read `hook/NickelHook/nh.c` `nh_dlhook`: when the GOT slot already points into another library, `*out` must receive that previous hook. If not, stop and report to the user before changing code.

- [ ] **Step 2: Check other mods.** Read the sources of `https://github.com/nicoverbruggen/NickelHome` and `https://github.com/nicoverbruggen/NickelModManager`; list every Nickel symbol they hook. Report overlaps with our five hooks to the user.

- [ ] **Step 3: Remove manual chaining.** Each `_nh_*` hook calls only its `out` pointer (the previous hook or original). Where the old code branched on `nickelMenuDetected` for menu placement in `MainNavView`, keep the placement code that worked with NickelMenu present, since the user always runs it.

- [ ] **Step 4: Build:** `just build package`.

- [ ] **Step 5: Device checkpoint 2 (user)**, with NickelMenu fork, NickelHome, NickelModManager installed. Send logs. Expected:
  - Home screen: NickelMenu button and StoryGraph button both visible; StoryGraph menu opens Currently Reading, Feed, Goals, Settings.
  - NickelHome widget hiding still works; NickelModManager "Manage Mods" lists StoryGraph.
  - In a book: StoryGraph icon in the toolbar; Sync now, auto-sync on close, journal, review, status, manual link, keyboard input in search all work.
  - Log `features:` line shows every group `on`, or names the missing symbol for each `off`.

- [ ] **Step 6: Stop.** Commit message: `refactor: rely on nickelhook chaining for mod coexistence`

---

### Task 7: Kobo database schema on 6.x

**Files:**
- Create: `cli/src/queries.rs` (the four SQL strings as `pub const`: `LIST_BOOKMARKS`, `JOURNAL_BOOKMARKS`, `ISBN_BY_CONTENT`, `TITLE_ATTRIBUTION`)
- Modify: `cli/src/commands/listbookmarks.rs:24`, `cli/src/commands/updatejournal.rs:143`, `cli/src/isbn.rs:331`, `cli/src/utils.rs:122`, `cli/src/main.rs` (mod)

**Interfaces:**
- Produces: the four constants above.

- [ ] **Step 1: Write failing test in `cli/src/queries.rs`:**

```rust
#[test]
fn queries_prepare_against_kobo_db() {
  let Ok(path) = std::env::var("KOBO_SQLITE") else { return };
  let conn = rusqlite::Connection::open_with_flags(&path, rusqlite::OpenFlags::SQLITE_OPEN_READ_ONLY).unwrap();
  for q in [LIST_BOOKMARKS, JOURNAL_BOOKMARKS, ISBN_BY_CONTENT, TITLE_ATTRIBUTION] {
    conn.prepare(q).unwrap();
  }
}
```

- [ ] **Step 2: Move the SQL into the constants**, use them at the four call sites. Run `cargo test` (host): PASS (skips without `KOBO_SQLITE`).

- [ ] **Step 3: Ask the user for `.kobo/KoboReader.sqlite` from the device**, run `KOBO_SQLITE=<path> cargo test queries_prepare_against_kobo_db`. Expected PASS. On failure, adapt the query to the 6.x schema (`sqlite3 <path> .schema Bookmark content`) and re-run.

- [ ] **Step 4: Stop.** Commit message: `test: verify cli queries against firmware 6.x database`

---

### Task 8: README

**Files:**
- Modify: `README.md`

- [ ] **Step 1:** Replace the firmware 5.x note with: supports firmware 6.x only (tested on Libra Colour 6.0.279225), experimental, depends on the NickelHook Qt 6 fork. Installation: copy `Kobo.tgz` to `.kobo/`. Uninstall: only via `NickelStorygraph_uninstall` (remove the "delete `.adds/NickelStorygraph/`" alternative). Building: new `just` recipes, Docker images, `just symcheck`. Architecture: CLI embedded in plugin and written on first start; feature groups and the `features:` log line. Acknowledgements: add the NickelMenu and NickelHook Qt 6 forks. Remove NickelHardcover chaining mention. No emojis.

- [ ] **Step 2: Stop.** Commit message: `docs: document firmware 6.x install, build and architecture`
