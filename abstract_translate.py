import json
import os
from dotenv import load_dotenv

from openai import OpenAI

import config_data as config
from tools import ToolRegistry, TranslateTool, AbstractTool

load_dotenv()


class AbstractTranslateService(object):

    def __init__(
            self,
    ):
        self.api_key = os.getenv("LLM_API_KEY")
        self.base_url = os.getenv("LLM_BASE_URL")

        if not all([self.api_key, self.base_url]):
            raise ValueError("请在.env文件中配置LLM api_key和LLM 服务器URL。")

        self.model_name = config.LLM_model_name or "kimi-k2.6"
        self.timeout = config.timeout

        self.prompt = "你是一个智能助手，能够很好的回答用户提出的问题。"  # 如果得到了最终答案，请在回答中标注`最终答案`
        self._client = self.__get_client(self.api_key, self.base_url)
        self._history = ""

        self.__tool_registry = ToolRegistry()

        self.__register_tools()

    def __get_client(self, api_key: str, base_url: str):
        return OpenAI(
            api_key=api_key,
            base_url=base_url,
            timeout=self.timeout,
        )

    def __register_tools(self):
        translate_tool = TranslateTool("translate_tool", "能够将给定的文本翻译成指定语言的文本")
        abstract_tool = AbstractTool("extract_text_abstract_tool", "能够从给定的一端文本中提取改文本的摘要信息。")
        self.__tool_registry.register_tool(translate_tool)
        self.__tool_registry.register_tool(abstract_tool)

    def invoke(self, user_input: str, **kwargs):
        messages = [
            {"role": "system", "content": self.prompt},
            {"role": "system", "content": f"这是与用户对话的历史{self._history}"},
            {"role": "user", "content": user_input}
        ]
        for message in messages:
            self._history += message.__str__()

        while True:
            response = self._client.chat.completions.create(
                model=self.model_name,
                messages=messages,
                stream=False,
                timeout=self.timeout,
                **{k: v for k, v in kwargs.items()},
                tools=self.__tool_registry.return_to_openai_schema()
            )

            assistant_message = response.choices[0].message

            if hasattr(assistant_message, "tool_calls") and assistant_message.tool_calls:
                reasoning_content = getattr(assistant_message, "reasoning_content", None)
                reasoning_content = reasoning_content if reasoning_content else ""

                messages.append(
                    {"role": "assistant", "content": None, "tool_calls": assistant_message.tool_calls,
                     "reasoning_content": reasoning_content}
                )
                self._history += {"role": "assistant", "content": None, "tool_calls": assistant_message.tool_calls,
                                  "reasoning_content": reasoning_content}.__str__()

                print("tool_call start")
                for tool_call in assistant_message.tool_calls:
                    tool_name = tool_call.function.name
                    parameters = json.loads(tool_call.function.arguments)
                    print(parameters)
                    tool_res = self.__tool_registry.tools[tool_name].execute(**parameters)
                    tool_call_id = tool_call.id

                    messages.append(
                        {"role": "tool", "tool_call_id": tool_call.id, "content": tool_res}
                    )

                    print(tool_call_id, tool_res)
                    self._history += {"role": "tool", "tool_call_id": tool_call_id, "content": tool_res}.__str__()
                print("tool_call end")
            else:
                response_text = response.choices[0].message.content
                messages.append({"role": "assistant", "content": response_text})
                self._history += {"role": "assistant", "content": response_text}.__str__()
                if response.choices[0].finish_reason == "stop":
                    return response_text

    def stream(self, user_input: str, **kwargs):

        messages = [
            {"role": "system", "content": self.prompt},
            {"role": "system", "content": f"这是与用户对话的历史{self._history}"},
            {"role": "user", "content": user_input}
        ]

        for message in messages:
            self._history += message.__str__()

        while True:
            response = self._client.chat.completions.create(
                model=self.model_name,
                messages=messages,
                stream=True,
                timeout=self.timeout,
                **{k: v for k, v in kwargs.items()},
                tools=self.__tool_registry.return_to_openai_schema()
            )

            full_res_content = ""
            tool_calls_buffer = []
            current_tool_call = None
            reasoning_content = ""

            for chunk in response:
                delta = chunk.choices[0].delta

                if delta.content:
                    full_res_content += delta.content or ""
                    yield delta.content or ""

                if delta.tool_calls:
                    for tool_call_chunk in delta.tool_calls:
                        if (not current_tool_call and tool_call_chunk.id is not None) or (
                                current_tool_call['id'] != tool_call_chunk.id and tool_call_chunk.id is not None):
                            current_tool_call = {
                                "id": tool_call_chunk.id,
                                "type": "function",
                                "function": {
                                    "name": tool_call_chunk.function.name,
                                    "arguments": ""
                                }
                            }
                            tool_calls_buffer.append(current_tool_call)
                        if tool_call_chunk.function.arguments:
                            current_tool_call["function"]["arguments"] += tool_call_chunk.function.arguments

                if chunk.choices[0].finish_reason:
                    if chunk.choices[0].finish_reason == "tool_calls":
                        print("检测到工具调用，中断流式响应")
                        break  # 中断流，准备执行工具
                    elif chunk.choices[0].finish_reason == "stop":
                        # 保存完整 assistant 消息到历史
                        messages.append({"role": "assistant", "content": full_res_content})
                        self._history += {"role": "assistant", "content": full_res_content}.__str__()
                        return  # 流式结束，无工具调用
            print(tool_calls_buffer)

            if chunk.choices[0].finish_reason == "tool_calls":
                messages.append(
                    {"role": "assistant", "content": "", "tool_calls": tool_calls_buffer,
                     "reasoning_content": reasoning_content}
                )
                self._history += {"role": "assistant", "content": "", "tool_calls": tool_calls_buffer,
                                  "reasoning_content": reasoning_content}.__str__()
                for tool_call in tool_calls_buffer:
                    tool_name = tool_call['function']['name']
                    tool_args = json.loads(tool_call['function']['arguments'])

                    tool_res = self.__tool_registry.tools[tool_name].execute(**tool_args)
                    tool_call_id = tool_call['id']

                    messages.append(
                        {"role": "tool", "tool_call_id": tool_call_id, "content": tool_res}
                    )
                    self._history += {"role": "tool", "tool_call_id": tool_call_id, "content": tool_res}.__str__()
                continue
