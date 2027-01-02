# NiriFlow 搜索

[English](README.md) · 简体中文

## 独立搜索窗口

在 NiriFlow 桌面按 **Ctrl + 空格** 打开或关闭。也可运行 `niriflow search open`。直接输入文件名、应用名、拼音首字母、窗口标题、系统设置、算式、换算或网址，无需前缀。名称无匹配时补充已启用的文档正文结果。按 ↑、↓ 选择，Tab 补全所选目录或切换结果，Enter 执行，Esc 或点击窗口外关闭。Ctrl + 逗号或齿轮进入插件设置。可在 DMS 状态栏编辑器中添加「NiriFlow 搜索」按钮。

| 选中项 | 快捷键和操作 |
| --- | --- |
| 文件或文件夹 | Ctrl + Enter 显示所在目录，Alt + Enter 查看属性（需要文件管理器提供此接口） |
| 文件或文件夹 | Ctrl + C 复制文件引用，Ctrl + Shift + C 复制路径。选中了搜索框文字时保留文本复制 |
| 计算结果 | Enter 复制。试试 `5!`、`hypot(3,4)`、`cup to qt` |
| 命令 | 输入 PATH 中的程序名和参数。选中命令后按两次 Enter 确认后台运行，Ctrl + Enter 在终端运行。支持带引号的参数，不自动解释管道、重定向和变量 |
| 网址或网页搜索 | 选中后回车才交给浏览器。支持显式 HTTP(S)、常见域名、IP 和 localhost。修改 `web` 模板可以更换默认引擎，删除它可关闭通用网页建议 |

独立窗口使用 GTK 4 和 gtk4-layer-shell，关闭时进程退出。设置支持命令开关、应用及文件模糊匹配强度、应用和文件结果数、提示文字、图标大小（0 隐藏）和选中颜色。默认按每次打开时 DMS 的实际配色显示。选中背景和文字颜色可填 `auto` 恢复自动配色，或填写 `#RRGGBB`。旧版默认蓝白配色会改为自动，其他自定义颜色保留。相近匹配中优先显示常用的应用和文件。本机 `usage.json` 只存标识摘要与按时间衰减的使用权重，删除该缓存可重置排序。隐藏项开关和索引范围与 DMS 插件共用。DMS 设置页和终端取代了原 GNOME 环境下的对应入口。

## 搜索框大小

按 **Ctrl + 空格**，点击右上角齿轮或按 **Ctrl + 逗号**。在「独立搜索窗口」中选择小巧（460）、紧凑（默认 560）或原版（710），也可输入 400–1000 之间的宽度并点击「应用」。单位为屏幕缩放后的逻辑像素。若设置窗口只显示分类列表，最大化后即可看到插件页面。

点「−」和「+」调整可见结果行数（1–10，默认 5）。多出的结果仍可用方向键或滚轮浏览。下次打开搜索时生效。窗口会根据屏幕空间缩小，窄布局下保留七个分类的文字，收起图标和部分操作提示。

也可运行 `niriflow search option width 460` 和 `niriflow search option rows 3`。恢复原版尺寸可分别设为 710 和 7。

## 分类与桌面集成

搜索框下方可点击「全部、应用、文件、正文、窗口、网页、设置」，也可用 Ctrl + 1 至 Ctrl + 7 切换。切换分类会保留当前关键词，再点同一项返回全部。文件夹按 Tab 继续浏览。Ctrl + 逗号打开插件设置。

