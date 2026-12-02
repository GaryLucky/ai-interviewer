# AI 面试官（MIRROR）

> [!NOTE]
> **项目状态：⏸️ 暂时停止开发（On Hold）**
>
> 本项目目前处于**阶段性暂停维护**状态，近期不再推进新功能开发。
> 当前仓库已形成可在本机完整运行的阶段性版本（覆盖材料库、三种面试模式与八股题集、岗位—简历匹配、语音交互、面试报告与持久化存储），保留完整代码、测试与架构文档，方便后续随时恢复迭代或作为参考。

一个可以在本机完整运行的 AI 模拟面试桌面应用：求职者导入**岗位 JD**、**个人简历**（以及可选的**八股题集**），选择面试模式与节奏，通过语音或文字完成沉浸式模拟面试，并在结束后获取有原文依据的反馈报告。

![MIRROR 面试配置台界面预览](docs/images/interview-studio.jpg)

![MIRROR 模拟面试舞台界面预览](docs/images/interview-stage.jpg)

---

## 目录

- [当前状态与已完成功能](#当前状态与已完成功能)
- [暂停前进度与后续规划](#暂停前进度与后续规划)
- [技术栈与目录结构](#技术栈与目录结构)
- [快速开始](#快速开始)
- [会话与数据持久化](#会话与数据持久化)
- [测试](#测试)
- [架构设计与延伸文档](#架构设计与延伸文档)
- [已知边界](#已知边界)

---

## 当前状态与已完成功能

桌面端提供六个常驻工作台视图（**面试配置台 / 简历库 / 岗位 JD 库 / 八股集配置 / 面试历史 / 系统配置**）以及全屏沉浸式面试舞台与报告页：

- **材料库独立管理（简历库 & 岗位 JD 库）**
  - 支持批量上传 `PDF / DOCX / TXT / Markdown`，由本地 `Unstructured` 解析（不上传第三方文档服务）。
  - 支持保存源文件字节与 PDF 原版内联预览，支持重命名、删除与分页浏览。
  - 创建面试时冻结材料快照，后续重命名或删除库材料不影响历史会话与报告。
- **三种面试模式与八股集配置**
  - **项目面（`project`）**：结合 JD 与简历深挖项目贡献、方案与结果，支持受次数上限约束的追问。
  - **八股技术面（`technical`）**：考察岗位及简历技术栈的原理、边界与故障分析，可选关联八股题集。
  - **压力面（`pressure`）**：项目题与技术题严格逐题交替考察。
  - **八股集管理**：支持新建/重命名/删除题集、批量上传题库文档；技术轮通过本地关键词切块检索相关片段作为出题参考，无命中或未选题集时由模型自主生成技术题。
- **岗位—简历匹配与面试状态机**
  - 新建面试时拆解 JD 核心要求并核对简历原文摘录，生成可展开查看的「岗位匹配表」（区分 `evidence_found` / `partial_evidence` / `no_evidence` 及待验证点）。
  - 支持按**时长**或按**题数**控制面试节奏；采用客户端播报对齐 + 服务端权威计时，支持超时宽限与中断后恢复。
  - 报告由模型生成分析，问答回顾段直接拼装用户确认后的原文，避免模型篡改措辞。
- **本地语音交互（STT + TTS）**
  - **语音转写（STT）**：默认支持本地 `SenseVoiceSmall INT8`（按需安装，未安装时自动降级为打字作答），也支持任意 OpenAI 兼容 `/v1/audio/transcriptions` 接口。
  - **面试官朗读（TTS）**：默认本地 `MeloTTS`（支持中英混读与 `0.5×–2.0×` 语速调节），可在应用内切换轻量 `Piper` 或浏览器系统语音。
- **多模型接入与热配置**
  - 默认 `LLM_PROVIDER=echo` 离线预设模式，**无需 API Key** 即可跑通完整流程。
  - 支持 **DeepSeek**（默认 `deepseek-flash`）、**Claude (Anthropic)**、**OpenAI** 及任意 OpenAI 兼容网关；DeepSeek 与 OpenAI 兼容路径基于 LangChain 封装，具备严格超时预算、冷却期与基于原文的本地备用题回退机制。
  - 应用内「系统配置」支持实时修改后端连接地址、存储后端、模型与语音配置，保存即生效（API Key 只写不读）。
- **持久化与历史记录**
  - 默认零配置本地 **SQLite**，可在界面中无缝切换至 **PostgreSQL**（支持 Docker Compose 一键部署与版本化迁移；数据库不可用时自动回退至 SQLite）。
  - 支持查看历史面试报告、删除记录及恢复未完成的面试会话。

---

## 暂停前进度与后续规划

本项目在完成核心本地单机闭环后暂停，以下方向已做好部分边界预留但**尚未实现**，若后续重启开发可从此处继续：

| 状态 | 方向 | 当前边界 / 备注 |
| --- | --- | --- |
| 待重启 | **LangGraph 编排迁移** | 已将材料匹配（`MaterialMatchingStep`）、材料快照读取（`MaterialReader`）、创建用例与结构化生成拆为无 HTTP 依赖步骤，详见 [LangChain重构与LangGraph迁移.md](docs/LangChain重构与LangGraph迁移.md) |
| 待重启 | **八股题库向量语义检索** | 当前为本地关键词片段匹配，同义词表达可能未命中；检索步骤已与面试领域解耦，可直接替换 |
| 待重启 | **实时连续语音对话** | 当前为「朗读 → 录音/转写确认 → 下一题」的轮流问答状态机，实时对话需重构为事件驱动流 |
| 待重启 | **账号体系与多端同步** | 当前无用户系统，材料库与会话归属所连接的单个后端实例 |
| 待重启 | **扫描件 PDF OCR** | 当前 PDF 采用 `fast` 文字层解析，暂不执行 OCR |
| 待重启 | **后台异步任务 / 队列与缓存** | 尚未引入 Celery、消息队列或独立缓存层 |

---

## 技术栈与目录结构

- **后端**：Python 3.11、FastAPI、Pydantic v2、LangChain、Unstructured、SQLite / PostgreSQL (`psycopg3`)、Sherpa-ONNX (MeloTTS / SenseVoice) / Piper
- **桌面端**：Electron 33、React 18、TypeScript 5、Vite 5、Vitest
- **基础设施**：Docker / Docker Compose（可选 PostgreSQL + 后端一键部署）

```text
ai-interviewer/
├── backend/                          # FastAPI 后端（渐进式 DDD 分层）
│   ├── app/
│   │   ├── modules/                  # 按业务上下文划分的模块
│   │   │   ├── interviews/           # 面试与报告聚合（domain / application / infrastructure / interfaces）
│   │   │   ├── materials/            # 简历库、JD 库与八股题集（解析、持久化与只读快照接口）
│   │   │   ├── speech/               # 语音上下文（STT / TTS 端口、本地及远程实现、HTTP 路由）
│   │   │   ├── settings/             # 运行时配置接口（模型 / 语音 / 存储）
│   │   │   └── resumes/              # 兼容保留的独立简历提取接口
│   │   ├── application/ports/        # 跨模块共享端口（LLM / MaterialReader / QuestionBankReader）
│   │   ├── bootstrap/                # 存储运行时与依赖装配（支持热切换与在途请求租约）
│   │   ├── infrastructure/           # AI Provider、SQLite/PostgreSQL 连接池与统一版本化迁移
│   │   ├── interfaces/http/          # API 总路由与公共依赖
│   │   ├── core/                     # 环境配置、动态配置文件、异常与中间件
│   │   └── main.py                   # 应用入口与组合根
│   ├── tests/                        # 单元测试、架构边界测试与可选 PostgreSQL 集成测试
│   ├── requirements.txt              # 核心运行依赖
│   └── requirements-stt.txt          # 可选本地语音转写依赖（SenseVoiceSmall INT8）
├── desktop/                          # Electron + React + TypeScript 客户端
│   ├── electron/                     # 主进程（麦克风权限、app:// 安全协议）与 preload
│   └── src/
│       ├── pages/                    # 面试配置台 / 简历库 / JD 库 / 八股集 / 历史 / 配置 / 面试 / 报告
│       ├── features/                 # 面试控制台、材料管理、报告视图与模型配置组件
│       ├── components/               # 应用外壳、Galgame 舞台、对话框、波形与状态栏
│       └── lib/api/                  # 后端客户端、动态地址配置与类型定义
├── infra/                            # PostgreSQL + 后端 Docker Compose 编排与示例环境变量
├── scripts/                          # Windows PowerShell 部署与本地 Postgres 启动脚本
└── docs/                             # 需求文档与专题架构文档
```

---

## 快速开始

> 环境要求：后端推荐使用 Python 3.11（开发时使用 conda `agent` 环境），客户端需要 Node.js（建议 18+）。

### 1. 启动后端

```bash
conda activate agent
cd backend
pip install -r requirements.txt
python -m nltk.downloader punkt_tab averaged_perceptron_tagger_eng
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- 默认 `LLM_PROVIDER=echo`，**不需要任何 API Key** 即可跑通完整面试流程（使用离线预设题与报告）。
- 接口文档：<http://127.0.0.1:8000/docs>，健康检查：<http://127.0.0.1:8000/health>。

### 2. 启动桌面客户端

```bash
cd desktop
npm install
npm run start
```

- `npm run start` 会构建渲染进程并通过 Electron 的 `app://bundle` 安全协议加载，默认连接 `http://127.0.0.1:8000`。
- 开发调试如需热更新，可运行 `npm run dev`（渲染进程运行于 `http://127.0.0.1:5173`）。
- 客户端「系统配置 → 后端连接」支持切换、测试或恢复后端地址，配置保存在客户端本地。

### 3. 配置真实大模型（可选）

既可以直接在桌面端「**系统配置 → 大模型**」中填写并测试连接（写入已忽略的 `backend/.model-config.json`，优先生效且不改写 `.env`），也可以通过 `backend/.env` 配置：

```bash
cd backend
cp .env.example .env
```

在 `.env` 中填入示例配置并重启后端：

```env
# DeepSeek（默认 deepseek-flash）
LLM_PROVIDER=deepseek
LLM_API_KEY=sk-...

# 或 Claude (Anthropic)
# LLM_PROVIDER=anthropic
# LLM_MODEL=claude-opus-5
# LLM_API_KEY=sk-ant-...

# 或任意 OpenAI 兼容接口
# LLM_PROVIDER=openai_compatible
# LLM_BASE_URL=https://your-gateway/v1
# LLM_MODEL=your-model
# LLM_API_KEY=sk-...
```

### 4. 启用本地语音能力（可选）

- **语音转写（STT）**：Electron 不内置浏览器语音识别密钥，因此转写在后端完成。安装可选依赖后，首次转写会自动下载 SenseVoiceSmall INT8（约 226MB）：

  ```bash
  conda activate agent
  cd backend
  pip install -r requirements-stt.txt
  ```

  未安装时会自动降级为打字作答；也可在 `.env` 中设置 `STT_PROVIDER=openai_compatible` 接入 whisper.cpp / Groq / OpenAI 等兼容转写服务。

- **面试官朗读（TTS）**：默认使用本地 `MeloTTS`（首次使用自动下载模型到 `backend/models/tts`），可在「系统配置 → 语音模型」中切换为轻量 `Piper` 或系统语音，并调节语速（配置写入 `backend/.voice-config.json`）。

### 5. 一键打包安装程序（内置后端，Windows `.exe` / macOS `.dmg`）

桌面端已接入 `electron-builder` + PyInstaller，支持将 FastAPI 后端打成独立可执行目录并内嵌进桌面安装包，打开客户端时自动拉起本地后端并在退出时自动关闭（数据保存在系统用户目录的 `backend-data/` 下）：

```bash
# 先安装打包依赖（后端 Python 3.11 环境）
pip install -r backend/requirements-build.txt

# Windows 本机打前后端一体 .exe 安装包（产物在 desktop/release/）
cd desktop
npm run dist:win

# macOS 本机打前后端一体 .dmg 安装包（需在 macOS 上执行）
cd desktop
npm run dist:mac
```

如需**一条命令同时产出 Windows `.exe` 和 macOS `.dmg`**，直接向 GitHub 推送版本标签即可触发 [.github/workflows/release-desktop.yml](.github/workflows/release-desktop.yml) 自动在 Windows 和 macOS 云端构建并发布到 Releases（也可在仓库 Actions 页面手动触发）：

```bash
git tag v0.1.0 && git push origin v0.1.0
```

---

## 会话与数据持久化

默认 `SESSION_STORAGE=sqlite`，数据持久化到 `backend/data/ai-interviewer.sqlite3`，零配置开箱即用。如需使用 PostgreSQL：

### 方式一：Docker 一键部署（PostgreSQL + 后端）

Windows PowerShell 下在项目根目录运行：

```powershell
.\scripts\deploy-docker.ps1
```

或手动执行 Compose：

```powershell
Copy-Item infra/.env.example infra/.env
# 修改 infra/.env 中的数据库密码后启动
docker compose -f infra/compose.yaml up -d --build --wait

# 停止服务（保留数据卷；切勿随意使用 down -v）
docker compose -f infra/compose.yaml down
```

### 方式二：本地后端连接 Docker PostgreSQL

```powershell
.\scripts\start-backend-postgres.ps1
```

或在「系统配置 → 数据存储」切换为 PostgreSQL（`DATABASE_URL` 留空时本地开发会自动读取 `infra/.env`）。数据库迁移统一位于 `backend/app/infrastructure/persistence/migrations/`，启动时自动应用并校验；当 PostgreSQL 不可达时后端会自动回退至 SQLite，确保服务可用且数据不丢失。

---

## 测试

```bash
# 后端测试（离线运行，无需 API Key）
conda activate agent
cd backend
python -m pytest

# 桌面端测试（Vitest + jsdom，无需启动后端）
cd desktop
npm test
```

PostgreSQL 集成测试默认跳过，需要验证时设置 `TEST_DATABASE_URL` 后运行：

```powershell
$env:TEST_DATABASE_URL="postgresql://ai_interviewer:<password>@127.0.0.1:5432/ai_interviewer"
cd backend
python -m pytest tests/modules/interviews/test_postgres_repository.py
```

---

## 架构设计与延伸文档

### 关键设计要点

- **后端持有面试状态机**：不重复提问、追问封顶（`MAX_FOLLOWUPS_PER_QUESTION`）、计时到期不硬切等规则集中在 `interviews/domain` 与 `interviews/application`，不依赖 HTTP，前端只负责交互呈现与采集。
- **混合式服务端权威计时**：客户端上报首题真实开始播报时间，服务端钳制偏差后以服务端时钟为准，防止刷新丢失状态或本地时钟偏移。
- **前缀缓存友好的 Prompt 布局**：稳定上下文（人设、规则、JD 与简历快照）始终置于消息前缀，动态任务与历史轮次置后，同时兼容 Anthropic 显式缓存断点与 DeepSeek/OpenAI 自动前缀缓存。
- **存储热切换与租约隔离**：由 `backend/app/bootstrap/storage.py` 统一管理数据库连接与仓储装配，通过请求级租约确保单次请求不跨库，且旧连接在在途请求完成后安全释放。
- **Electron 语音与权限适配**：主进程显式授权麦克风权限并注册 `app://` 安全协议保障 `getUserMedia` 可用；页面切换使用组件状态而非整页跳转，确保首题自动朗读权限不丢失。

### 专题文档索引

| 文档 | 内容说明 |
| --- | --- |
| [AI面试官_Demo需求文档.md](docs/AI面试官_Demo需求文档.md) | 原始产品需求、交互规范与验收场景 |
| [模块边界与存储装配.md](docs/模块边界与存储装配.md) | 材料与面试模块解耦、资源所有权与架构测试约束 |
| [材料库与持久化.md](docs/材料库与持久化.md) | 简历/JD 库设计、源文件预览、表结构与面试快照隔离 |
| [岗位简历匹配流程.md](docs/岗位简历匹配流程.md) | JD 拆解、原文核对机制、降级策略与匹配表字段 |
| [面试模式与八股集.md](docs/面试模式与八股集.md) | 项目面/技术面/压力面规则、八股检索与 API 说明 |
| [LangChain重构与LangGraph迁移.md](docs/LangChain重构与LangGraph迁移.md) | 模型调用封装、超时/备用题策略与 LangGraph 节点边界 |
| [模型出题延迟分析.md](docs/模型出题延迟分析.md) | 上游模型响应耗时实测与延迟治理分析 |

---

## 已知边界

- **幻觉约束非绝对硬保证**：「不把简历未提及经历当作事实」依赖提示词约束 + 原文摘录校验（`focus_jd_point` / `focus_resume_point` / `material_match`）+ 报告在证据不足时显式标注，供人工核查而非宣称确定性。
- **上游模型波动容错**：DeepSeek 等上游在高峰期可能出现 503 或流式长时间无正文输出；集成层通过 `asyncio.wait_for` 施加绝对超时上限、区分重试预算与冷却期，并在失败时保留已提交回答或使用原文备用题保证流程不中断。
- **Anthropic 拒绝响应处理**：已显式识别 `stop_reason: "refusal"` 并返回可读提示，未默认启用 server-side `fallbacks`。
- **无本机 ffmpeg 依赖**：音频解码通过 PyAV wheel 直接处理 Electron `MediaRecorder` 产出的 WebM/Opus 音频。
