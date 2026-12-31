<div align="center">
  <img src="./docs/logo.svg" width="112" alt="technique-skill 图标：渐变底上的剪影画框与两个勾选标记">

  <h1>technique-skill</h1>

  <p><strong>技能视频生成 · 精细抠图 · 抠错图修补</strong></p>
  <p>把三条产线的实战做法与验收教训，固化成可复用的执行流程与验收清单，<br>并配 6 个本地确定性检查脚本。</p>

  <p>
    <a href="https://img.shields.io/badge/python-3.12-3776AB"><img src="https://img.shields.io/badge/python-3.12-3776AB" alt="Python 3.12"></a>
    <a href="https://img.shields.io/badge/platform-Windows-0078D6"><img src="https://img.shields.io/badge/platform-Windows-0078D6" alt="Windows"></a>
    <a href="https://img.shields.io/badge/shell-PowerShell-512BD4"><img src="https://img.shields.io/badge/shell-PowerShell-512BD4" alt="PowerShell"></a>
    <a href="https://img.shields.io/badge/ffmpeg%20%2F%20ffprobe-in%20PATH-007808"><img src="https://img.shields.io/badge/ffmpeg%20%2F%20ffprobe-in%20PATH-007808" alt="ffmpeg / ffprobe 在 PATH 中"></a>
    <a href="https://img.shields.io/badge/libs-numpy%20%2B%20Pillow%20%2B%20scipy%20%2B%20onnxruntime-4B8BBE"><img src="https://img.shields.io/badge/libs-numpy%20%2B%20Pillow%20%2B%20scipy%20%2B%20onnxruntime-4B8BBE" alt="依赖 numpy Pillow scipy onnxruntime"></a>
    <a href="https://img.shields.io/badge/model-BiRefNet-lite-8A2BE2"><img src="https://img.shields.io/badge/model-BiRefNet-lite-8A2BE2" alt="抠图模型 BiRefNet-general-lite"></a>
    <a href="https://img.shields.io/badge/docs-Mermaid%20%2B%20SVG-8A2BE2"><img src="https://img.shields.io/badge/docs-Mermaid%20%2B%20SVG-8A2BE2" alt="图表 Mermaid 与手写 SVG"></a>
  </p>

  <p>
    <img src="./docs/banner.svg" alt="technique-skill 横幅：左侧项目名与 SKILL VIDEO / CUTOUT / REPAIR，右侧三张卡片分别是绿幕播放键、棋盘格上的透明底剪影、带琥珀色残留标记的剪影">
  </p>

  <p>
    <a href="#简介">📖 简介</a> ·
    <a href="#快速开始">🚀 快速开始</a> ·
    <a href="#三条产线速查">🎬 三条产线</a> ·
    <a href="#产线流程图">🗺️ 流程图</a> ·
    <a href="#脚本">🧰 脚本</a> ·
    <a href="#验收铁律">✅ 验收</a> ·
    <a href="#注意事项">⚠️ 注意事项</a>
  </p>
</div>

---

<a id="简介"></a>

## 📖 简介

三条产线各有各的坑：视频交的是绿幕不是成片、抠图交的是透明底不是好看的剪影、修图必须人物本体优先。
这个 Skill 把这些坑变成可执行的步骤和可逐条打勾的验收项。

<table align="center">
  <tr>
    <td align="center" width="33%" valign="top">
      <strong>🎬 技能视频生成</strong><br><br>
      按提示词产出 3D 玄幻动漫角色的技能特效镜头，交付<br><strong>不透明纯绿幕 mp4</strong><br>（供下游常规抠像），<br>并附逐帧统计与抽帧验收图。
    </td>
    <td align="center" width="33%" valign="top">
      <strong>✂️ 精细抠图</strong><br><br>
      把带背景的定妆照批量抠成透明底 PNG，交付<br>透明底 PNG<br>+ 自检报告<br>+ 三底对比图。
    </td>
    <td align="center" width="33%" valign="top">
      <strong>🩹 抠错图修补</strong><br><br>
      去掉眼镜、白边、绿边、投影、亮带等残留物，交付<br>新版 PNG<br>+ 逐像素差分数据。
    </td>
  </tr>
</table>

<p align="center">
  <img src="./docs/pipeline.svg" alt="三个概念示意图：带背景原片经过抠像变成透明底剪影；绿幕画面经抠像得到人物遮罩；剪影上的残留被删掉并对本体做局部填补">
</p>

<details>
<summary><strong>🔍 三张示意图分别表达什么</strong></summary>

