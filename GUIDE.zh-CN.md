# MarginDrift · 把批注带到新版 PDF

读完论文预印本，正式版换了页码和排版。你可以用 MarginDrift 对照两个版本，确认旧高亮和评论分别应该放在哪句话上。整个流程在本地运行。

## 先看效果

下载仓库中的 [example.html](https://github.com/dingjing-cs/margindrift/raw/refs/heads/main/example.html)，保存到本地后双击打开。示例中的两处「spare sensor」对应不同地点。左侧第一条应该从第 1 页迁到第 3 页，另一条留在第 2 页。

原来的「8 minutes」改为「12 minutes」后，程序把它留给你确认。点击 **Use this location** 可以带上这条批注。原段落被删除的「sampling basket」会保留在未解决列表中。点 **Save decisions** 导出这次的选择。

## 处理自己的文件

使用 Python 3.10 至 3.13，在虚拟环境中执行以下命令。把文件名换成自己的 PDF 路径，带空格的路径加引号。

```powershell
git clone https://github.com/dingjing-cs/margindrift.git
cd margindrift
python -m pip install -r requirements.txt
python margindrift.py plan "旧版带批注.pdf" "新版.pdf" -o my-review.html
```

打开生成的 HTML 文件。Ready 表示预先选中，Check 表示需要核对，Unresolved 表示缺少可靠位置，Already present 表示已有同类批注。右侧多个选项可以切换，只有点击 **Use this location** 才会改变选中的位置。点击 **Leave out** 可以取消迁移。

保存选择后，将下载的 decisions.json 放到当前目录，或指定实际下载路径。

```powershell
python margindrift.py apply "旧版带批注.pdf" "新版.pdf" --decisions decisions.json -o "新版带批注.pdf"
```

用 PDF 阅读器打开新文件，核对迁移结果。程序拒绝覆盖已有输出。两个输入文件发生过变化时，需要重新生成审核页。HTML 包含批注原文和页面截图，请留在本地。

使用 Zotero 时，先导出带批注的 PDF 副本，直接使用附件文件可能读不到保存在数据库里的批注。程序支持高亮、下划线、删除线和波浪线及其基本评论内容。扫描图片、手写涂鸦、跨页目标、回复串和外部笔记链接不在本版支持范围。正文中的数字或否定词变化仍可能漏检，重要材料请逐条确认。

可用 `python margindrift.py demo sample-folder` 生成一套独立示例，也可以用 `python -m unittest -v` 跑自动测试。测试范围和限制见[实验报告](BENCHMARK.md)。
