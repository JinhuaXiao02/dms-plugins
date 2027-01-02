# NiriFlow Update

English · [简体中文](README.zh-CN.md)

Enable the plugin and open its gear in **DMS Settings → Plugins**. Keep the NiriFlow checkout and its launcher at `~/.local/bin/niriflow`.

- **Update NiriFlow** checks main, shows the planned changes and updates installed components. It preserves the personal desktop layout and does not enable remote access.
- **Compatibility** compares the installed Niri and DMS pair and the Lamco baseline. Upstream lookups are cached for six hours. Use Refresh to query again.
- **Patch builds** shows the CI result for the current commit. Local tests need build tools, internet access or cached sources and several GB of temporary space. They do not deploy binaries. See `~/.local/state/niriflow/update-center/build.log`.
- **Undo project update** checks that the backup and current files still match before restoring the last changes made by this page. **Use stock Niri** disables the privacy launcher at the next login.
- **System updates** open a terminal for separate approval. Arch-based systems perform a full upgrade. Project rollback does not downgrade system packages, kernels or drivers.

## Niri patch compatibility

The upstream section follows the [latest stable Niri probe](https://github.com/JinhuaXiao02/niriflow/actions/workflows/adaptation.yml) for your NiriFlow commit. It shows the pinned baseline, the upstream release and the source revision tested. **Refresh results** reads the latest report. It does not start a build or request write access to GitHub.

A passing newer version is a candidate for hardware testing. Display patch conflicts, input patch conflicts, dependency errors, compilation failures and validation failures are reported separately. A previous run cannot approve a newer release or change the installer. **View report** opens the run summary, logs and any source-only candidate. The local build button still checks only the pinned Niri and Lamco versions.
