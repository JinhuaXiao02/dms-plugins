# NiriFlow Plugins

English · [简体中文](README.zh-CN.md)

Four plugins for [Dux Modular Shell](https://github.com/duxlabs-dev/dux-shell) 2.2. They share a Git checkout and can be enabled individually. NiriFlow is an independent community project. See [credits and licensing](NOTICE.md).

| Plugin | What it does |
| --- | --- |
| [Display Output](displayOutput) | Arrange displays on Niri or Hyprland. Switch between built-in, extended, mirrored and external displays. |
| [Remote Desktop](remoteDesktop) | Manage Lamco from Control Center, disconnect the current client from the bar and lock after disconnect. Optional Niri integration adds display and input privacy. |
| [NiriFlow Search](flowSearch) | Press **Ctrl+Space** to search apps, files, document contents, windows and settings. Supports pinyin, commands, emoji and conversions. |
| [NiriFlow Update](flowUpdate) | Review compatibility, build patches in temporary storage and roll back the last project update. System package updates require separate confirmation. |

## Install

From a [NiriFlow checkout](https://github.com/JinhuaXiao02/niriflow), run:

```bash
./install.sh --plugins-only
```

This backs up the managed plugins, installs the pinned revision and preserves unrelated plugins, preferences and service state. Save any changes to plugin source files first. Full and configuration-only installs already include these plugins.

Enable the plugins under **DMS Settings → Plugins**. Add widgets to the bar or Control Center. The Remote Desktop stop button appears only during a connection. For search dependencies and keyboard shortcuts, use `./niriflow search install`. No folders are indexed until you add them.

## Languages and updates

The plugin list uses stable English names. Panels use DMS translations, with English source strings and Simplified Chinese catalogs. Reopen the standalone search and emoji windows after changing language. Chinese search aliases work in both languages.

Updating a plugin from DMS follows this repository’s main branch and changes all four plugins in the shared checkout. The NiriFlow installer returns them to the revision in its lock file.

## Development

- Run `python3 -B tests/test_i18n.py` to check catalog coverage, language selection and shortcuts. Add DMS translations under each plugin’s `translations/` directory. Keep plugin IDs and command arguments unchanged.
- Run `python3 -B tests/test_rdp.py` and `python3 -B tests/test_privacy.py` for mocked remote desktop checks. Run `python3 -B tests/test_search.py` for local search tests.
- Run `python3 -B tests/check_plugins.py` with Qt 6 qmlformat available to validate manifests and QML.
- Display Output is adapted from [xyzsteven/dms-displayoutput](https://github.com/xyzsteven/dms-displayoutput). Its [MIT license](displayOutput/LICENSE) and upstream credits are retained. This repository does not distribute Lamco binaries.

[Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)
