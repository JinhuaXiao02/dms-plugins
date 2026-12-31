# 远程桌面

这是 DMS 顶栏和控制中心组件，使用 Python 3.9+、systemd 用户服务和 iproute2 管理本机已安装的 [Lamco RDP Server](https://lamco.ai/products/lamco-rdp-server/docs/v1/niri/)。建议使用 1.4.6 或更新版。

按照[仓库安装说明](../README.md)部署后，在 DMS 插件设置中启用「远程桌面」，将其添加到顶栏和控制中心。插件开关、服务启停、下次登录自启是不同的设置。插件不安装服务端、不更改防火墙、登录口令或监听地址。

## 仅断开当前连接

顶栏有 Lamco 连接时显示橙色共享图标和白色停止方块。左键单击一次即可请求断开，悬停、右键和控制中心的展开动作不会断开连接。服务保持监听，客户端仍可手动发起新连接。指示器在连接建立阶段也可能短暂出现，不能作为认证成功的证据。

通过用户 D-Bus 监听连接变化，使用 `busctl` 查询连接 ID 并向 Lamco 发出 `DisconnectClient`。插件不显示客户端地址或用户名。无法确认唯一的当前连接、连接已经更换或断开失败时，不会改用停止服务或踢掉后续新连接。建议安装 `gdbus` 以实时接收信号，缺少它时使用定时查询。

点击后，插件只提交一次断开请求，按原连接 ID 等待确认，最长约 35 秒。仍未确认时会提示检查状态。确认后 20 秒内若监测到新连接，插件会提示可能发生了自动重连，不会直接断开新连接。

### 让客户端识别主动断开

原版 Lamco 1.4.6 的管理接口只关闭传输。部分开启自动重连的客户端会立即连回来。本地构建版对管理接口主动断开采用 [FreeRDP 的关闭顺序](https://github.com/FreeRDP/FreeRDP/blob/3.33.1/libfreerdp/core/peer.c#L1240-L1255)。先发送 `Deactivate All`，在客户端声明支持时发送 `ERRINFO_RPC_INITIATED_DISCONNECT`，最后发送 MCS 断开通知。升级插件本身不会替换服务端。

在 Fedora 虚拟机使用 Linux RDM 和启用自动重连的 FreeRDP 验证过，未验证 Android Windows App。客户端仍可能主动重新发起登录。需要禁止所有新连接时请在控制中心关闭服务。

[可选的本地构建脚本](../tools/build-lamco-disconnect.sh) 仅适用于 [1.4.6 的完整源码归档](https://github.com/lamco-admin/lamco-rdp-server/releases/download/v1.4.6/lamco-rdp-server-1.4.6.tar.xz)。安装上游构建依赖后以普通用户执行，参数为归档路径。脚本校验归档，在临时构建目录中只修改 D-Bus 主动断开分支，保留 PAM 认证、加密、监听和服务生命周期。产物受上游许可证约束，本仓库不分发服务端程序。构建脚本不修改系统服务，不会在安装或更新插件时自动执行。

可选部署步骤（仅支持原生 1.4.6，先核对脚本和上游许可）：

1. 运行 `tools/build-lamco-disconnect.sh /path/to/lamco-rdp-server-1.4.6.tar.xz`。准备 Rust、C/C++ 编译器、CMake、Clang、NASM、pkg-config 和上游所需的系统开发库。
2. 在控制中心关闭服务。仅将上一步自己构建的目录传给 `tools/use-lamco-disconnect.sh 构建目录`。脚本配置当前用户的 systemd 覆盖项，保留发行版软件包。然后手动打开服务。
3. 恢复原版执行 `~/.local/bin/lamco-rdp-rollback`。如果有连接，先断开再执行。发行版版本号变化时，启动器会优先使用发行版程序，应重新检查主动断开的行为。

## 管理整个服务

组件通过 `systemctl --user` 控制当前账户的服务。检测到连接或无法确认连接数时，关闭服务需要在 8 秒内再次确认。按需启动的 socket 正在监听时只展示状态。

只读检查可运行 `python3 -I ~/.config/dms/plugins/remoteDesktop/rdp.py status`。
