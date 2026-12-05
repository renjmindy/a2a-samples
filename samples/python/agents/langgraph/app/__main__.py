# 导入必要的库和模块
import logging  # 日志记录
import os  # 操作系统接口
import sys  # 系统相关功能

import click  # 命令行界面工具
import httpx  # 异步HTTP客户端
import uvicorn  # ASGI服务器

# 从a2a框架导入所需组件
from a2a.server.apps import A2AStarletteApplication  # A2A Starlette应用框架
from a2a.server.request_handlers import DefaultRequestHandler  # 默认请求处理器
from a2a.server.tasks import (  # 任务相关组件
    InMemoryPushNotifier,  # 内存推送通知器
    InMemoryTaskStore,  # 内存任务存储
)
from a2a.types import (  # 类型定义
    AgentCapabilities,  # 代理能力定义
    AgentCard,  # 代理卡片
    AgentSkill,  # 代理技能
)
from dotenv import load_dotenv  # 环境变量加载

# 导入本地模块
from app.agent import CurrencyAgent  # 货币代理实现
from app.agent_executor import CurrencyAgentExecutor  # 货币代理执行器


# 加载.env文件中的环境变量
load_dotenv()

# 配置日志记录
logging.basicConfig(level=logging.INFO)  # 设置日志级别为INFO
logger = logging.getLogger(__name__)  # 获取当前模块的logger


class MissingAPIKeyError(Exception):
    """自定义异常：当缺少必要的API密钥时抛出"""


@click.command()  # 定义click命令行命令
@click.option('--host', 'host', default='localhost', help='服务器监听的主机地址')
@click.option('--port', 'port', default=9998, help='服务器监听的端口号')
def main(host, port):
    """启动货币代理服务器"""
    try:
        # 定义代理能力：支持流式响应和推送通知
        capabilities = AgentCapabilities(
            streaming=True,  # 支持流式响应
            pushNotifications=True  # 支持推送通知
        )

        # 定义货币转换技能
        skill = AgentSkill(
            id='convert_currency',  # 技能唯一ID
            name='Currency Exchange Rates Tool',  # 技能名称
            description='帮助转换不同货币之间的汇率',  # 技能描述
            tags=['currency conversion', 'currency exchange'],  # 技能标签
            examples=['What is exchange rate between USD and GBP?'],  # 示例问题
        )
        # 创建代理卡片
        agent_card = AgentCard(
            name='Currency Agent',  # 代理名称
            description='提供货币汇率转换服务',  # 代理描述
            url=f'http://{host}:{port}/',  # 代理服务URL
            version='1.0.0',  # 版本号
            defaultInputModes=CurrencyAgent.SUPPORTED_CONTENT_TYPES,  # 支持的输入类型
            defaultOutputModes=CurrencyAgent.SUPPORTED_CONTENT_TYPES,  # 支持的输出类型
            capabilities=capabilities,  # 代理能力
            skills=[skill],  # 包含的技能列表
        )

        # 初始化HTTP客户端
        httpx_client = httpx.AsyncClient()

        # 初始化请求处理器
        request_handler = DefaultRequestHandler(
            agent_executor=CurrencyAgentExecutor(),  # 货币代理执行器
            task_store=InMemoryTaskStore(),  # 内存任务存储
            push_notifier=InMemoryPushNotifier(httpx_client),  # 内存推送通知器
        )

        # 创建A2A Starlette应用
        server = A2AStarletteApplication(
            agent_card=agent_card,  # 设置代理卡片
            http_handler=request_handler  # 设置请求处理器
        )

        # 启动ASGI服务器
        uvicorn.run(
            server.build(),  # 构建应用
            host=host,  # 监听主机
            port=port  # 监听端口
        )

    except MissingAPIKeyError as e:
        logger.error(f'错误: {e}')  # 记录API密钥缺失错误
        sys.exit(1)  # 退出程序，返回错误码1
    except Exception as e:
        logger.error(f'服务器启动过程中发生错误: {e}')  # 记录其他错误
        sys.exit(1)  # 退出程序，返回错误码1


if __name__ == '__main__':
    main()
