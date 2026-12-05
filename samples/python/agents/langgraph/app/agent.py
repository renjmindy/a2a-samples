# 导入必要的库和模块
from collections.abc import AsyncIterable  # 异步迭代器
from typing import Any, Literal  # 类型注解

import httpx  # 异步HTTP客户端
import os  # 操作系统接口

# 导入LangChain相关模块
from langchain_core.messages import AIMessage, ToolMessage  # AI消息和工具消息
from langchain_core.tools import tool  # 工具装饰器
from langchain_google_genai import ChatGoogleGenerativeAI  # Google生成式AI聊天模型
from langchain_openai import ChatOpenAI  # OpenAI聊天模型
from langgraph.checkpoint.memory import MemorySaver  # 内存检查点保存器
from langgraph.prebuilt import create_react_agent  # 创建React代理
from pydantic import BaseModel  # 数据验证和设置管理


# 初始化内存检查点保存器
memory = MemorySaver()  # 用于保存代理的对话状态


@tool
def get_exchange_rate(
    currency_from: str = 'USD',  # 源货币代码，默认为美元
    currency_to: str = 'EUR',  # 目标货币代码，默认为欧元
    currency_date: str = 'latest',  # 汇率日期，默认为最新
):
    """获取货币汇率工具
    
    此工具用于从Frankfurter API获取货币汇率数据

    参数:
        currency_from: 要转换的源货币代码(如"USD")
        currency_to: 要转换成的目标货币代码(如"EUR")
        currency_date: 汇率日期或"latest"(最新)，默认为"latest"

    返回:
        包含汇率数据的字典，如果请求失败则返回错误信息
    """
    try:
        print("=======reqeust currency api======")
        print(f'https://api.frankfurter.dev/v1/{currency_date}')
        response = httpx.get(
            f'https://api.frankfurter.dev/v1/{currency_date}',
            params={'from': currency_from, 'to': currency_to},
        )

        response.raise_for_status()

        data = response.json()
        print(data)
        if 'rates' not in data:
            return {'error': 'Invalid API response format.'}
        return data
    except httpx.HTTPError as e:
        return {'error': f'API request failed: {e}'}
    except ValueError:
        return {'error': 'Invalid JSON response from API.'}


class ResponseFormat(BaseModel):
    """定义代理响应格式
    
    用于规范代理对用户的响应格式
    """
    
    status: Literal['input_required', 'completed', 'error'] = 'input_required'  # 响应状态
    message: str  # 响应消息内容


class CurrencyAgent:
    """货币代理 - 专门用于货币转换的助手
    
    此代理专门处理货币转换相关查询，使用get_exchange_rate工具获取汇率数据
    """

    # 系统指令，定义代理的行为准则
    SYSTEM_INSTRUCTION = (
        '你是一个专门用于货币转换的助手。'
        "你的唯一目的是使用'get_exchange_rate'工具回答有关货币汇率的问题。"
        '如果用户询问与货币转换或汇率无关的内容，'
        '请礼貌地说明你无法帮助该主题，只能协助处理与货币相关的查询。'
        '不要尝试回答不相关的问题或将工具用于其他目的。'
        '如果用户需要提供更多信息，请将响应状态设置为input_required。'
        '如果在处理请求时出现错误，请将响应状态设置为error。'
        '如果请求完成，请将响应状态设置为completed。'
    )

    def __init__(self):
        """初始化货币代理"""
        
        # 初始化OpenAI聊天模型
        self.model = ChatOpenAI(
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),  # 从环境变量读取模型名，默认 gpt-4o-mini
            api_key=os.getenv("OPENAI_API_KEY"),  # 从环境变量获取API密钥
            base_url=os.getenv("OPENAI_BASE_URL")  # 从环境变量获取API基础URL
        )

        # 定义代理可用的工具
        self.tools = [get_exchange_rate]  # 只包含汇率查询工具

        # 创建React代理
        self.graph = create_react_agent(
            model=self.model,  # 使用的语言模型
            tools=self.tools,  # 可用的工具列表 
            checkpointer=memory,  # 使用内存检查点保存器
            prompt=self.SYSTEM_INSTRUCTION,  # 系统指令
            response_format=ResponseFormat,  # 响应格式
        )

    def invoke(self, query: str, context_id: str) -> str:
        """同步调用代理处理查询
        
        参数:
            query: 用户查询内容
            context_id: 对话上下文ID
            
        返回:
            代理的响应字符串
        """
        config = {'configurable': {'thread_id': context_id}}  # 配置上下文ID
        self.graph.invoke({'messages': [('user', query)]}, config)  # 调用代理
        return self.get_agent_response(config)  # 获取并返回代理响应

    async def stream(self, query: str, context_id: str) -> AsyncIterable[dict[str, Any]]:
        """异步流式处理查询
        
        参数:
            query: 用户查询内容
            context_id: 对话上下文ID
            
        返回:
            异步生成器，产生代理的响应字典
        """
        inputs = {'messages': [('user', query)]}  # 输入消息
        config = {'configurable': {'thread_id': context_id}}  # 配置上下文ID

        # 流式处理代理响应
        for item in self.graph.stream(inputs, config, stream_mode='values'):
            message = item['messages'][-1]  # 获取最新消息
            
            # 处理AI工具调用消息
            if (
                isinstance(message, AIMessage)
                and message.tool_calls
                and len(message.tool_calls) > 0
            ):
                yield {
                    'is_task_complete': False,  # 任务未完成
                    'require_user_input': False,  # 不需要用户输入
                    'content': '正在查询汇率...',  # 响应内容
                }
            # 处理工具消息
            elif isinstance(message, ToolMessage):
                yield {
                    'is_task_complete': False,
                    'require_user_input': False,
                    'content': '正在处理汇率数据...',
                }

        # 返回最终响应
        yield self.get_agent_response(config)

    def get_agent_response(self, config: dict) -> dict:
        """获取代理的格式化响应
        
        参数:
            config: 包含线程ID的配置字典
            
        返回:
            包含响应状态和内容的字典
        """
        current_state = self.graph.get_state(config)  # 获取当前状态
        structured_response = current_state.values.get('structured_response')  # 获取结构化响应
        
        # 处理不同类型的响应状态
        if structured_response and isinstance(structured_response, ResponseFormat):
            if structured_response.status == 'input_required':
                return {
                    'is_task_complete': False,  # 任务未完成
                    'require_user_input': True,  # 需要用户输入
                    'content': structured_response.message,  # 响应消息
                }
            if structured_response.status == 'error':
                return {
                    'is_task_complete': False,
                    'require_user_input': True,
                    'content': structured_response.message,
                }
            if structured_response.status == 'completed':
                return {
                    'is_task_complete': True,  # 任务完成
                    'require_user_input': False,  # 不需要用户输入
                    'content': structured_response.message,
                }

        # 默认错误响应
        return {
            'is_task_complete': False,
            'require_user_input': True,
            'content': '当前无法处理您的请求，请稍后再试。',
        }

    # 支持的输入/输出内容类型
    SUPPORTED_CONTENT_TYPES = ['text', 'text/plain']  # 纯文本格式
