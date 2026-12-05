# 导入必要的库和模块
import logging  # 日志记录
import json  # JSON处理

from typing import Any  # 类型注解
from uuid import uuid4  # 生成唯一ID

import httpx  # 异步HTTP客户端

# 从A2A框架导入客户端和类型
from a2a.client import A2ACardResolver, A2AClient  # 代理卡解析器和客户端
from a2a.types import (  # 类型定义
    AgentCard,  # 代理卡
    MessageSendParams,  # 消息发送参数
    SendMessageRequest,  # 发送消息请求
    SendStreamingMessageRequest,  # 发送流式消息请求
)


# 定义代理卡路径常量
PUBLIC_AGENT_CARD_PATH = '/.well-known/agent.json'  # 公共代理卡路径
EXTENDED_AGENT_CARD_PATH = '/agent/authenticatedExtendedCard'  # 认证扩展代理卡路径


async def main() -> None:
    """主异步函数，测试A2A客户端功能"""
    
    # 配置日志记录，显示INFO级别及以上消息
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger(__name__)  # 获取当前模块的logger实例

    # 设置基础URL和超时
    base_url = 'http://localhost:9998'  # 本地测试服务器地址
    timeout = httpx.Timeout(30.0, connect=10.0)  # 总超时30秒，连接超时10秒
    
    # 创建异步HTTP客户端上下文
    async with httpx.AsyncClient(timeout=timeout) as httpx_client:
        # 初始化A2ACardResolver
        resolver = A2ACardResolver(
            httpx_client=httpx_client,  # 传入HTTP客户端
            base_url=base_url,  # 基础URL
            # agent_card_path使用默认值，extended_agent_card_path也使用默认值
        )

        # 获取公共代理卡并初始化客户端
        final_agent_card_to_use: AgentCard | None = None  # 最终使用的代理卡

        try:
            logger.info(
                f'尝试从 {base_url}{PUBLIC_AGENT_CARD_PATH} 获取公共代理卡'
            )
            _public_card = (
                await resolver.get_agent_card()  # 从默认公共路径获取代理卡
            )
            logger.info('成功获取公共代理卡:')
            logger.info(
                _public_card.model_dump_json(indent=2, exclude_none=True)  # 打印代理卡JSON
            )
            final_agent_card_to_use = _public_card  # 设置最终使用的代理卡
            logger.info(
                '\n使用PUBLIC代理卡初始化客户端(默认)'
            )

            # 检查公共代理卡是否支持认证扩展卡
            if _public_card.supportsAuthenticatedExtendedCard:
                try:
                    logger.info(
                        '\n公共代理卡支持认证扩展卡。尝试从: '
                        f'{base_url}{EXTENDED_AGENT_CARD_PATH} 获取'
                    )
                    auth_headers_dict = {
                        'Authorization': 'Bearer dummy-token-for-extended-card'  # 模拟认证token
                    }
                    _extended_card = await resolver.get_agent_card(
                        relative_card_path=EXTENDED_AGENT_CARD_PATH,  # 扩展卡路径
                        http_kwargs={'headers': auth_headers_dict},  # 认证头
                    )
                    logger.info(
                        '成功获取认证扩展代理卡:'
                    )
                    logger.info(
                        _extended_card.model_dump_json(  # 打印扩展卡JSON
                            indent=2, exclude_none=True
                        )
                    )
                    final_agent_card_to_use = (
                        _extended_card  # 更新为使用扩展卡
                    )
                    logger.info(
                        '\n使用AUTHENTICATED EXTENDED代理卡初始化客户端'
                    )
                except Exception as e_extended:
                    logger.warning(
                        f'获取扩展代理卡失败: {e_extended}。将继续使用公共代理卡。',
                        exc_info=True,
                    )
            elif (
                _public_card
            ):  # supportsAuthenticatedExtendedCard为False或None
                logger.info(
                    '\n公共代理卡未表明支持扩展卡。使用公共代理卡。'
                )

        except Exception as e:
            logger.error(
                f'获取公共代理卡时发生严重错误: {e}', exc_info=True
            )
            raise RuntimeError(
                '获取公共代理卡失败。无法继续。'
            ) from e

        # 初始化A2AClient
        client = A2AClient(
            httpx_client=httpx_client,  # HTTP客户端
            agent_card=final_agent_card_to_use  # 使用的代理卡
        )
        logger.info('A2AClient初始化完成。')

        # 构造发送消息的payload
        # send_message_payload: dict[str, Any] = {
        #     'message': {
        #         'role': 'user',  # 用户角色
        #         'parts': [  # 消息部分
        #             {'kind': 'text', 'text': '10美元等于多少人民币？'}  # 文本消息
        #         ],
        #         'messageId': uuid4().hex,  # 生成唯一消息ID
        #     },
        # }
        # # 创建发送消息请求
        # request = SendMessageRequest(
        #     id=str(uuid4()),  # 生成唯一请求ID
        #     params=MessageSendParams(**send_message_payload)  # 消息发送参数
        # )

        # # 发送消息并获取响应
        # response = await client.send_message(request)
        # print("\n=== 单轮对话消息响应块 ===")
        # print(json.dumps(response.model_dump(mode='json', exclude_none=True), 
        #                indent=2, ensure_ascii=False))  # 格式化打印响应JSON



        # 生成新的任务ID和上下文ID
        task_id = uuid4().hex
        contextId = uuid4().hex
        # 多轮对话测试
        send_message_payload_multiturn: dict[str, Any] = {
            'message': {
                'role': 'user',  # 用户角色
                'parts': [  # 消息部分
                    {'kind': 'text', 'text': '美元的汇率是多少?'}  # 文本消息
                ],
                'messageId': uuid4().hex,  # 生成唯一消息ID
                'taskId': task_id,  # 使用第一轮的任务ID
                'contextId': contextId  # 使用第一轮的上下文ID
            },
        }
        #多轮对话-第一次请求
        request = SendMessageRequest(
            id=str(uuid4()),  # 生成唯一请求ID
            params=MessageSendParams(**send_message_payload_multiturn)  # 消息发送参数
        )

        # 发送第二轮消息并获取响应
        response = await client.send_message(request)
        print("\n=== 多轮对话-第一次消息响应块 ===")
        print(json.dumps(response.model_dump(mode='json', exclude_none=True), 
                       indent=2, ensure_ascii=False))  # 格式化打印响应JSON

        

        #多轮对话-第二次消息构建
        second_send_message_payload_multiturn: dict[str, Any] = {
            'message': {
                'role': 'user',  # 用户角色
                'parts': [  # 消息部分
                    {'kind': 'text', 'text': '美元对加币的汇率'}  # 文本消息
                ],
                'messageId': uuid4().hex,  # 生成唯一消息ID
                'taskId': task_id,  # 使用第一轮的任务ID
                'contextId': contextId  # 使用第一轮的上下文ID
            },
        }

        #多轮对话-第二次请求
        second_request = SendMessageRequest(
            id=str(uuid4()),  # 生成唯一请求ID
            params=MessageSendParams(**second_send_message_payload_multiturn)  # 消息发送参数
        )
        # 发送第二轮消息并获取响应
        print("\n=== 多轮对话-第二次消息响应块 ===")
        second_response = await client.send_message(second_request)
        
        print(json.dumps(second_response.model_dump(mode='json', exclude_none=True), 
                       indent=2, ensure_ascii=False))  # 格式化打印响应JSON

        # 流式消息测试
        # streaming_request = SendStreamingMessageRequest(
        #     id=str(uuid4()),  # 生成唯一请求ID
        #     params=MessageSendParams(**send_message_payload)  # 使用相同的消息payload
        # )

        # # 获取流式响应
        # stream_response = client.send_message_streaming(streaming_request)

        # # 异步处理流式响应块
        # print("\n=== 流式对话消息响应块 ===")
        # async for chunk in stream_response:
        #     print("\n=== 流式消息响应块 ===")
        #     print(json.dumps(chunk.model_dump(mode='json', exclude_none=True), 
        #                    indent=2, ensure_ascii=False))
        #     print("===================")


if __name__ == '__main__':
    """主程序入口"""
    import asyncio  # 异步IO库

    asyncio.run(main())  # 运行主异步函数
