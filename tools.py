import abc
import http.client
import hashlib
import urllib
import random
import json
from abc import ABC
from typing import Any

import config_data as config
from pydantic import BaseModel

from sumy.parsers.plaintext import PlaintextParser
from sumy.nlp.tokenizers import Tokenizer
from sumy.summarizers.text_rank import TextRankSummarizer


class ToolParameter(BaseModel):
    name: str
    description: str
    type: str
    required: bool
    default: Any = None


class Tool(ABC):
    def __init__(self, name: str, description: str):
        self.name = name
        self.description = description

    @abc.abstractmethod
    def execute(self, **kwargs):
        pass

    @abc.abstractmethod
    def _get_parameters(self) -> list[ToolParameter]:
        pass

    def return_to_openai_schema(self) -> dict:
        parameters = self._get_parameters()

        # 构建 properties
        properties = {}
        required = []

        for param in parameters:
            # 基础属性定义
            prop = {
                "type": param.type,
                "description": param.description
            }

            # 如果有默认值，添加到描述中（OpenAI schema 不支持 default 字段）
            if param.default is not None:
                prop["description"] = f"{param.description} (默认: {param.default})"

            # 如果是数组类型，添加 items 定义
            if param.type == "array":
                prop["items"] = {"type": "string"}  # 默认字符串数组

            properties[param.name] = prop

            # 收集必需参数
            if param.required:
                required.append(param.name)

        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required
                }
            }
        }


class TranslateTool(Tool):
    def __init__(self, name: str, description: str):
        super().__init__(name, description)
        self.__translate_appid = config.translate_appid
        self.__translate_secret_key = config.translate_secret_key

        if not all([self.__translate_appid, self.__translate_secret_key]):
            raise ValueError("未配置百度翻译APPID/密钥。")

    def execute(self, **kwargs) -> str:
        user_query = kwargs.get("user_query")
        target_language = kwargs.get("target_language")

        if not all([user_query, target_language]):
            raise ValueError("缺少参数：user_query/target_language。")

        if len(user_query) > 2000:
            raise ValueError("超出翻译字符数限制，翻译文本长度应小于2000。")

        domain = kwargs.get("domain", "it")

        return self.__translate(user_query, target_language, domain)

    def _get_parameters(self) -> list[ToolParameter]:
        param1 = ToolParameter(
            name="user_query",
            description="需要翻译的文本",
            type="string",
            required=True
        )
        param2 = ToolParameter(
            name="target_language",
            description="翻译的目标语言，必须为英文字母组合，如中文-zh、英文-en",
            type="string",
            required=True
        )
        param3 = ToolParameter(
            name="domain",
            description="翻译领域类型,必须为英文如it、academic等等,可选类型对照：\n"
                        "it-信息技术领域、academic-学术论文领域、finance-金融财经领域、machinery-机械制造领域、wiki-人文社科领域、news-新闻资讯领域、law-法律法规领域",
            type="string",
            required=False,
            default="it"
        )
        return [param1, param2, param3]

    def __translate(self, user_query: str, target_language: str, domain: str = "it") -> str:
        """
        翻译输入的文本为指定语言的文本
        :param target_language: 翻译的目标语言
        :param domain: 翻译领域类型，默认信息技术领域it
        :param user_query: 需要翻译的文本
        :return: 文本翻译的结果
        """
        appid = self.__translate_appid
        secret_keys = self.__translate_secret_key
        httpClient = None
        translate_url = '/api/trans/vip/fieldtranslate'

        fromLang = 'auto'
        toLang = target_language
        salt = random.randint(32768, 65536)
        q = user_query
        domain = domain
        sign = appid + q + str(salt) + domain + secret_keys
        sign = hashlib.md5(sign.encode()).hexdigest()
        translate_url = translate_url + '?appid=' + appid + '&q=' + urllib.parse.quote(
            q) + '&from=' + fromLang + '&to=' + toLang + '&salt=' + str(salt) + '&domain=' + domain + '&sign=' + sign

        try:
            httpClient = http.client.HTTPConnection('api.fanyi.baidu.com')
            httpClient.request('GET', translate_url)

            response = httpClient.getresponse()
            result_all = response.read().decode("utf-8")
            result = json.loads(result_all)

            httpClient.close()
            return json.dumps({"translate_result": result["trans_result"][0]["dst"]})

        except Exception as e:
            if httpClient:
                httpClient.close()
            return f"连接翻译服务端错误：{e}"


class AbstractTool(Tool):

    def __init__(self, name: str, description: str):
        super().__init__(name, description)

    def execute(self, **kwargs) -> str:
        text = kwargs.get("text")

        if not text:
            raise ValueError("缺少参数：text。")

        sentence_count = int(kwargs.get("sentence_count", "3"))
        language = kwargs.get("language", "chinese")

        return self._extract_abstract(text, sentence_count, language)

    def _get_parameters(self) -> list[ToolParameter]:
        param1 = ToolParameter(
            name="text",
            description="输入的原始文本",
            type="string",
            required=True
        )
        param2 = ToolParameter(
            name="sentence_count",
            description="摘要包含的句子数量",
            type="string",
            required=False,
            default="3"
        )
        param3 = ToolParameter(
            name="language",
            description="文本语言代码 (中文用 'chinese', 英文用 'english')",
            type="string",
            required=False,
            default="chinese"
        )
        return [param1, param2, param3]

    def _extract_abstract(self, text: str, sentence_count: int = 3, language: str = "chinese") -> str:
        """
        从文本中提取关键摘要

        参数:
            text (str): 输入的原始文本
            sentence_count (int): 摘要包含的句子数量 (默认 3 句)
            language (str): 文本语言代码 (中文用 'chinese', 英文用 'english')

        返回:
            str: 生成的摘要文本
        """
        # 解析文本并初始化分词器 (自动适配中英文)
        parser = PlaintextParser.from_string(text, Tokenizer(language))

        # 创建 TextRank 摘要器并生成摘要
        summarizer = TextRankSummarizer()
        summary = summarizer(parser.document, sentence_count)

        # 合并句子并返回结果
        return "".join(str(sentence) for sentence in summary)


class ToolRegistry(object):
    def __init__(self):
        self.tools: dict[str, Tool] = {}

    def register_tool(self, tool: Tool):
        if tool.name in self.tools:
            print(f"{tool.name}工具已存在，将被覆盖！")

        self.tools[tool.name] = tool
        print(f"{tool.name} 工具注册成功！")

    def get_tools_info(self) -> str:
        tools_info = []

        for tool_name, tool in self.tools.items():
            tools_info.append(
                f"---{tool_name}:{tool.description}---\n"
            )

        return "".join(tools_info)

    def return_to_openai_schema(self) -> list[dict]:
        tools_openai_schema = []
        for tool in self.tools.values():
            tools_openai_schema.append(tool.return_to_openai_schema())
        return tools_openai_schema
