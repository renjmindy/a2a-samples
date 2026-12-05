# 导入必要的库和模块
import uvicorn  # ASGI服务器，用于运行FastAPI/Starlette应用

# 从a2a框架导入所需组件
from a2a.server.apps import A2AStarletteApplication  # A2A Starlette应用框架
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import (
    AgentCapabilities,
    AgentCard,
    AgentSkill,
)
from agent_executor import (
    HelloWorldAgentExecutor,  # type: ignore[import-untyped]
)


if __name__ == '__main__':
    # 定义基础代理技能 - 返回简单的Hello World问候
    skill = AgentSkill(
        id='hello_world',  # 技能唯一标识符
        name='Returns hello world',  # 技能名称
        description='给出问候',  # 技能描述
        tags=['hello world'],  # 技能标签，用于分类
        examples=['hi', 'hello world'],  # 示例输入
    )
    
    # 定义扩展代理技能 - 仅对认证用户可用的增强版问候
    extended_skill = AgentSkill(
        id='super_hello_world',  # 扩展技能唯一标识符
        name='返回超级hello world',  # 扩展技能名称
        description='一个更热情的问候，仅面向已认证用户。',  # 详细描述
        tags=['hello world', 'super', 'extended'],  # 扩展标签
        examples=['super hi', 'give me a super hello'],  # 扩展技能示例
    )

    # 定义公共代理卡片 - 包含基础技能，对所有用户可见
    public_agent_card = AgentCard(
        name='Hello World Agent',  # 代理名称
        description='Just a hello world agent',  # 代理描述
        url='http://localhost:9999/',  # 代理服务URL
        version='1.0.0',  # 版本号
        defaultInputModes=['text'],  # 默认输入模式
        defaultOutputModes=['text'],  # 默认输出模式
        capabilities=AgentCapabilities(streaming=True),  # 支持流式响应
        skills=[skill],  # 仅包含基础技能
        supportsAuthenticatedExtendedCard=True,  # 指示是否支持扩展卡片
    )
    # 代理卡片

    # 创建认证扩展代理卡片 - 继承公共卡片并添加扩展技能
    specific_extended_agent_card = public_agent_card.model_copy(
        update={
            'name': 'Hello World Agent - Extended Edition',  # 更明确的名称
            'description': 'The full-featured hello world agent for authenticated users.',  # 详细描述
            'version': '1.0.1',  # 更新版本号
            # 其他字段如url、输入输出模式等从公共卡片继承
            'skills': [
                skill,  # 保留基础技能
                extended_skill,  # 添加扩展技能
            ],  # 包含所有技能的完整集合
        }
    )

    # 初始化请求处理器，连接业务逻辑执行器和任务存储
    request_handler = DefaultRequestHandler(
        agent_executor=HelloWorldAgentExecutor(),  # 使用HelloWorld代理执行器
        task_store=InMemoryTaskStore(),  # 内存任务存储，用于跟踪请求状态
    )

    # 创建A2A Starlette应用实例
    server = A2AStarletteApplication(
        agent_card=public_agent_card,  # 设置公共代理卡片
        http_handler=request_handler,  # 设置请求处理器
        extended_agent_card=specific_extended_agent_card,  # 设置扩展代理卡片
    )

    # 启动ASGI服务器，运行代理服务
    uvicorn.run(server.build(), host='localhost', port=9999)  # 监听localhost的9999端口
