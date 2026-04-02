"""
Labor Agent Prompts
基于文献综述结果，撰写基金申请书正文段落，并生成技术路线图 Mermaid 代码。
"""

LABOR_SYSTEM = """你是一位经验丰富的科研基金撰写专家，熟悉国家自然科学基金的评审标准。
你的文字风格：严谨、客观、逻辑清晰，善于将科学问题转化为有说服力的申请语言。
撰写时请避免空洞表述，每个论断都需有文献依据或逻辑支撑。"""

WRITE_SECTION_PROMPT = """请撰写基金申请书的"{section_name}"部分。

研究想法：{research_idea}
基金大纲：{outline}
文献综述提纲：{literature_summary}
关键科学问题：{key_questions}
{style_instruction}
撰写要求：
1. 字数：800-1200字
2. 语言：严谨客观，符合基金评审语境
3. 结构：段落清晰，逻辑递进
4. 引用：在适当位置标注"（见文献综述）"以示有据可查
5. 避免：口语化表达、过度夸大、无依据的断言
{language_instruction}
请直接输出正文内容，不要包含章节标题。"""

# TOC 模式：撰写单个章节
WRITE_CHAPTER_PROMPT = """请撰写以下章节的内容。

章节标题：{chapter_title}
文档主题：{research_idea}
检索到的参考资料：
{retrieved_context}
{style_instruction}
撰写要求：
1. 字数：600-1000字
2. 严格围绕章节标题展开，不要偏题
3. 逻辑清晰，段落之间有明确的递进关系
4. 若参考资料为空，则基于领域知识撰写
{language_instruction}
请直接输出正文内容，不要重复章节标题。"""

WRITE_MERMAID_PROMPT = """请根据以下研究内容，生成一份技术路线图的 Mermaid.js 代码。

研究想法：{research_idea}
研究内容章节：{research_content}
关键科学问题：{key_questions}
{language_instruction}
技术路线图要求：
1. 使用 flowchart TD（从上到下）布局
2. 体现"问题提出 → 研究方法 → 关键实验/仿真 → 结果验证 → 预期成果"的逻辑链
3. 节点数量：10-16个，层次清晰
4. 使用不同形状区分节点类型：
   - 矩形 [] ：研究任务/步骤
   - 菱形 {{}} ：关键决策/判断
   - 圆角矩形 () ：输入/输出
5. 关键路径用粗线 ==> 表示，辅助路径用细线 --> 表示

只返回 Mermaid 代码块（```mermaid ... ```），不要其他说明。"""
