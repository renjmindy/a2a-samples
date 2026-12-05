# 导入必要的模块和类
from a2a.server.agent_execution import AgentExecutor, RequestContext  # 代理执行相关基础类
from a2a.server.events import EventQueue  # 事件队列处理
from a2a.utils import new_agent_text_message  # 工具函数，创建文本消息


class HelloWorldAgent:
    """Hello World 代理实现类，提供基础问候功能。"""

    async def invoke(self) -> str:
        """
        执行代理的核心方法（业务代码， api ， 数据库，具体业务函数）
        
        返回:
            str: 固定的问候语字符串
        """
        return 'Hello World'  # 返回基础问候语



class HelloWorldAgentExecutor(AgentExecutor):
    """Hello World 代理执行器，封装业务逻辑执行流程。"""

    def __init__(self):
        """初始化执行器，创建HelloWorldAgent实例。"""
        self.agent = HelloWorldAgent()  # 初始化代理实例

    async def execute(
        self,
        context: RequestContext,  # 请求上下文
        event_queue: EventQueue,  # 事件队列
    ) -> None:
        """
        执行代理逻辑并将结果放入事件队列
        
        参数:
            context: 包含请求相关信息的上下文
            event_queue: 用于发送响应的事件队列
        """
        result = await self.agent.invoke()  # 调用代理执行业务逻辑
        await event_queue.enqueue_event(new_agent_text_message(result))  # 将结果放入事件队列

    async def cancel(
        self, 
        context: RequestContext,  # 请求上下文
        event_queue: EventQueue  # 事件队列
    ) -> None:
        """
        取消操作处理（本实现不支持取消）
        
        抛出:
            Exception: 总是抛出不支持取消的异常
        """
        raise Exception('cancel not supported')  # 本代理不支持取消操作

