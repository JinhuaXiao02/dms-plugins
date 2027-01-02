# NiriFlow Plugins

[English](README.md) · 简体中文

独立社区项目，面向 Niri 和 DMS。与上游官方及其他同名项目无隶属关系。详见[第三方来源及许可范围](NOTICE.md)。

本仓库维护四个独立的 Dux Modular Shell 插件，使用 DMS 的多插件仓库布局。适用于 DMS 2.2 系列。

| 插件 | 入口 | 说明 |
| --- | --- | --- |
| [显示器切换](displayOutput) | 顶栏 | 在 Niri 或 Hyprland 中切换显示输出，调整布局、刷新率、缩放和亮度 |
| [远程桌面](remoteDesktop) | 顶栏、控制中心 | 一键断开、自动锁屏、鼠标适配、可选关屏防窥和服务管理 |
| [NiriFlow 搜索](flowSearch) | 独立窗口、DMS 启动器和顶栏 | Ctrl+空格混搜、隐藏项名称、文档、拼音、命令和快捷操作 |
| [NiriFlow 更新](flowUpdate) | DMS 插件设置 | 检查与更新项目和已安装的远程组件，系统包单独确认 |

插件面板跟随 DMS 界面语言，简体中文以外的未适配语言回退到英文。插件列表使用固定英文名称。搜索和表情窗口重新打开时读取语言偏好。

## 安装

[NiriFlow](https://github.com/JinhuaXiao02/niriflow) 完整安装和仅配置安装都会部署四个插件。只需要插件时，在 NiriFlow 主项目目录中运行：

```bash
./install.sh --plugins-only
```

安装器按主项目的 `plugins.lock.json` 选择版本，先备份再部署，保留其他插件、个人偏好和服务状态。请先保存对插件源码的本地修改。

在 DMS 设置中启用插件，再将组件添加到顶栏或控制中心。顶栏的「远程桌面」按钮仅在有连接时显示。详见[断开连接及自动重连](remoteDesktop/README.zh-CN.md)。

搜索建议使用主项目的 `./install.sh --search-only` 安装依赖并启用。默认不索引任何文件夹，需在插件设置中选择范围。

## 更新

四个插件共享一个 Git 工作区。DMS 的「检查更新」读取本仓库的 main 分支。更新其中一个时，同一工作区里的其余插件也会随之更新。重新运行主项目安装脚本则回到主项目锁定的版本。

## 开发与来源

- `python3 -B tests/test_rdp.py` 使用模拟服务测试远程桌面。无需实际启动 RDP。
- `python3 -B tests/check_plugins.py` 检查插件入口、标识和 QML 语法，需要 Qt 6 的 qmlformat。
- 显示器插件改自 [xyzsteven/dms-displayoutput](https://github.com/xyzsteven/dms-displayoutput)，保留[原 MIT 许可证](displayOutput/LICENSE)和上游致谢。远程桌面插件与 Lamco 服务端分别维护，本仓库不分发服务端。
