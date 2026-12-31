# NiriFlow Plugins

独立社区项目，面向 Niri 和 DMS。与上游官方及其他同名项目无隶属关系。详见[第三方来源及许可范围](NOTICE.md)。

原仓库地址为 JinhuaXiao02/dms-plugins。升级主项目后运行 `./niriflow migrate` 可备份并迁移旧的插件锁文件、Git 工作目录和来源记录。插件 ID 保持不变。

本仓库维护两个独立的 Dux Modular Shell 插件，使用 DMS 的多插件仓库布局。适用于 DMS 2.2 系列。

| 插件 | 入口 | 说明 |
| --- | --- | --- |
| [显示器切换](displayOutput) | 顶栏 | 在 Niri 或 Hyprland 中切换显示输出，调整布局、刷新率、缩放和亮度 |
| [远程桌面](remoteDesktop) | 顶栏、控制中心 | 有连接时一键断开当前会话，独立管理 Lamco 服务和自启 |

## 安装与迁移

使用 [NiriFlow](https://github.com/JinhuaXiao02/niriflow) 时，完整安装和仅配置安装都会部署两个插件。旧版用户可在主项目目录中单独迁移，保留桌面配置、插件偏好和服务状态。

```bash
git pull --ff-only
./install.sh --plugins-only
```

未使用主项目时，也可在空目录克隆主项目，仅执行 `./install.sh --plugins-only`。此操作使用主项目的 `plugins.lock.json` 指定的版本，备份并替换这两个插件，保留其他插件。已自行修改插件源码时请先保存改动。加载后可在 DMS 设置中启用插件，再将组件添加到顶栏或控制中心。

使用过旧版远程桌面插件的设备，请在 DMS 顶栏编辑器中把「远程桌面」放在启动器旁，重新加载 DMS。空闲时该位置自动隐藏。插件单独升级不会改写已有顶栏布局。详见[断开连接及自动重连](remoteDesktop/README.md)。

## 更新

两个插件共享一个 Git 工作区。DMS 的「检查更新」读取本仓库的 main 分支。更新其中一个时，同一工作区里的另一个也会随之更新。重新运行主项目安装脚本则回到主项目锁定的版本。

## 开发与来源

- `python3 -B tests/test_rdp.py` 使用模拟服务测试远程桌面。无需实际启动 RDP。
- `python3 -B tests/check_plugins.py` 检查插件入口、标识和 QML 语法，需要 Qt 6 的 qmlformat。
- 显示器插件改自 [xyzsteven/dms-displayoutput](https://github.com/xyzsteven/dms-displayoutput)，保留[原 MIT 许可证](displayOutput/LICENSE)和上游致谢。远程桌面插件与 Lamco 服务端分别维护，本仓库不分发服务端。
