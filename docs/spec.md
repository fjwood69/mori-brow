# mori-brow: specification

mori-brow is a personal Chromium build for Windows on arm64 and x64, rebuilt from Stable releases. Its main addition is a fixed memory budget for background tabs, with the decision logic written in Rust.

The source, patches and build logs are public. The finished builds are not: they are encrypted, for personal use, and no support or downloads are offered.

## Goals

The thresholds are proposals to confirm after the first measurements.

- **Same browser on both architectures:** one source tree, one version number, two installers.
- **Prompt security updates:** every fully rolled-out Stable release installed within 48 hours on both architectures.
- **Predictable memory:** total tab memory stays under a set limit, with fewer tab reloads than Chromium's Memory Saver on Maximum.
- **Cheap to maintain:** no more than 20 upstream files changed on the daily branch.

Out of scope: public distribution of builds, phones, ChromeOS, macOS and Linux, and any replacement of Blink or V8.

## Features

### Included in stock Chromium

These need only a check in the first build: tab groups, vertical tabs, split view, Chrome Web Store extensions, installable web apps, Memory Saver, Energy Saver, passkeys through Windows Hello, separate profiles, PDF viewer, reading mode, developer tools, secure DNS and policy settings.

### Missing from stock Chromium

| Gap | Plan | Scope |
| --- | --- | --- |
| Automatic updates | Own updater that pulls from a private share | v1 |
| H.264 and AAC media | Two build settings; personal use only | v1 |
| Phishing and malware warnings | Personal Google API key, set on each PC and never in the build | v1 |
| Google sync and browser sign-in | Proton Pass for passwords, Floccus for bookmarks | v1 |
| Page translation | Translation extension | Later |
| Protected video (Widevine) and Gemini features | Use another browser | Out |

### Additions

