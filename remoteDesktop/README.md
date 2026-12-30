# 远程桌面

这是 DMS 控制中心组件，使用 Python 3.9+、systemd 用户服务和 iproute2 管理本机已安装的 [Lamco RDP Server](https://lamco.ai/products/lamco-rdp-server/docs/v1/niri/)。建议使用 1.4.6 或更新版。

按照[仓库安装说明](../README.md)部署后，在 DMS 插件设置中启用「远程桌面」，将其添加到控制中心。插件开关、服务启停、下次登录自启是不同的设置。插件不安装服务端、不更改防火墙、登录口令或监听地址。

组件通过 `systemctl --user` 控制当前账户的服务。检测到连接或无法确认连接数时，关闭服务需要在 8 秒内再次确认。按需启动的 socket 正在监听时只展示状态。

只读检查可运行 `python3 -I ~/.config/dms/plugins/remoteDesktop/rdp.py status`。
