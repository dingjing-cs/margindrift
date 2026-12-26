# MarginDrift · 把批注带到新版 PDF

读完论文预印本，正式版换了页码和排版。你可以用 MarginDrift 对照两个版本，确认旧高亮和评论分别应该放在哪句话上。整个流程在本地运行。

## 先看效果

下载仓库中的 [example.html](https://github.com/dingjing-cs/margindrift/raw/refs/heads/main/example.html)，保存到本地后双击打开。示例中的两处「spare sensor」对应不同地点。左侧第一条应该从第 1 页迁到第 3 页，另一条留在第 2 页。

原来的「8 minutes」改为「12 minutes」后，程序把它留给你确认。点击 **采用此位置** 可以带上这条批注。原段落被删除的「sampling basket」会保留在未定位列表中。点 **保存选择** 可以导出一个给命令行使用的 JSON 文件。想在浏览器里直接保存 PDF，请启动本机工作台。

## 处理自己的文件

使用 Python 3.10 至 3.13，建议在虚拟环境中执行以下命令。

```powershell
git clone https://github.com/dingjing-cs/margindrift.git
cd margindrift
python -m pip install -r requirements.txt
python studio.py
```

1. 浏览器会打开本机页面。界面跟随浏览器语言，可以在右上角切换为中文。点 **试用示例** 熟悉流程，或选取两份 PDF 后点 **开始比对**。
2. 左侧按「请核对」筛选有疑问的项目。对照原文和修订版，切换候选位置只影响预览。点击 **采用此位置** 才会更改选择，点击 **不迁移** 可取消。
3. 检查页面顶部的选中条数，点 **保存新 PDF**。下载文件名以 `-reviewed.pdf` 结尾。如果浏览器询问保存位置，请使用新文件名，保留两份原件。示例中额外确认「12 minutes」后应有四条批注。

两个文件在比对和导出时会各传给本机的 Python 进程一次，程序用内存处理，不会把文档发到外部服务器。工作台只监听 `127.0.0.1`，专用链接的访问密钥保存在当前标签页的会话存储中。请勿分享链接或转发端口。刷新会丢失本次选择。结束时在终端按 Ctrl+C，重新启动会生成新链接。若不需要自动打开浏览器，使用 `python studio.py --no-browser`。

请在个人电脑上处理可信 PDF。每份文件不超过 32 MiB 和 200 页，带截图时原版最多 60 条批注，仅显示文字时最多 500 条。单次处理限时两分钟，超出限制可尝试下方命令行方式。

## 命令行和离线审核页

安装相同的依赖后，把文件名换成自己的 PDF 路径，带空格的路径加引号。

```powershell
python margindrift.py plan "旧版带批注.pdf" "新版.pdf" -o my-review.html
```

打开生成的 HTML 文件。「可迁移」已预先选中，「请核对」需要手动选择，「未定位」缺少可靠位置，「已存在」表示已有同类批注。确认后点击 **保存选择**。

保存选择后，将下载的 decisions.json 放到当前目录，或指定实际下载路径。

```powershell
python margindrift.py apply "旧版带批注.pdf" "新版.pdf" --decisions decisions.json -o "新版带批注.pdf"
```

用 PDF 阅读器打开新文件，核对迁移结果。程序拒绝覆盖已有输出。两个输入文件发生过变化时，需要重新生成审核页。HTML 包含批注原文和页面截图，请留在本地。

使用 Zotero 时，先导出带批注的 PDF 副本，直接使用附件文件可能读不到保存在数据库里的批注。程序支持高亮、下划线、删除线和波浪线及其基本评论内容。扫描图片、手写涂鸦、跨页目标、回复串和外部笔记链接不在本版支持范围。正文中的数字或否定词变化仍可能漏检，重要材料请逐条确认。

可用 `python margindrift.py demo sample-folder` 生成一套独立示例，也可以用 `python -m unittest -v` 跑自动测试。测试范围和限制见[实验报告](BENCHMARK.md)。