| 入口 | 行为 |
| --- | --- |
| 右上剪贴板按钮、Ctrl + Shift + V、`cb 关键词` | 在独立窗口内查询当前 DMS 会话的剪贴板，回车由 DMS 根据条目 ID 复制。不会保存第二份历史，普通混搜不读取剪贴板 |
| 笑脸按钮、Ctrl + .、输入 `emoji` 后回车 | 打开 NiriFlow 表情面板，支持中文搜索、最近使用和收藏 |
| 设置分类、`? 壁纸` | 复用 DMS 本地化设置索引，回车直达对应页面或选项。缺少接口时可进入 DMS 启动器搜索设置 |
| 应用分类、`app jisq` | 复用已启用的 [Pinyin App Search](https://github.com/DonKongPaPa/dms-plugin-pinyin-app-search) 混拼和别名。只接收当前机器已识别的应用 ID，保留本地 ICU 匹配 |
| 网页分类、`gpt 关键词`、`cl 关键词`、`yt 关键词` | 回车将查询交给默认浏览器，分别打开 ChatGPT、Claude 或 YouTube。没有后台 AI 请求，服务可能需要登录。可在网页搜索设置中修改或删除这些短名 |

文件名搜索会复用正在运行的 [Dux Search](https://github.com/duxlabs-dev/dux-search) 增量索引，只查询你添加的根目录，逐项复核排除、隐藏和符号链接规则。目录补全、正文、隐藏项和补充匹配仍使用 NiriFlow 本地能力。服务未启动或不可用时保留原有的 SQLite 索引和限时扫描。插件不会启动额外索引服务，也不会更改 Dux Search 自己的索引范围。

DMS 的主题和设置适配器随插件运行于 DMS 进程内。剪贴板和索引使用当前用户的本地套接字。上述第三方插件均可选，安装脚本不会下载或启用它们。首次升级后若 DMS 仍使用旧清单，下次登录会加载新增的组件。

## 表情选择器

在输入框中按 **Ctrl + .**（英文句号）可直接打开，搜索窗口右上角的笑脸也能进入。面板使用本机 GTK 的表情和中文关键词，以及常见中文别名，如「笑哭」「爱心」「点赞」。找不到中文资源时使用英文数据和内置别名。每次打开时读取 DMS 的明暗模式和动态配色。

- 单击表情或用方向键选择后按 Enter，通过 `wtype` 输入到原窗口。按 Esc 或点击面板外取消。系统输入法有候选词时，先完成选词。
- 右键或 Ctrl+D 收藏与取消。Tab 在推荐、最近和收藏之间切换，滚轮或 Page Up / Page Down 翻页。分类菜单可以浏览全部表情。
- 自动输入不会改写剪贴板。焦点变化或缺少 `wtype` 时暂停输入。若应用不支持模拟输入，选择「复制」后自行粘贴。快捷键只核对原窗口，无法判断该窗口内部的光标位置。
- 最近 36 个表情和收藏仅保存在本机的 `$XDG_STATE_HOME/niriflow/emoji.json`（默认 `~/.local/state/niriflow/emoji.json`）。最近页可清空记录。面板不保存查询词。

## 汇率和计算

输入 `100人民币转美元`、`100 CNY to USD`、`美元兑人民币` 或 `$50换人民币`，按回车复制结果。省略金额表示查询 1 单位。默认开启汇率查询，可在设置中关闭。识别出受支持的货币对后，按需下载[欧洲央行每日参考汇率表](https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml)，在本机按欧元交叉换算。请求不包含金额、币种或查询文本。

结果标明参考日期。欧洲央行在工作日发布[参考汇率](https://www.ecb.europa.eu/stats/policy_and_exchange_rates/euro_reference_exchange_rates/html/index.en.html)，银行成交价可能有差异。缓存有效期为一小时。更新失败时标明离线缓存，超过七天或缺少数据时不提供换算金额。无需 API 密钥。

计算支持 `50%`、`7 mod 3`、`(3+2)!`、`12+3=`、`sind(30)` 等输入。三角函数名加 d 表示角度制。

## 快捷键与外部控制

在插件设置中录入或填写快捷键并点「应用」。只修改 NiriFlow 自带的绑定，先检查冲突并用 Niri 验证，前一版保存在 `~/.config/niri/dms/.niriflow-binds.previous`。已被桌面截获的组合键可手动填写。CLI 支持 `niriflow search shortcut Ctrl+Space`、`niriflow search open 100人民币转美元`、`niriflow search toggle`、`niriflow search hide`。窗口运行期间还可通过会话总线上的 GTK Actions 调用 open、hide、toggle 和 search（字符串）。应用 ID 后缀按 Wayland 显示名生成。指定查询只填充搜索框。

## DMS 和搜索前缀

Super + D、Super + 空格保留 DMS。可在 DMS 输入 `nf` 和空格限定只看插件结果。以下示例在独立窗口中省略 `nf `。DMS 文件结果也可以按 Tab 选择操作。

| 输入示例 | 回车操作 |
| --- | --- |
| `nf f 会议` | 在选定目录按文件名搜索，打开选中文件 |
| `nf d 报告` | 查找子目录，用文件管理器打开 |
| `nf doc 研究计划` | 在已启用正文索引的文档中查找并打开文件 |
| `nf app wjglq` 或 `nf app wenjianguanliqi` | 用首字母、拼音或本地化名称启动应用 |
| `nf win` 或 `nf win Firefox` | 列出窗口，按标题或应用 ID 搜索，切换到选中窗口 |
| `nf =sqrt(81)+2^3` 或 `nf 1.5 km to m` | 计算或换算，回车复制结果 |
| `nf web Niri`、`nf gh NiriFlow` | 选中网页结果后，在浏览器打开搜索 |

应用拼音来自本机桌面条目的中文名称与常见别名，使用 ICU 转写。支持近似拼写，部分多音字可能不准确。计算支持加减乘除、幂、取余、括号和常用函数，三角函数使用弧度。换算支持长度、面积、质量、体积、时间、温度、速度和存储容量。例如 `32 F to C`、`10公里转米`、`1 GiB to MiB`。

## 设置搜索位置

打开 **DMS 设置 → 插件 → NiriFlow 搜索 → 齿轮**。点击「浏览」选择文件夹，或输入本机绝对路径，选择一种方式再点「添加」。已有目录可更改模式或移除。

- **仅名称** 是默认模式。递归搜索这个目录下的文件与子目录名称。
- **名称和正文** 同时提取文本型 PDF、Word（DOCX、DOC）、TXT、Markdown、CSV、RST 和日志内容。
- **排除** 跳过指定子目录及其内容。排除优先。将子目录改为仅名称可单独关闭其正文提取。移除子目录规则后会继承父目录的设置。

只在已选范围内补全路径。例如，添加 Documents 后可输入 `~/Documents/Re`，选中 Reports 后按 Tab 继续浏览。输入 `Reports/ann` 可按部分路径匹配。索引无直接名称匹配时会尝试限时扫描，最多 4 层、4000 项，正文结果显示匹配片段。未扫描到的新文件可手动更新索引。应用名称、描述、关键词和可执行文件名缓存最多两分钟。

默认未选择任何位置。目录范围变化会废弃旧数据库并重新生成。搜索时如索引超过五分钟，后台会尝试更新；刚调整文件时也可点击「更新索引」。索引生成期间可以继续使用其他搜索功能。不会自动安装或启用另一个全盘索引服务。DMS 的 `/` 仍属于其原生文件搜索，和本插件的目录清单相互独立。

默认索引隐藏文件、隐藏目录及其子项的名称，永远不提取它们的正文。可在设置中关闭，或运行 `niriflow search hidden off`，重新启用用 `on`。跳过符号链接、常见密钥扩展名和部分凭据、缓存、构建目录（例如 `.ssh`、`.gnupg`、`.cache`、`.git`、`.env`）。这些排除规则无法识别所有个人敏感文件。正文只处理不超过 32 MiB 的文件，最多保留约 512 KiB 文本；PDF 最多提取前 100 页。扫描件不做 OCR，加密或损坏的文档可能只能按文件名搜索。请只添加适合建立本机索引的目录。

## 自定义网页搜索

默认提供 `web`（DuckDuckGo）、`g`（Google）、`bd`（百度）、`gh`（GitHub）和 `wiki`（中文维基百科）。在设置中填写短名和含 `{query}` 的 HTTPS 模板即可添加或更新。移除不使用的引擎即可禁用其前缀。插件不提供联网联想，只有选择网页结果才会把关键词交给浏览器。

## 本地数据与终端管理

位置和引擎保存在 `~/.config/niriflow/search.json`，正文及路径以明文保存在用户私有的 `~/.cache/niriflow/search/`。遵循 XDG 配置和缓存目录。插件不会上传索引或把位置写进 NiriFlow 仓库。禁用插件不会删除索引；移除所有位置可清空索引。DMS 自己的历史记录由 DMS 设置管理。

```bash
niriflow search status
niriflow search add "$HOME/Documents" --content
niriflow search add "$HOME/Documents/PrivateWork" --exclude
niriflow search add "$HOME/Downloads"
niriflow search refresh
niriflow search query doc 研究计划
niriflow search engine papers 'https://scholar.google.com/scholar?q={query}'
niriflow search remove "$HOME/Downloads"
```

上面只是示例，路径应换成实际存在的文件夹。独立安装运行 `./install.sh --search-only`，会同步主项目锁定的插件集，安装 Python 之外的提取和转写工具，并启用搜索。完整安装默认启用，已有的手动停用选择在重新部署桌面时会保留。
