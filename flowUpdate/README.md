# NiriFlow 更新

在 DMS 设置 → 插件中启用「NiriFlow 更新」，打开齿轮。只有打开此页才查询项目更新。没有定时任务，不会在登录时自动更新。

- 「更新 NiriFlow」跟随官方 main，显示当前和目标提交。使用项目锁定的插件和已安装的远程组件，不替你启用远程访问或更改桌面布局。显示当前的 Niri 防窥补丁版本。替换正在使用的补丁程序需要先注销。旧 Biri 安装继续使用备用位置。
- 「检查系统更新」单独检查发行版包。确认后打开终端，使用系统自己的提权提示和包管理器。Arch 系包含完整系统升级。插件不读取密码。
- 需要配套的 NiriFlow 主仓库及其 ~/.local/bin/niriflow 入口。项目目录需保留，使用干净的 main 分支。界面只调用预定义的更新操作。手动更新和恢复见 [主项目维护说明](https://github.com/JinhuaXiao02/niriflow/blob/main/docs/maintenance.md)。
