# 导入必要的库和模块
import logging  # 日志记录

# 从a2a框架导入所需组件
from a2a.server.agent_execution import AgentExecutor, RequestContext  # 代理执行相关类
from a2a.server.events import EventQueue  # 事件队列处理
from a2a.server.tasks import TaskUpdater  # 任务更新器
from a2a.types import (  # 类型定义
    InternalError,  # 内部错误
    InvalidParamsError,  # 无效参数错误
    Part,  # 消息部分
    Task,  # 任务
    TaskState,  # 任务状态
    TextPart,  # 文本部分
    UnsupportedOperationError,  # 不支持的操作错误
)
from a2a.utils import (  # 工具函数
    new_agent_text_message,  # 创建代理文本消息
    new_task,  # 创建新任务
)
from a2a.utils.errors import ServerError  # 服务器错误

# 导入本地模块
from app.agent import CurrencyAgent  # 货币代理实现


# 配置日志记录
logging.basicConfig(level=logging.INFO)  # 设置日志级别为INFO
logger = logging.getLogger(__name__)  # 获取当前模块的logger


class CurrencyAgentExecutor(AgentExecutor):
    """货币转换代理执行器示例"""

    def __init__(self):
        """初始化货币代理执行器"""
        self.agent = CurrencyAgent()  # 创建货币代理实例

    async def execute(
        self,
        context: RequestContext,  # 请求上下文，包含请求信息、当前任务等
        event_queue: EventQueue,  # 事件队列，用于发送状态更新和结果
    ) -> None:
        """执行货币转换请求的核心方法
        
        该方法处理货币转换请求的生命周期，包括：
        - 请求验证
        - 任务创建/获取
        - 流式处理代理响应
        - 状态更新和结果返回
        
        参数:
            context: 请求上下文对象，包含:
                - message: 原始请求消息
                - current_task: 当前任务(如果存在)
            event_queue: 用于发送任务状态更新和结果的事件队列
        """
        # 1. 请求验证阶段
        error = self._validate_request(context)  # 验证请求参数有效性
        if error:
            raise ServerError(error=InvalidParamsError())  # 参数无效时抛出异常

        # 2. 任务初始化阶段
        query = context.get_user_input()  # 从上下文中提取用户输入文本
        task = context.current_task  # 获取当前关联的任务(多轮对话时可能已存在)
        if not task:
            # 如果是新任务，创建任务对象并加入事件队列
            task = new_task(context.message)  # 基于消息创建新任务
            await event_queue.enqueue_event(task)  # 通知系统有新任务创建

        # 3. 创建任务更新器，用于后续状态更新
        updater = TaskUpdater(event_queue, task.id, task.contextId)  # 初始化任务更新器

        try:
            # 4. 流式处理代理响应
            async for item in self.agent.stream(query, task.contextId):
                # 从代理获取的流式响应项包含:
                is_task_complete = item['is_task_complete']  # 任务是否完成标志
                require_user_input = item['require_user_input']  # 是否需要用户输入
                content = item['content']  # 实际响应内容

                # 5. 根据代理响应状态处理不同情况
                if not is_task_complete and not require_user_input:
                    # 5.1 任务进行中且不需要用户输入 - 发送工作状态更新
                    await updater.update_status(
                        TaskState.working,  # 设置任务状态为"进行中"
                        new_agent_text_message(  # 创建代理响应消息
                            content,  # 代理生成的内容
                            task.contextId,  # 上下文ID保持对话连续性
                            task.id,  # 关联的任务ID
                        ),
                    )
                elif require_user_input:
                    # 5.2 需要用户输入 - 标记为需要输入并终止处理
                    await updater.update_status(
                        TaskState.input_required,  # 设置任务状态为"需要输入"
                        new_agent_text_message(
                            content,
                            task.contextId,
                            task.id,
                        ),
                        final=True,  # 标记为最终响应
                    )
                    break  # 终止流式处理
                else:
                    # 5.3 任务完成 - 添加结果并标记任务完成
                    await updater.add_artifact(  # 添加任务结果
                        [Part(root=TextPart(text=content))],  # 将内容包装为文本部分
                        name='conversion_result',  # 结果名称
                    )
                    await updater.complete()  # 标记任务完成
                    break  # 终止流式处理

        except Exception as e:
            # 6. 异常处理
            logger.error(f'处理流式响应时发生错误: {e}')
            raise ServerError(error=InternalError()) from e  # 转换为服务器内部错误

    def _validate_request(self, context: RequestContext) -> bool:
        """验证请求的有效性
        
        参数:
            context: 请求上下文
            
        返回:
            bool: 总是返回False表示验证通过
        """
        return False  # 本实现中总是验证通过

    async def cancel(
        self, 
        request: RequestContext,  # 请求上下文
        event_queue: EventQueue  # 事件队列
    ) -> Task | None:
        """取消任务（本实现不支持取消）
        
        抛出:
            ServerError: 总是抛出不支持操作错误
        """
        raise ServerError(error=UnsupportedOperationError())  # 不支持取消操作
