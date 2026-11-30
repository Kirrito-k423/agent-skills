# 双语稿、复核与导出

工作稿和复核记录放在本次任务目录。用户只需给出英文原文。

## 稿件

以下是一个含一段、一句和一条点注的完整工作稿。

```json
{
  "title": "Prefetch",
  "subtitle": "预取发生在何时",
  "sections": [{
    "id": "s1", "en": "Timing", "zh": "时机", "level": 1,
    "blocks": [{
      "type": "paragraph", "id": "p1",
      "sentences": [{
        "id": "p1s1",
        "en": "A <strong><button class=\"note\" data-note=\"prefetch\">prefetch</button></strong> starts <mark>before</mark> the data is needed.",
        "zh": "<strong><button class=\"note\" data-note=\"prefetch\">prefetch</button></strong> 在需要数据<mark>之前</mark>就启动。"
      }]
    }]
  }],
  "notes": {
    "prefetch": {
      "title": "为什么提前发起读取？",
      "body": "假设程序稍后会用到这块数据，提前开始读取，可以让传输与眼前的工作重叠。这句话描述发起读取的时间，是否能及时读完还取决于传输耗时。"
    }
  }
}
```

- 顶层可加纯文本 `credit` 与 `subtitle`，分别用于著录、范围说明或副标题。`source_url`、`license_url` 为 HTTP(S) 绝对地址。各章节按阅读顺序平铺，用 `level` 表示层级，父节可只含子节。
- `sections[].en/zh` 和句对的 `en/zh` 支持行内 HTML。使用 `strong/b`、`em/i`、`mark`、`u`、`s`、`code`、`sup/sub`、`br`、`span` 和带绝对地址的 `a href`。原文自定义前景、高亮背景用 `style="color:#…;background-color:#…"`；把原格式中的粗体转换为 `strong`。文字内的字面小于号写作 `&lt;`。跨句的强调在句界闭合、下一句重开。
- 注释锚点使用 `<button class="note" data-note="标识">短语</button>`，其中标识用字母开头的 ASCII ID，例如 `n1`。同一注释的英文与中文按钮共用 ID。锚点可放在粗体或高亮范围内；保留原外链时在链接旁放点注。注释标题与正文用纯文本，正文可用换行分段。
- 图块和段落在 `blocks` 中按原文交错排列。简短的面板标题放入下例的 `captions`；无面板标题时可留空。独立图注在图块旁另建一个 `paragraph`，含图号、全部图注句对及独立 ID，这样它能单独获得段落复核指纹。相对图片路径从稿件所在目录解析，导出时内嵌。PNG、JPEG、WebP 和 GIF 可直接使用，其他格式先转换。

```json
{
  "type":"figure", "id":"fig1",
  "en_src":"images/original.png", "zh_src":"images/translated.png",
  "en_alt":"Request timeline", "zh_alt":"从发起请求到数据可用的时间线",
  "captions":[{"id":"fig1s1","en":"(a) Request timeline","zh":"(a) 请求时间线"}],
  "labels":[{"en":"Ready","zh":"就绪"}]
}
```

`labels` 可省略。原图具备但译图待处理时填写 `"status":"pending"`，省略 `zh_src`。只有草稿可包含待处理图。

长文可将原稿内的绝对链接登记在顶层 `local_refs` 中，键为原始 URL，值为本页目标，例如 `section-s1`、`block-fig1` 或 `sentence-p1s1`。读者点击后可在离线文件内跳到已收录的图、文献或段落。对照表可用 `kind:"table"` 的段落表示，第一行是表头，每个单元格之间用“ │ ”分隔；左右相同行分别排成表格，窄屏用列名标出对应的值。`kind:"algorithm"` 和 `kind:"equation"` 使用等宽排版。

## 复核与命令

下例从本次任务目录运行，`READER` 指向实际安装入口。

```sh
READER="$HOME/.codex/skills/bilingual-article-reader/scripts/render_reader.py"
python3 "$READER" article.json --plan > fingerprints.json
python3 "$READER" article.json --draft --output preview.html
```

向段落子代理提供完整段落、关联注释、原始页和当前指纹；向章节子代理提供整节、上下文、原始出处及指纹。任务措辞可用“请只读检查单元 p1 的所有句对，核对语义、术语、原文强调和数字。返回单元 ID、受审指纹、结论及定位依据”。图像任务同时传入原图和译图。

收到代理回复后按单元 ID 登记 `reviews.json`。每项含 `digest`（代理实际审过的指纹）、`reviewer`（实际代理标识）、`verdict`（“通过”或“需修改”），可加 `reason`。指纹覆盖单元正文、相关注释和图片字节，章节指纹包含下属段落和子章节。仅凭指纹相同不能证明曾有子代理参与，须保留实际回复。

```sh
python3 "$READER" article.json --reviews reviews.json --output reader.html
python3 "$READER" reader.html --extract working-copy.json
```

第二条命令用于后续增补解释，图片会以数据 URL 保留。沿用原任务的复核记录时，仅重新派发变更单元及其上级章节。最后写入用户指定的文件，或保留上一版并生成新的精读页。
