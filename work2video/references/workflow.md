# 工作流与四份数据契约

本文件定义 `work2video` 的八阶段制作流程、三类工作场景的叙事模板，以及工程内四份核心契约文件格式。

## 1. 三类工作场景的叙事骨架

### A. 论文成果展示（默认 45–60 秒，7–8 镜）

| 段位 | 时长占比 | 能量 | 职责 | 推荐镜头卡 |
|---|---:|---|---|---|
| ① 痛点与瓶颈钩子 | 10–12% | 低→中 | 用硬件或业务矛盾加一个震撼数字开场，立住问题 | `ConstraintHook` + `KpiImpact` |
| ② 突破口与迭代起点 | 10–14% | 中 | 交代既有路线为何失效，引出核心洞察或版本演进起点 | `WindowReveal` / `VersionDiff` |
| ③ 核心设计机制动画 | 15–18% | 中高 | 用原生动画演活模块协同、数据流或调度重排 | `MechanismFlow` + `PipelineTimeline` |
| ④ 论文原图证据聚光 | 9–12% | 稳（呼吸） | 将最关键论文原图放入光学画框做局部聚光解读 | `FigureSpotlight` |
| ⑤ 核心实验拉图拉数字 | 28–32% | 峰值 | 动态基准对比、互斥耗时拆解、二维相图或全局扫描 | `BenchmarkBars` + `BreakdownBars` + `PhaseSweep` |
| ⑥ 因果校验与消融跃升 | 12–14% | 蓄力→高潮 | 误差校验与逐项消融，用数据收束因果链条 | `AblationSteps` + `KpiImpact` |
| ⑦ 诚实边界与总结落版 | 12–15% | 降→峰值→静 | 先交代不适用边界，再汇总 3 条结论与落版静停 ≥1.5 秒 | `EvidenceFinale` |

### B. 工作迭代展示（默认 30–45 秒，5–6 镜）

1. **旧版现场**（`ConstraintHook`）：原系统或 v1 草稿遇到的核心卡点。
2. **版本差异**（`VersionDiff`）：基于真实提交/草稿对比“改了哪一步”。
3. **机制演活**（`MechanismFlow` / `PipelineTimeline`）：新改动如何化解瓶颈。
4. **同口径对比**（`BenchmarkBars` / `BreakdownBars`）：同一负载下的前后数据对比。
5. **结论与下一步**（`EvidenceFinale`）：收益总结 + 遗留限制 + 下一迭代方向。

### C. 工程技术汇报（默认 45–90 秒，6–9 镜）

1. 业务痛点与 SLA/成本红线（`ConstraintHook`）
2. 现状根因 Profiling 拆解（`BreakdownBars`）
3. 系统架构与核心数据流（`MechanismFlow`）
4. 架构原图关键局部核对（`FigureSpotlight`）
5. 多场景压测与扩展性曲线（`BenchmarkBars` / `PhaseSweep`）
6. 落地收益、风险边界与排期（`EvidenceFinale`）

## 2. 八阶段推进清单

### 阶段 0：只读盘点

- 只读扫描用户提供的论文源码（`.tex`/`.md`/`.pdf`）、插图、冻结数据（`.json`/`.csv`）、测试或版本记录。
- 明确四件事：**证据口径**（真实集群实测 / 参数化仿真 / 理论建模）、**是否存在真实版本历史**、**保密与脱敏边界**、**目标受众**（团队评审 / 领导汇报 / 学术传播）。

### 阶段 1：提炼核心论点

- 写出一句不超过 16 字的片名副标（例如「用流水线里的时间，换回训练速度」）。
- 确定 1 个贯穿全片的**视觉主角对象**（如“一块激活张量”、“一条请求链路”或“一个调度块”），让观众在所有镜头里跟着同一个对象看完整故事。
- 列出 3–4 条可证结论和至少 1 条诚实边界，每条绑定原始文件路径与具体字段或行号。

### 阶段 2：视觉定调

- 依据领域选择视觉基调（见 `references/visual-system.md`），锁定色板、字阶、白底图光学画框和动效参数，写入 `src/tokens.ts`。
- 不在方向未定时编写多镜头代码。

### 阶段 3：帧级分镜与时间轴闭合

- 按 30fps 与 120 BPM（15 帧 = 1 拍，60 帧 = 1 小节）将每个镜头锚在整拍边界。
- 预先扣除每镜的尾部静止帧（`hold`），再排入场和核心动画，严禁排满每一帧导致看不清。
- 将最终分镜写入 `spec/shots.json`、`spec/evidence.json` 和 `spec/audio.json`。

