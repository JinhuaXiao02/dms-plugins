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

[可选的本地构建脚本](../tools/build-lamco-disconnect.sh) 仅适用于 [1.4.6 的完整源码归档](https://github.com/lamco-admin/lamco-rdp-server/releases/download/v1.4.6/lamco-rdp-server-1.4.6.tar.xz)。安装上游构建依赖后以普通用户执行，参数为归档路径。脚本校验归档，在临时构建目录中加入主动断开与 Niri 采集恢复修正，保留 PAM 认证、加密、监听和自启设置。产物受上游许可证约束，本仓库不分发服务端程序。构建脚本不修改系统服务，不会在安装或更新插件时自动执行。

可选部署步骤（仅支持原生 1.4.6，先核对脚本和上游许可）：

1. 运行 `tools/build-lamco-disconnect.sh /path/to/lamco-rdp-server-1.4.6.tar.xz`。准备 Rust、C/C++ 编译器、CMake、Clang、NASM、pkg-config 和上游所需的系统开发库。
2. 在控制中心关闭服务。仅将上一步自己构建的目录传给 `tools/use-lamco-disconnect.sh 构建目录`。脚本配置当前用户的 systemd 覆盖项，保留发行版软件包。然后手动打开服务。
3. 恢复原版执行 `~/.local/bin/lamco-rdp-rollback`。如果有连接，先断开再执行。发行版版本号变化时，启动器会优先使用发行版程序，应重新检查主动断开的行为。

## 远程连接与自动勿扰

启用 DMS 的屏幕共享自动勿扰后，DMS 按 Niri 的实际采集状态决定是否静音。Lamco 的监听端口可以一直开启。NiriFlow 的本地修正版仅在 RDP 客户端接收画面时启动 Niri 的连续采集，最后一条画面流结束后释放采集。Fedora 45 测试中，DMS 在最后一次共享结束约 5 秒后恢复通知。其他应用仍在共享时，DMS 可以继续保持勿扰。手动开启的勿扰及其定时设置由 DMS 管理。

如果断开后仍然静音，可在被控端运行 `niri msg -j casts` 查看仍在采集的程序，再用 `dms ipc call notifications getDoNotDisturb` 查看勿扰状态。单独更新插件不会替换正在运行的 Lamco 进程。

## Niri 锁屏与显示器重连

在 Niri 下，服务端使用内嵌的 `ext-image-copy-capture` 采集显示器。物理输出消失时，原 Wayland 采集对象会失效。即使客户端仍然连着，旧画面也不能代表当前桌面。

- 修正版按连接器名称跟踪原输出。显示器重新出现时绑定它的新 Wayland 对象，保留同一条 RDP 连接。不会因为外屏断开就自动切到笔记本内屏。
- 每次 RDP 建连都会刷新活动的采集流。旧采集送来的帧和迟到的回调会被丢弃。采集丢失后暂停键鼠和触控输入，等服务端发出新一代画面后恢复。客户端在等待期间可能仍显示最后一帧。
- 识别到 Niri 会话时不再通过 logind 自动解锁。RDP 认证通过后，已锁定的桌面仍需要在真实锁屏界面手动解锁。若原连接器一直没有恢复，服务不会改抓其他显示器。
- 在 Fedora 虚拟机的 DMS 安全锁屏下，分别验证了连接中断开再恢复输出、客户端离线期间切换输出、无输出时连接并等待输出恢复，以及桌面主动断开。可在用户服务日志中查找 `DMS capture:`，对照输出名称、编号和新画面记录。

使用 NiriFlow 时，运行 `./install.sh --lamco-only` 可单独安装或更新 Lamco。更新在服务下次启动时生效，安装器不会强制断开连接。

## 管理整个服务

组件通过 `systemctl --user` 控制当前账户的服务。检测到连接或无法确认连接数时，关闭服务需要在 8 秒内再次确认。按需启动的 socket 正在监听时只展示状态。

只读检查可运行 `python3 -I ~/.config/dms/plugins/remoteDesktop/rdp.py status`。

## NiriFlow 远程模块

完整安装或在 [NiriFlow](https://github.com/JinhuaXiao02/niriflow) 执行 `./niriflow rdp`，会在本机构建带 NiriFlowDesktop 接口的 Lamco 1.4.6，安装用户级监控和鼠标适配。已有桌面单独更新插件可用 `./install.sh --plugins-only`。结束已有会话后重新登录生效。仅安装本插件时仍可管理原版 Lamco，额外功能需要配套程序。

- 官方 Niri 为默认选项。断开自动锁屏默认开启，按用户保存选择。监控只记录本次图形登录内的会话编号和待处理状态，不把未完成认证的连接视作进入桌面。正常断开、客户端掉线以及手动结束后都会请求 DMS 锁屏。网络掉线需等待服务端检测。
- `Ctrl+Alt+Esc` 只断开当前已登录的连接。保留监听和本次防窥选择，空闲时无操作，预览时只取消预览。要禁止后续登录请手动关闭远程服务。
- 通过 RDP 握手平台和兼容提示选择指针。移动端通常嵌入画面，桌面端通常由客户端绘制。客户端报告可能不准确。平台信息不用于认证。运行时覆盖不写入个人 TOML。
- 可选 `./niriflow rdp --rdp-backend biri` 使用 [Biri](https://github.com/barrulus/biri)，下次登录后在远程桌面详情开启纯黑防窥。每次登录默认关闭。眼睛按钮预览约 5 秒，预览中有人连入只保护本次连接。启用后本机纯黑，远端继续工作，背光、键鼠和其他截图工具仍可用，开始遮挡有延迟。请勿启用 shaders-in-capture。首次使用需现场验证。
- 监控遇到故障会重试，必要时会断开受影响的连接，保留监听。Biri 可在等待 DMS 安全锁定时临时遮黑，官方 Niri 只会重试锁屏，无法保证画面遮挡。黑屏不能代替安全锁屏。
- `./niriflow rdp --rdp-backend niri` 恢复系统合成器。`./niriflow rdp --rollback` 恢复上次远程模块改动前的文件。回退前请确认没有连接，退出 Niri 后执行。
