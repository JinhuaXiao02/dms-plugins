# NiriFlow 搜索

面向 DMS 2.2 的启动器插件。在 DMS 启动器（NiriFlow 默认 Super + D）里直接搜索，或先输入 `nf` 和空格，只看此插件的结果。按方向键选择，回车执行。使用前缀可避免其他插件（例如二维码生成器）的结果抢占当前选择。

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

默认未选择任何位置。目录范围变化会废弃旧数据库并重新生成。搜索时如索引超过五分钟，后台会尝试更新；刚调整文件时也可点击「更新索引」。索引生成期间可以继续使用其他搜索功能。不会自动安装或启用另一个全盘索引服务。DMS 的 `/` 仍属于其原生文件搜索，和本插件的目录清单相互独立。

索引跳过隐藏项、符号链接、常见密钥扩展名、部分敏感或构建目录。正文只处理不超过 32 MiB 的文件，最多保留约 512 KiB 文本；PDF 最多提取前 100 页。扫描件不做 OCR，加密或损坏的文档可能只能按文件名搜索。请只添加适合建立本机索引的目录。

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