| Feature | How | Scope |
| --- | --- | --- |
| Tab memory budget | Rust module, small C++ adapter | v1 |
| Never-unload list | Chromium's existing exceptions list | v1 |
| Private defaults: no third-party cookies, no usage reporting, secure DNS | Preset policies, no code changes | v1 |
| Ad blocking | uBlock Origin Lite, preinstalled | v1 |
| Rust toolbar and tab strip | Chromium change [9010322](https://chromium-review.googlesource.com/c/chromium/src/+/9010322), pinned to one revision | Later |

### Preinstalled extensions

uBlock Origin Lite, Proton Pass and Floccus are added by the `ExtensionSettings` policy in `normal_installed` mode, using Web Store update addresses. On PCs that aren't centrally managed, Chromium blocks such entries only when they come from outside the Web Store, so no patch is needed.

Some other policies are ignored on unmanaged PCs. Every preset policy must show as applied in `chrome://policy` before the base layer passes.

Chromium's own password saving is turned off by policy. Proton Pass, Floccus's Google Drive sign-in and Outlook on the web are each tested with third-party cookies blocked; any that fails gets a site exception.

### Bookmark sync

Floccus syncs through one encrypted file in Google Drive.

1. Export a backup of Chrome's bookmarks.
2. Turn off Chrome's own bookmark sync on every computer running Floccus.
3. Set up Floccus in Chrome first, with a passphrase kept in Proton Pass.
4. Connect mori-brow, with no bookmarks of its own yet, to the same file with the same passphrase.

## Architecture

All changes are a short series of patches on top of upstream Chromium. Nothing is merged into a long-lived fork.

| Layer | Contents | Daily branch (Stable) | Development branch (main) |
| --- | --- | --- | --- |
| 1. Base | Name, icon, own profile folder, build settings, preset policies | Yes | Yes |
| 2. Tab budget | Rust module, C++ adapter, budget setting | Yes | Yes |
| 3. Rust interface | Change 9010322 at a pinned revision, unmodified | No | Yes |

The program file keeps the name `chrome.exe`. Only the product name, icons, and the profile and registry paths change.

### Tab memory budget

The Rust module only makes the decision:

```rust
pub struct TabInfo {
    pub id: u64,
    pub memory_mb: u32,
    pub idle_secs: u32,
    pub can_unload: bool,
}

pub fn tabs_to_unload(tabs: &[TabInfo], budget_mb: u32) -> Vec<u64>;
```

A C++ adapter collects the figures from Chromium's performance manager, calls the module through cxx, and passes the result to Chromium's existing tab-discarding code.

1. Check every 30 seconds. Chromium refreshes memory figures only every 2 minutes, so the adapter requests an immediate refresh first.
2. Do nothing while total tab memory is within budget.
3. Over budget, rank the tabs that can be unloaded by memory multiplied by idle time, highest first. The product is calculated in 64 bits.
4. Unload a few tabs, refresh the figures, and repeat until the total is below 90% of the budget. Tabs can share a process, so unloading one may free less than its estimate.
5. Chromium's eligibility check sets `can_unload`. Visible, pinned, audible and recording tabs, tabs with unsaved form input, and sites on the never-unload list are always kept.
6. Tabs used in the last 10 minutes are also kept.
7. If nothing more can be unloaded, stay over budget rather than force it.

The budget covers tabs, not the browser, graphics or extension processes. The adapter and the tests must use the same memory measure. Chromium's discarding code counts resident memory; which one to use is decided from the phase 1 baseline.

The default is 6 GB, with an override on each PC. Memory Saver is off while the budget is active. Chromium's emergency unloading for low system memory stays on.

## Build and release

Everything is built on GitHub's standard runners for public repositories, which are free. No build tools are installed on any PC.

- **Stages:** GitHub stops a job after 6 hours, so a build is a chain of stages. Each packs its work tree for the next.
- **Encryption:** work archives and installers are encrypted before upload, because anyone signed in to GitHub can download a public repository's artifacts.
- **Settings:** [gn/common.gn](../gn/common.gn). The two versions differ only in `target_cpu`. The first full build, 159.0.8154.113 with 4 compile jobs, took 16 h 50 min for x64 and 24 h 38 min for arm64. If builds become too slow, the first settings to test are `use_thin_lto = false` and `chrome_pgo_phase = 0`.

### Release pipeline

1. Find the newest Stable release that at least half of PCs have, on both architectures. The Stable feed also lists early builds of the next milestone, which are ignored.
2. Apply the patches: base layer and tab budget.
3. Build x64 and arm64 in parallel.
4. If a patch fails, send an alert. If it isn't fixed 24 hours after the release, build with the base layer only.
5. Smoke test each installer on a runner of its own architecture.
6. Sign both installers and publish them to the private share as candidates.
7. Each PC smoke tests its candidate with a temporary profile, then installs it.

The share is reachable over a private network from anywhere, so a laptop can update away from home. Each PC accepts only installers signed with the project's own certificate.

**Rollback:** Chromium's installer refuses to replace a newer version with an older one. The updater therefore keeps the previous signed installer and a copy of the previous program folder.

**Profile backup:** taken before each new major version, only while the browser is closed, without caches. The last three are kept.

## Security rules

- Only Stable releases are used for daily browsing. Development builds use a separate profile with no saved passwords.
- No patch may weaken the sandbox, site isolation or certificate checks.
- No key is stored in the repository, a build or a log.
- Workflows never run on pull requests, and third-party actions are pinned to a commit.
- The tab-budget module contains no `unsafe` Rust and adds no third-party crates.

## Acceptance tests

Every test runs on both architectures.

| Area | Passes when |
| --- | --- |
| Native build | The installed program is built for the expected architecture |
| Media | H.264 video with AAC audio plays, using hardware decoding |
| Safe Browsing | Google's test pages trigger warnings, once a fresh profile has downloaded its first lists |
| Policies | Every preset shows as applied in `chrome://policy` |
| Extensions | Preinstalled extensions appear on first run and update; Proton Pass signs in, fills and saves |
| Web apps | Outlook installs as an app and its notifications arrive |
| Passkeys | A Proton Pass passkey and a Windows Hello passkey each sign in to a test site |
| Bookmark sync | A change in Chrome or mori-brow reaches the other, with no duplicates |
| Tab budget | Total tab memory returns under budget within 60 seconds when enough tabs can be unloaded |
| Protected tabs | No audio, recording, pinned or part-filled form tab is ever unloaded |
| Updates | A new release installs unattended, including while the browser is open, and rollback works |

**Memory comparison:** open the same 30 tabs, chosen to need well over 6 GB, follow the same scripted pattern of returning to some of them, and record peak tab memory and the number of reloads. Take the middle of three runs each for Memory Saver on Maximum and for the tab budget.

## Phases

Each phase has to pass before the next one starts.

1. **Stock build.** Build the current Stable release unmodified for both architectures. Passes when both run natively, the included features are confirmed, and build times and the memory baseline are recorded.
2. **Base layer and pipeline.** Passes when two releases in a row reach every PC unattended.
3. **Tab budget.** Goes ahead only if the phase 1 baseline shows room for it. Passes when it holds the limit with fewer reloads than Memory Saver on Maximum; otherwise drop it and keep the phase 2 browser.
4. **Development branch.** Import change 9010322 and test it on arm64. No effect on the daily build.

## Open decisions

- [ ] Icon
- [ ] Resident or private memory as the single measure
- [ ] Licence for the patches and scripts
