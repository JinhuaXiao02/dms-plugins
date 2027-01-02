# NiriFlow Update

English · [简体中文](README.zh-CN.md)

Enable the plugin and open its gear in **DMS Settings → Plugins**. Keep the NiriFlow checkout and its launcher at `~/.local/bin/niriflow`.

- **Update NiriFlow** checks main, shows the planned changes and updates installed components. It preserves the personal desktop layout and does not enable remote access.
- **Compatibility** compares the installed Niri and DMS pair and the Lamco baseline. Upstream lookups are cached for six hours. Use Refresh to query again.
- **Patch builds** shows the CI result for the current commit. Local tests need build tools, internet access or cached sources and several GB of temporary space. They do not deploy binaries. See `~/.local/state/niriflow/update-center/build.log`.
- **Undo project update** checks that the backup and current files still match before restoring the last changes made by this page. **Use stock Niri** disables the privacy launcher at the next login.
- **System updates** open a terminal for separate approval. Arch-based systems perform a full upgrade. Project rollback does not downgrade system packages, kernels or drivers.
