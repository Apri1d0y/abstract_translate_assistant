import streamlit as st
from abstract_translate import AbstractTranslateService

st.title("长文本摘要/翻译助手")
st.divider()

if "service" not in st.session_state:
    st.session_state["service"] = AbstractTranslateService()

if "messages" not in st.session_state:
    st.session_state["messages"] = [
        {"role": "assistant", "content": "你好，我是智能文本摘要提取/翻译助手，请问有什么能帮到你的？"}
    ]

for message in st.session_state["messages"]:
    st.chat_message(message["role"]).write(message["content"])

user_input = st.chat_input()

if user_input:
    st.chat_message("user").write(user_input)
    st.session_state["messages"].append(
        {"role": "user", "content": user_input}
    )

    ai_res_list = []

    # 流式输出
    with st.spinner("AI思考中..."):
        res_stream = st.session_state['service'].stream(user_input)


        def capture(generator, text_list: list):
            for chunk in generator:
                text_list.append(chunk)
                yield chunk


        st.chat_message("assistant").write_stream(capture(res_stream, ai_res_list))
        st.session_state["messages"].append(
            {"role": "assistant", "content": "".join(ai_res_list)}
        )
