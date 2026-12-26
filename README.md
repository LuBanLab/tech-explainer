# tech-explainer

一个面向中文技术写作的 Agent Skill，适用于技术科普、架构分析、源码解读、工程实践复盘、Obsidian 技术笔记以及微信公众号技术长文排版。

## 核心特点

- **平实自然的同事交流文风**：从具体输入、代码或现象切入，顺着例子带出术语，保留技术分寸，避免讲义腔、自媒体聊天腔与情绪渲染（见 [`references/voice.md`](references/voice.md)）。
- **六类技术长文推进骨架**：覆盖原理科普、架构评析、Infra 瓶颈算账、工程框架落地、排障与黑盒探测、观点复盘（见 [`references/structure.md`](references/structure.md) 与 [`references/article-types.md`](references/article-types.md)）。
- **反 AI 味与手机端易读规范**：严控否定反衬排比、加粗密度与说教口吻，首次出现术语随文讲清，段落自然控制在 60–120 字（见 [`SKILL.md`](SKILL.md) 与 [`references/quality-check.md`](references/quality-check.md)）。
- **去 AI 味极简工程图纸规范**：单图单主强调色 + 中性灰白，优先代码化 SVG 转高清 PNG，拒绝多色彩虹卡片与 3D 发光芯片风首图（见 [`references/illustrations.md`](references/illustrations.md)）。
- **升级版腾讯技术工程风微信 HTML 渲染脚本**：内置 [`scripts/render_wechat.py`](scripts/render_wechat.py) 与 [`assets/wechat-template.html`](assets/wechat-template.html)，支持内联样式、Atom One Dark 代码高亮、防中文标点邻接 `**` 裸露、防微信编辑器拆行、本地图片 Base64 内嵌与一键复制正文。

## 安装

### 方式一：通过 `skills` CLI 一键安装（推荐）

```bash
npx skills add LuBanLab/tech-explainer
```

### 方式二：手动克隆到 Agent Skill 目录

按你使用的工具选择对应目录：

```bash
# 通用 Agent Skills 目录（Antigravity / Cursor 等）
git clone https://github.com/LuBanLab/tech-explainer.git ~/.agents/skills/tech-explainer

# Claude Code
git clone https://github.com/LuBanLab/tech-explainer.git ~/.claude/skills/tech-explainer

# Codex
git clone https://github.com/LuBanLab/tech-explainer.git ~/.codex/skills/tech-explainer
```

## 使用方式

### 1. 触发写作与润色

安装后在对话中直接调用或说明场景，例如：

- “用 `$tech-explainer` 把下面的资料写成一篇技术科普文章，用一个具体例子逐层讲清原理。”
- “按我的文风润色这段技术复盘，只换语气，不改动数据和结构。”
- “把这篇 Markdown 转成可复制到公众号编辑器的微信排版 HTML。”

### 2. 公众号 HTML 渲染脚本

前置依赖：**Python 3** 与 **Pandoc 3**（macOS 可通过 `brew install pandoc` 安装）。

```bash
# 单篇渲染
python3 scripts/render_wechat.py "文章.md" -o "文章.html"

# 批量渲染某目录下所有 */*.md 为同名 .html
python3 scripts/render_wechat.py --all "公众号"
```

用浏览器打开生成的 `.html` 文件，点击顶部的「复制标题」「复制正文」即可直接粘贴到微信公众号编辑器中（已全部内联样式与本地图片）。

## 目录结构

```text
tech-explainer/
├── SKILL.md                      # Skill 主入口、文风偏好与写作规范
├── agents/
│   └── openai.yaml               # Codex / OpenAI Agent 元信息
├── references/
│   ├── voice.md                  # 个人文风基准与改写示例
│   ├── article-types.md          # 八类技术题材展开路线
│   ├── structure.md              # 六种技术长文推进骨架
│   ├── examples.md               # 排版样本、八类工程表达微范式与代表作索引
│   ├── illustrations.md          # 去 AI 味技术插图与首图规范
│   ├── typography.md             # 升级版腾讯技术工程风公众号排版规范
│   └── quality-check.md          # 交付前内部自检清单
├── scripts/
│   └── render_wechat.py          # Markdown -> 微信公众号预览/可复制 HTML 渲染脚本
├── assets/
│   └── wechat-template.html      # 预览与一键复制 HTML 模板
├── README.md
└── LICENSE
```

## License

[MIT](LICENSE)
