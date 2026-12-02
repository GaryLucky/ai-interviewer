# 出题调用重构与 LangGraph 迁移边界

## 这次改了什么

- `backend/app/infrastructure/ai/factory.py` 让 DeepSeek 和 OpenAI 兼容模型的文字生成走 `LangChainProvider`。离线 `echo` 和 Anthropic 路径维持原有接口。
- `backend/app/infrastructure/ai/langchain_provider.py` 使用 LangChain 消息对象和聊天模型 runnable。岗位、简历组成稳定的第一条 system 消息；任务说明和历史问答依次跟随。要求 JSON 输出后仍在本地校验字段，避免供应商只保证 JSON 语法却遗漏问题内容。
- 关闭 SDK 内部重试，由本层控制每次调用的时间和次数。DeepSeek 出题每次最多 12 秒、最多 2 次，连同短暂退避约 25 秒。题目关闭默认思考模式；仍无响应时使用岗位和简历原文生成备用问题，并在界面提示。其后 120 秒内直接使用备用问题，避免每道题重复等待。回答先保存的既有流程保留。
- 图片文字提取仍用现有 OpenAI 兼容接口适配器。当前 LangChain DeepSeek 集成的图片输入支持不适用于此路径。

## 仍可能失败的情况

上游服务如果持续超时或排队，LangChain 不能代替上游恢复。真实测试中，模型列表和余额接口正常，但最简单的生成请求仍持续超时，流式请求超过 90 秒只返回保活信息。备用题可以保证面试继续，但质量和针对性低于模型正常出题。报告仍由真实模型生成，上游故障期间可能失败，应用不会伪造分析。

## 以后接 LangGraph

当前边界已经分成三层：

1. `build_question_request` 把面试状态转换为 `GenerationRequest`，不访问网络或数据库。
2. `LLMProvider.generate_structured` 是一次可替换的模型步骤，返回已校验的 `GenerationResult`。LangGraph 节点可调用它，并把 `result.data` 作为状态更新返回。
3. `InterviewService._generate_question` 按业务规则检查追问次数、创建 `Question`、保存会话。数据库写入仍留在应用服务层，避免图重试时重复追加问题。

迁移时先定义可序列化的图状态（会话 ID、问题历史、材料、追问许可和生成结果），用节点执行第 1、2 步，再在图成功后由应用服务提交第 3 步。不要把 `InterviewSession` 对象直接放入图状态；它带有可变状态，图重放时容易重复写入。

## 验证

运行 `backend` 下的 `pytest -q`，并在 `desktop` 下运行 `npm run build`。离线测试覆盖消息顺序、无效结构重试、超时上限、冷却期和备用题。使用当前 DeepSeek 配置创建面试的真实验证显示：两次生成请求超时后，约 25 秒返回备用题，且岗位和简历焦点都来自原文。
