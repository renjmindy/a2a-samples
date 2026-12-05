# 导入必要的库和模块
import logging  # 日志记录
from typing import Any  # 类型注解
from uuid import uuid4  # 生成唯一ID
import httpx  # 异步HTTP客户端
# 从a2a框架导入客户端和类型定义
from a2a.client import A2ACardResolver, A2AClient  # 卡片解析器和客户端
from a2a.types import (  # 类型定义
    AgentCard,
    MessageSendParams,
    SendMessageRequest,
    SendStreamingMessageRequest,
)

async def main() -> None:
    # 定义代理卡片路径常量
    PUBLIC_AGENT_CARD_PATH = '/.well-known/agent.json'  # 公共卡片路径
    EXTENDED_AGENT_CARD_PATH = '/agent/authenticatedExtendedCard'  # 扩展卡片路径

    # 配置日志记录，显示INFO级别及以上消息
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger(__name__)  # 获取logger实例

    base_url = 'http://localhost:9999'

    async with httpx.AsyncClient() as httpx_client:
        # 初始化A2A卡片解析器
        resolver = A2ACardResolver(
            httpx_client=httpx_client,  # 传入异步HTTP客户端
            base_url=base_url,  # 设置基础URL
            # agent_card_path使用默认值，extended_agent_card_path也使用默认值
        )
        final_agent_card_to_use: AgentCard | None = None
        try:
            logger.info(
                f'Attempting to fetch public agent card from: {base_url}{PUBLIC_AGENT_CARD_PATH}'
            )
            _public_card = (
                await resolver.get_agent_card()  # 从默认公共路径获取代理卡片
            )  
            logger.info('Successfully fetched public agent card:')
            logger.info(
                _public_card.model_dump_json(indent=2, exclude_none=True)
            )
            final_agent_card_to_use = _public_card
            logger.info(
                '\nUsing PUBLIC agent card for client initialization (default).'
            )

            if _public_card.supportsAuthenticatedExtendedCard:
                try:
                    logger.info(
                        f'\nPublic card supports authenticated extended card. Attempting to fetch from: {base_url}{EXTENDED_AGENT_CARD_PATH}'
                    )
                    # 设置认证头信息，用于获取扩展卡片
                    auth_headers_dict = {
                        'Authorization': 'Bearer dummy-token-for-extended-card'  # 示例认证token
                    }
                    # 获取认证扩展卡片
                    _extended_card = await resolver.get_agent_card(
                        relative_card_path=EXTENDED_AGENT_CARD_PATH,  # 扩展卡片路径
                        http_kwargs={'headers': auth_headers_dict},  # 传入认证头
                    )
                    logger.info(
                        'Successfully fetched authenticated extended agent card:'
                    )
                    logger.info(
                        _extended_card.model_dump_json(
                            indent=2, exclude_none=True
                        )
                    )
                    final_agent_card_to_use = (
                        _extended_card  
                    )
                    logger.info(
                        '\nUsing AUTHENTICATED EXTENDED agent card for client initialization.'
                    )
                except Exception as e_extended:
                    logger.warning(
                        f'Failed to fetch extended agent card: {e_extended}. Will proceed with public card.',
                        exc_info=True,
                    )
            elif (
                _public_card
            ):  
                logger.info(
                    '\nPublic card does not indicate support for an extended card. Using public card.'
                )

        except Exception as e:
            logger.error(
                f'Critical error fetching public agent card: {e}', exc_info=True
            )
            raise RuntimeError(
                'Failed to fetch the public agent card. Cannot continue.'
            ) from e

        # 初始化A2A客户端，使用获取到的卡片(公共或扩展)
        client = A2AClient(
            httpx_client=httpx_client,  # 传入HTTP客户端
            agent_card=final_agent_card_to_use  # 使用最终确定的代理卡片
        )
        logger.info('A2AClient initialized.')  # 记录客户端初始化完成

        # 构造发送消息的payload
        send_message_payload: dict[str, Any] = {
            'message': {
                'role': 'user',  # 消息角色为用户
                'parts': [  # 消息内容部分
                    {'kind': 'text', 'text': 'hello?'}  # 文本消息
                ],
                'messageId': uuid4().hex,  # 生成唯一消息ID
            },
        }
        request = SendMessageRequest(
            id=str(uuid4()), params=MessageSendParams(**send_message_payload)
        )

        response = await client.send_message(request)
        print(response.model_dump(mode='json', exclude_none=True))
        
        # 创建流式消息请求
        streaming_request = SendStreamingMessageRequest(
            id=str(uuid4()),  # 生成请求ID
            params=MessageSendParams(**send_message_payload)  # 使用相同payload
        )

        # 发送流式请求并获取响应流
        stream_response = client.send_message_streaming(streaming_request)

        # 异步处理流式响应
        async for chunk in stream_response:
            print("====stream output====")  # 分隔符
            print(chunk.model_dump(mode='json', exclude_none=True))  # 打印JSON格式响应
      

if __name__ == '__main__':
    import asyncio
    asyncio.run(main())
