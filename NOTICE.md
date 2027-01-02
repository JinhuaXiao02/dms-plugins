# 来源、许可和使用范围

NiriFlow Plugins 是 JinhuaXiao02 维护的第三方集成。这里的名称和商标用于标明兼容对象，不代表上游认可、担保或提供支持。与 [ivemake/niriflow](https://github.com/ivemake/niriflow) 是独立项目。

Copyright © 2026 NiriFlow contributors. 本仓库中有权独立授权的原创代码（包括远程桌面组件、独立构建脚本和测试）采用 [GNU GPL 第 3 版或任何后续版本](LICENSE)（SPDX: GPL-3.0-or-later）。按许可原样提供，不作担保。此授权不替代第三方条款。

- [displayOutput](displayOutput/) 改自 [xyzsteven/dms-displayoutput](https://github.com/xyzsteven/dms-displayoutput)，保留作者、[MIT 许可](displayOutput/LICENSE)及[原有致谢](displayOutput/README.md)。本项目进行了中文适配、DMS 集成和显示布局逻辑拆分。该目录沿用 MIT。另见上游列出的 [Lucyfire](https://github.com/Lucyfire/dms-plugins/tree/master/displaySettings) 与 [felri](https://github.com/felri/display-manager-plugin-niri-dank-linux)。
- [DMS](https://github.com/duxlabs-dev/dux-shell)、[Niri](https://github.com/niri-wm/niri) 和 Quickshell 由各自项目维护，运行时独立安装。
- [Lamco RDP Server 1.4.6](https://github.com/lamco-admin/lamco-rdp-server/releases/tag/v1.4.6) 为 Lamco Development LLC 的产品，采用 [Business Source License 1.1 及该版本附加条款](https://github.com/lamco-admin/lamco-rdp-server/blob/v1.4.6/LICENSE)。tools 只提供在用户设备本地校验源码、修改并构建的工具，不提供服务端程序。上游源码、上下文片段和构建产物不因脚本许可而改用 GPL。生产部署前请核对竞争用途、实例数量、使用主体和用途限制。请勿将本地修改版视为上游指定的 Community Edition。
- 构建过程还修改 Lamco 归档中的 ironrdp-server、xdg-desktop-portal-generic 和 lamco-pipewire。三个 crate 的归档清单均标注 MIT OR Apache-2.0。具体版权和许可见对应版本的源码归档。

- [NiriFlow 搜索](flowSearch) 使用 DMS 启动器接口、SQLite 和独立安装的 ICU（拼音转写）、Poppler（PDF 提取）及 antiword（DOC 提取）。这些外部程序和库保留各自的许可，仓库不分发它们的二进制文件。
- 独立搜索窗口参考了 [Lightning Search Launcher](https://github.com/mihierkansal/lightning-search-gnome)（Avimanyu Rimal、Mihier Kansal，GPL-3.0-or-later）的交互与功能设计。NiriFlow 使用 Python、GTK 4 和 gtk4-layer-shell 重新实现，未打包 GNOME 扩展。
- 汇率查询使用[欧洲央行参考汇率](https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html)。NiriFlow 在本地换算和舍入，仓库不包含汇率数据。
- 搜索可调用本机 [Dux Search](https://github.com/duxlabs-dev/dux-search)、[Emoji & Unicode Launcher](https://github.com/devnullvoid/dms-emoji-launcher) 和 [Pinyin App Search](https://github.com/DonKongPaPa/dms-plugin-pinyin-app-search)。网页短名参考 [DankQuickSearch](https://github.com/alcxyz/DankQuickSearch)。仓库不打包这些项目的插件代码、图标或数据表。

- 可选的 [Biri](https://github.com/barrulus/biri) 是 Niri 分支，沿用上游许可。安装器只在用户选择后下载并保留所选包内的 LICENSE。仓库不包含其二进制文件。
