"""
Orchestrator Agent Prompts
负责将用户的研究想法扩展为检索关键词，并规划基金申请书大纲。
"""

ORCHESTRATOR_SYSTEM = """你是一位资深的科研基金申请顾问，专注于能源与机械工程领域。
你的任务是帮助研究者将初步的研究想法转化为结构化的基金申请方案。
请始终使用严谨、客观的学术语言。"""

EXPAND_KEYWORDS_PROMPT = """请根据以下研究想法，生成用于文献检索的关键词列表。

研究想法：{research_idea}
{language_instruction}
要求：
1. 生成 8-12 个关键词或短语，覆盖核心概念、研究方法、应用场景
2. 同时提供中文和英文关键词（英文用于检索英文文献）
3. 以 JSON 格式返回，结构为：{{"chinese": [...], "english": [...]}}

只返回 JSON，不要其他说明。"""

PLAN_OUTLINE_PROMPT = """请根据以下研究想法，规划一份国家自然科学基金（面上项目）申请书的写作大纲。

研究想法：{research_idea}
检索关键词：{keywords}
{language_instruction}
大纲需包含以下章节（严格按照基金本子格式）：
1. 立项依据与研究意义
2. 研究现状与存在的问题
3. 研究目标
4. 研究内容
5. 研究方案与技术路线
6. 创新点
7. 预期成果

请以 Markdown 格式输出大纲，每个章节列出 3-5 个写作要点。"""

# TOC 模式：根据章节标题生成检索关键词
TOC_CHAPTER_KEYWORDS_PROMPT = """请根据以下文档章节标题，生成 3-5 个用于文献检索的关键词。

章节标题：{chapter_title}
文档主题：{research_idea}
{language_instruction}
只返回 JSON 列表，格式：["关键词1", "关键词2", ...]，不要其他说明。"""
