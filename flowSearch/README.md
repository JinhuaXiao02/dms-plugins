# NiriFlow Search

English · [简体中文](README.zh-CN.md)

Run `./niriflow search install` from the main project. Open Search with **Ctrl+Space** or `niriflow search open`. **Super+D** keeps the DMS launcher. Search uses GTK 4, gtk4-layer-shell and DMS colors. **Ctrl+,** opens preferences.

## Find and act

| Input or shortcut | Action |
| --- | --- |
| Ctrl+1 through Ctrl+7 | All, apps, files, contents, windows, web and settings |
| `app firefox`, `win`, `? wallpaper` | Find an app, switch windows or open DMS settings |
| `f report`, `d projects`, `doc abstract` | Find files, folders or text inside indexed documents |
| Tab, Ctrl+Enter, Alt+Enter | Complete a folder, show its location or request properties |
| Ctrl+C, Ctrl+Shift+C | Copy the selected file or its path. Selected query text takes precedence. |
| Ctrl+Shift+V | Search DMS clipboard history explicitly. Mixed search does not read the clipboard. |
| Ctrl+. | Pick emoji. Enter inserts, Ctrl+C copies and Ctrl+D toggles favorites. Chinese and English keywords are supported. |
| `=2^8`, `5 km to m`, `100 CNY to USD` | Calculate or convert. Enter copies the result. Exchange rates use dated ECB reference data. Amounts stay local. |
| `web niri` or a URL | Open the selected result in your browser. Search templates use HTTPS and a `{query}` placeholder. |

Command results require confirmation before running in the background. Ctrl+Enter runs in a terminal. Shell pipelines and expansions are not interpreted automatically.

## Search locations and privacy

No folders are selected by default. Add local folders in the plugin settings and select names, names and contents, or exclude. Indexed text is stored locally. Hidden items are searchable by name only and can be disabled. The index skips credentials, caches and symlinks.

Search can reuse a running Dux Search service, DMS settings, clipboard integration and optional pinyin support. Local search remains available without these integrations. Preferences live in `~/.config/niriflow/search.json`, the index in `~/.cache/niriflow/search/` and emoji history in `~/.local/state/niriflow/emoji.json`.

## Appearance

Set a width between 400 and 1000 logical pixels and choose 1–10 visible rows. The default is 560 pixels and five rows. Reopen Search to apply changes. Examples:

```bash
niriflow search option width 460
niriflow search option rows 3
niriflow search status
```