- **左（CUTOUT）**：带实景背景的原片 → 抠出人物，得到带 alpha 的透明底；棋盘格代表透明区域。
- **中（KEYING）**：纯绿幕画面 → 逐帧人物遮罩；绿幕是中间产物，交付给下游的是遮罩与绿幕成片。
- **右（REPAIR）**：剪影上的残留物被定位并删掉，落在人物本体里的部分用周边颜色局部填补，而不是删成透明。

</details>

<a id="三条产线速查"></a>

## 🎬 三条产线速查

| 场景 | 什么时候触发 | 需要给什么 | 产出什么 |
| --- | --- | --- | --- |
| 🎬 **A 技能视频** | 「生成技能视频」「做一个玄幻技能特效视频」「技能特效镜头」 | 技能主题名称、主要颜色、技能描述；可选时长/分辨率/风格；**参考图文件夹**（定妆照目录） | 纯绿幕 mp4 + 逐帧统计 JSON + 抽帧叠底验收图 |
| ✂️ **B 精细抠图** | 「精细抠图」「抠透明底」「定妆照去背景」 | 文件夹或单文件路径 | 透明底 PNG + 自检报告 + 三底对比图 |
| 🩹 **C 抠错图修补** | 「抠错了」「去眼镜」「去白边」「去残留」 | 待修 PNG 或目录 + **要去掉的结构** | 新版 PNG + 修补报告（含逐像素差分）+ 三底对比图 |

> [!NOTE]
> **场景 C 先问清楚再动手**：用户只说「这张图抠坏了」却没讲是哪种残留（眼镜 / 白边 / 绿边 / 投影 / 亮带 / 抠过头）时，先问再动。
> 残留类要删干净并用周边颜色本地填补，抠过头类只能沿用已确认版本的 alpha 返工 —— 方向弄错就会削到人物本体。

<a id="快速开始"></a>

## 🚀 快速开始

### 📦 安装

1. 把整个 `technique-skill` 文件夹放到下面任一位置：
   - `~/.minimax/skills/technique-skill/` —— 用户级共享，所有 Agent 可见；
   - `~/.minimax/agents/<Agent 名>/skills/technique-skill/` —— 只给某一个 Agent 用。
2. 确认 `SKILL.md` 在根目录，`references/`、`scripts/` 随目录一起就位。
3. 装好依赖（见 <a href="#依赖">🛠️ 依赖</a>），`python scripts/composite_sheet.py --help` 能跑通即可。

> [!WARNING]
> **`README.md` 与 `docs/` 只属于仓库说明，不要放进 skill 目录。**
> skill-creator 的校验器把 `README.md`、`CHANGELOG.md` 等列为 skill 目录禁用文件，放进去会导致校验不通过
> （`forbidden file "README.md" in skill directory`）。从本仓库复制时，skill 目录只保留 `SKILL.md`、`references/`、`scripts/`。

### 🗣️ 三种场景怎么开口

直接用自然语言说需求即可，Agent 会自动匹配到对应产线：

<table align="center">
  <tr>
    <td align="center" width="33%" valign="top">
      <strong>🎬 场景 A · 技能视频</strong><br><br>
      <code>按这份提示词生成一个技能特效视频：技能主题「裂空剑意」，主要颜色「冷蓝色偏银白」，技能描述「单体突进类武技，动作干脆、兼顾武技威力与角色身材」，时长 6 秒，分辨率 2560×1440，参考图文件夹 &lt;定妆照目录&gt;。</code>
    </td>
    <td align="center" width="33%" valign="top">
      <strong>✂️ 场景 B · 精细抠图</strong><br><br>
      <code>把 &lt;文件夹&gt; 里的定妆照做精细抠图，输出透明底 PNG 到同目录旁的 精细抠图-v1/。</code>
    </td>
    <td align="center" width="33%" valign="top">
      <strong>🩹 场景 C · 抠错图修补</strong><br><br>
      <code>&lt;文件&gt; 抠错了，脸上的眼镜残留要去掉。</code>
    </td>
  </tr>
</table>

> [!TIP]
> 参考图文件夹必须是**只有透明底身份卡**的那套图（正面全身 / 左右全身 / 正面面部 / 左右面部 / 头部背面，共 7 张）；
> 带实景背景的照片不能当参考图。

<a id="产线流程图"></a>

## 🗺️ 产线流程图