### 阶段 4：素材导出与数据锁证

1. 运行 `scripts/init_project.py` 建立独立工程目录并安装依赖。
2. 编写 `sources.json` 并运行 `scripts/prepare_assets.py`，从 PDF/SVG 导出高 DPI PNG 与局部裁切纹理，核对单边 ≤4096px。
3. 运行 `scripts/verify_evidence.py --strict`，确保全部数据绑定校验 0 错误并产出 `out/evidence-lock.json`。

### 阶段 5：逐镜头实现与静帧自检

- 所有场景只从 `spec/shots.json` 读起止帧、只从 `spec/evidence.json`（或经其锁定的编译数据模块）读数值，禁止在场景 TSX 里手写散落的“魔法数字”。
- 优先攻克 3 个高风险样镜（核心机制镜、论文原图聚光镜、主实验拉图拉数字镜），每写完一批立即运行 `node scripts/render.mjs --project <dir> --stills auto` 并肉眼打开静帧核查。

### 阶段 6：离线音频合成与双版本渲染

- 画面时间轴完全锁定后，再编写或精修 `spec/audio.json`。
- 运行 `scripts/synth_audio.py` 生成 48 kHz 立体声 `public/audio/bgm.wav` 与 `public/audio/sfx.wav`。
- 运行 `node scripts/render.mjs --project <dir> --render both`，一次打包输出带配乐版 `out/<片名>.mp4`、纯音效版 `out/<片名>-sfx.mp4` 与封面 `out/<片名>-poster.png`。

### 阶段 7：自动体检与独立终检

- 运行 `python3 scripts/review.py --project <dir> --phone-width 480`，生成全片关键帧拼图、480px 手机缩略拼图与 `out/qa/timeline-check.json`。
- 将原始资料、冻结数据、成片、拼图和 `references/final-review.md` 交给**未参与制作且上下文干净的独立审查 Agent**（有跨厂商模型时优先交叉审查）。
- 按终检报告修复全部硬阻断项与高优问题，重渲并复核直至通过。

## 3. 四份契约 JSON 结构

### `spec/project.json`

```json
{
  "id": "WorkFilm",
  "title": "HorizonPipe",
  "subtitle": "用流水线里的时间，换回训练速度",
  "workType": "paper",
  "evidenceLabel": "Ascend 950DT 参数化 MoE 离散事件仿真",
  "width": 1920,
  "height": 1080,
  "fps": 30,
  "bpm": 120,
  "seed": 950,
  "totalFrames": 1620,
  "outputBaseName": "HorizonPipe"
}
```

### `spec/evidence.json`

```json
{
  "version": 1,
  "items": [
    {
      "id": "hp.fd35.mem28.speedup",
      "source": "/abs/path/fig6_benchmark_and_breakdown.json",
      "selector": "scenarios[id=FD-35G-28M].methods.HorizonPipe.speedup_over_adj",
      "expected": 1.273035,
      "tolerance": 0.001,
      "display": "1.27×",
      "baseline": "AdjRule",
      "unit": "ratio",
      "evidenceType": "calibrated_simulation",
      "note": "全双工 35 GB/s、28 GiB 公平限流"
    }
  ]
}
```

### `spec/shots.json`

```json
{
  "fps": 30,
  "bpm": 120,
  "shots": [
    {
      "id": "S01",
      "from": 0,
      "duration": 150,
      "hold": 30,
      "card": "ConstraintHook",
      "headline": "算得快，搬得慢",
      "qaFrames": [45, 105, 135],
      "evidenceIds": ["hp.recomp.overhead"]
    }
  ]
}
```

### `spec/audio.json`

```json
{
  "bpm": 120,
  "sampleRate": 48000,
  "seed": 950,
  "aacOffsetFrames": 0,
  "bgm": {
    "gainDb": -13.5,
    "sections": [
      { "shot": "S01", "energy": 0.45, "kick": "sparse", "hat": false, "pad": 0.65 }
    ]
  },
  "sfx": [
    {
      "shot": "S01",
      "offset": 90,
      "type": "impact",
      "gainDb": -2.5,
      "durationFrames": 20,
      "duckBgmDb": 3.5,
      "action": "重算开销 +40.2% 落定"
    }
  ]
}
```
