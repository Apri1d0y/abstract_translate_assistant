# 长文本翻译/摘要翻译助手
## 写在前面💡
本项目纯为学习练手demo小项目，不具备实用价值，如遇大佬点开当一乐子就行！😜
## 介绍🎯
调用openai的API、采用function_calling实现的一个`长文本摘要/翻译助手`demo小项目。😄
- 翻译功能调用的百度翻译的api。
- 摘要提取功能采用的`sumy`库的 TextRank 算法。
## 目录结构📋
```bash
abstract_and_translate
  |---->.env    # LLM以及百度翻译api_key和base_url配置
  |---->config_data.py  # 翻译配置以及模型id选择和响应超时时长
  |---->app_qa.py  # UI界面
  |---->tools.py  # 工具实现
  |---->abstract_translate.py   # 主逻辑实现
  |---->requirements.txt  # 依赖包
  |---->README.md   # 项目介绍
```
## 启动🚀
### 安装依赖包
首先将requirements.txt文件中的包安装完成。
### 文件配置
- 在.env文件中配置大语言模型和百度翻译的api_key以及base_url。
- 在config_data文件中配置模型id、超时时长、百度翻译的appid以及密钥。
### 运行启动命令
进入到app_qa.py同级目录下，执行命令:
```bash
streamlit run app_qa.py
```
## 运行截图🖼️
![img.png](img/img.png)
![img_1.png](img/img_1.png)

## Todo🚩
- 目前agent只有短期记忆无长期记忆
- 没有做RAG知识库以及检索方面的功能
- 为了方便使用streamlit做ui界面，有待改进