```mermaid
flowchart TB
  subgraph A["场景 A · 技能视频"]
    A1["确认参数与参考图文件夹"] --> A2["写提示词并提交生成 · 先取得付费确认"]
    A2 --> A3["green_flatten 转制纯绿幕"]
    A3 --> A4["video_matte 生成逐帧遮罩"]
    A4 --> A5["video_audit 全帧统计"]
    A5 --> A6{"验收关口 全帧通过 + 关键帧叠底目视"}
    A6 -->|通过| A7["交付 纯绿幕 mp4 + 统计 JSON + 抽帧图"]
    A6 -->|不通过| A3
  end
  subgraph B["场景 B · 精细抠图"]
    B1["找带背景原片"] --> B2["模型 alpha + 主体掩膜"]
    B2 --> B3["alpha 精修 + 预乘降采样"]
    B3 --> B4["composite_sheet 三底叠底"]
    B4 --> B5{"验收关口 matte_audit + alpha_diff"}
    B5 -->|通过| B6["交付 PNG + 自检报告 + 对比图"]
    B5 -->|不通过| B3
  end
  subgraph C["场景 C · 抠错图修补"]
    C1["取模型轮廓作基准"] --> C2["识别残留结构"]
    C2 --> C3["删残留 + 本体局部填补"]
    C3 --> C4["alpha_diff 逐像素差分"]
    C4 --> C5{"验收关口 本体零损伤 + 三底目视"}
    C5 -->|通过| C6["交付 新版 PNG + 修补报告 + 差分图"]
    C5 -->|不通过| C2
  end
```

<details>
<summary><strong>🔍 关口为什么长这样</strong></summary>

- 三个场景的验收关口都不是「看指标就过」，而是**统计 + 目视**两道一起过：
  视频要全帧统计再抽关键帧叠底放大看，抠图/修补要双向核对审计再加三底叠底放大看。
- 不通过时走的是**本地返工**分支，不是重生成；只有本地修不动、需要付费重生成时才回头问用户。
- 场景 C 的基准是**模型轮廓**，不是含残留的旧版 —— 旧版轮廓里含残留物的占位，删掉后相对旧版必然内缩。

</details>

<a id="目录结构"></a>

## 📂 目录结构

```
technique-skill/
├── SKILL.md                   主流程：三条产线的触发条件、步骤、验收清单与通用铁律
├── README.md                  本文件（仓库说明）
├── docs/
│   ├── banner.svg             仓库头图
│   ├── logo.svg               仓库图标
│   └── pipeline.svg           三条产线的概念示意图
├── references/
│   ├── video-skill.md         视频产线：参数表、提示词六段式与必抄约束句、绿幕转制、逐帧验收与提交链路
│   ├── cutout.md              抠图产线：模型管线、禁用后处理清单、双向核对口径、历史合格基线表
│   ├── repair.md              修补产线：基准定义、残留识别规则、删与填的决策、报告写法
│   └── lessons.md             历史教训 → 检查项 → 出处的对应表
└── scripts/
    ├── alpha_diff.py          与基准版做 alpha 逐像素差分，输出差分热力图
    ├── matte_audit.py         抠图/修补双向核对审计：残留、被削、缝隙填实、虫蛀洞、边缘亮像素
    ├── composite_sheet.py     三底叠底对比图 + 放大裁剪
    ├── video_audit.py         视频逐帧统计 + 抽帧叠底（可对照遮罩与原始渲染）
    ├── video_matte.py         逐帧人物遮罩（BiRefNet 直连 ONNX）
    └── green_flatten.py       原始渲染 → 纯绿幕本地转制
```

<a id="依赖"></a>

## 🛠️ 依赖

| 依赖 | 要求 | 说明 |
| --- | --- | --- |
| 🐍 Python | 3.12（Windows 上命令是 `python`，没有 `python3`） | 全部脚本都是 Python |
| 📦 Python 包 | `numpy`、`pillow`、`scipy`、`onnxruntime` | `pip install numpy pillow scipy onnxruntime` |
| 🎞️ ffmpeg / ffprobe | 需要在 `PATH` 里 | `green_flatten.py`、`video_audit.py`、`video_matte.py` 都要调它 |
| 🧠 抠图模型 | `birefnet-general-lite.onnx` | 默认读 `~/.rembg/models/birefnet-general-lite/birefnet-general-lite.onnx`，可用 `video_matte.py --model` 换路径 |

> [!TIP]
> 命令一律用 PowerShell 语法（`Get-ChildItem`、`Join-Path`…），不要用 `dir`、`cd /d`、`&&` 这类 cmd 写法。

<a id="脚本"></a>

## 🧰 脚本

| 脚本 | 用途 | 关键参数 |
| --- | --- | --- |
| `alpha_diff.py` | 与基准版做 alpha 逐像素差分 | `--base --new --out --thresh --json` |
| `matte_audit.py` | 抠图/修补双向核对审计 | `--src --out --ref --json` |
| `composite_sheet.py` | 三底叠底对比图 + 放大裁剪 | `--in --outdir --crop --zoom --bgs` |
| `video_audit.py` | 视频逐帧统计 + 抽帧叠底 | `--video --mask-dir --raw --outdir --json --sample --bgs` |
| `video_matte.py` | 逐帧人物遮罩 | `--video --outdir --stride --model --json` |
| `green_flatten.py` | 原始渲染 → 纯绿幕转制 | `--src --dst --fps --band-rows --hole-max --json` |

```powershell
python scripts/composite_sheet.py --in 成品目录 --outdir 对比图目录 --bgs white,gray,blue
python scripts/alpha_diff.py --base 基准目录 --new 新版目录 --out 差分目录
python scripts/video_audit.py --video 纯绿.mp4 --mask-dir 遮罩目录 --raw 原始渲染.mp4 --outdir 验收图目录 --json 统计.json
```

<a id="验收铁律"></a>

## ✅ 验收铁律

- [ ] **只看指标不算通过。** 交付前必须把结果叠到对比色底上放大看：主体是否完整、边缘是否有白边或锯齿。底色要用**中灰 + 深蓝** —— 白色衣服在白底上会融进背景，深色笔触在深底上看不出来。
- [ ] **自检口径不得窄于验收口径。** 自检报告必须与交付文件逐像素一致；不达标就写「不通过」并附证据，不得放宽判据改成通过。
- [ ] **重抠/重做必须做基准差分。** 新版人物轮廓任何位置都不得比已确认的版本更小；被削像素只允许落在真正的背景上，并写明新增/被削像素数与坐标范围。
- [ ] **视频自检必须覆盖全部帧**，不能只抽十几帧就报通过；逐帧统计之外还要做关键帧叠底放大目视。
- [ ] **抠图/修补要专查缝隙与暗部。** 「旧版透明、这版变成不透明纯白」的缝隙填实、人物实心轮廓内部的虫蛀洞，都必须为 0；修图时人物本体优先，只删能证明属于该结构的像素。
- [ ] **报告质量前自己先看画面**（抽帧原图与叠底图都要看），不能只转述自检或独立核对的文字结论；没亲眼看过就不说「通过」。
- [ ] **缺输入、基准对不上、要花钱、要删要覆盖**，一律停下来问用户，不替用户决定。

<a id="注意事项"></a>

## ⚠️ 注意事项

> [!IMPORTANT]
> **付费生成必须先征得用户同意。** 任何视频/图像生成都要先把模型、分辨率、时长、参考图张数与预计计费告诉用户并拿到确认；
> 能用本地免费精修解决的，先本地做，把结果给用户看，再问要不要花钱重做。

> [!IMPORTANT]
> **不覆盖、不修改、不删除原有文件。** 默认动作是另存新版本（`精细抠图-v<N>/`、`videos/<技能名>-v<N>-<状态>.mp4`），
> 失败中间稿单独放「不得使用」目录并写进文件名。

> [!IMPORTANT]
> **AI 生成内容标识不删除、不遮挡、不隐匿。** 视频里带的生成标识（如「豆包AI生成」水印）保留原样；
> 用户提出要去掉时，说明原因并改为独立制作同类素材，不靠照搬原画面另做一份来替代。

> [!IMPORTANT]
> **不要用色键容差试错。** 原始渲染带地面、烟雾和暗场黑底，调 colorkey 容差解决不了，还会吃掉角色披风边缘；走本地转制。

> [!IMPORTANT]
> **交付格式要清楚。** 视频交的是**不透明纯绿幕 mp4**（供下游常规抠像），不是带 alpha 的成片。

<details>
<summary><strong>📎 references/ 里各写什么</strong></summary>

| 文档 | 内容 |
| --- | --- |
| `references/video-skill.md` | 视频产线：参数表、提示词六段式与必抄约束句、绿幕转制、逐帧验收、v11 管线、取样标定表、提交链路 |
| `references/cutout.md` | 抠图产线：模型管线、阈值、禁用后处理清单、双向核对口径、灰雾/皮肤/alpha 连续性基线表、脚本用法与判据 |
| `references/repair.md` | 修补产线：基准定义、残留识别规则（W/H/D/P）、删与填的决策、报告写法与已踩过的假话 |
| `references/lessons.md` | 36 条历史教训 → 检查项 → 来源事项/会话的对应表 |

用法细节与判据以 `SKILL.md` 与这四份文档为准。

</details>
