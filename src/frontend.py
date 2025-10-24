import json
import pathlib
import sqlite3
import time

import gradio as gr
import openai

from transformers import AutoTokenizer

import backend

DB_CONN = pathlib.Path(__file__).parent.parent / "database.db"

settings = {}


def generate_response(user_prompt: str, chat_history: list):
    if settings.get("db_file"):
        DB_CONN = settings.get("db_file")
    connection = sqlite3.connect(DB_CONN, check_same_thread=False)

    if settings.get("llm_instruct_base_url"):
        instruct_base_url = settings.get("llm_instruct_base_url")
    else:
        instruct_base_url = f"http://{settings.get('llm_instruct_host')}:{settings.get('llm_instruct_port')}"

    instruct_llm_client = openai.OpenAI(
        api_key=settings.get("llm_instruct_api_key"),
        base_url=instruct_base_url,
        default_headers=backend.DEFAULT_HEADERS,
    )
    instruct_tokenizer = AutoTokenizer.from_pretrained(settings.get("llm_code_tokenizer"))

    if settings.get("llm_code_base_url"):
        code_base_url = settings.get("llm_code_base_url")
    else:
        code_base_url = f"http://{settings.get('llm_code_host')}:{settings.get('llm_code_port')}"

    code_llm_client = openai.OpenAI(
        api_key=settings.get("llm_code_api_key"),
        base_url=code_base_url,
        default_headers=backend.DEFAULT_HEADERS,
    )
    code_tokenizer = AutoTokenizer.from_pretrained(settings.get("llm_code_tokenizer"))

    user_message = gr.ChatMessage(
        content=user_prompt,
        role="user",
    )
    new_history = chat_history + [user_message]
    yield "", new_history, ""

    sql_message = gr.ChatMessage(
        content="",
        metadata={
            "status": "pending",
            "title": "_Generating SQL..._",
        },
    )
    yield "", new_history + [sql_message], ""

    start_time = time.time()
    generated_sql_statement = backend.generate_and_validate_sql(connection, user_prompt,
                                                                llm_client=code_llm_client,
                                                                tokenizer=code_tokenizer)
    end_time = time.time()

    sql_message.content = f"```sql\n{generated_sql_statement}\n```"
    sql_message.metadata["status"] = "done"
    sql_message.metadata["title"] = "Used SQL Statement"
    sql_message.metadata["duration"] = end_time - start_time
    new_history.append(sql_message)
    yield "", new_history, ""

    data = backend.get_data(connection, generated_sql_statement)
    yield "", new_history, json.dumps(data, indent=4)

    final_message = gr.ChatMessage(
        content="",
        metadata={"status": "pending"}
    )
    yield "", new_history + [final_message], json.dumps(data, indent=4)

    result = ""
    for chunk in backend.call_instruct_model(user_prompt, data, llm_client=instruct_llm_client, tokenizer=instruct_tokenizer):
        result += chunk
        final_message.content = result.strip()

        if len(chat_history) >= 6:
            chat_history.pop(0)

        yield "", new_history + [final_message], json.dumps(data, indent=4)

    final_message.metadata["status"] = "done"

    return "", new_history + [final_message], json.dumps(data, indent=4)


def main(host: str, port: int):
    with gr.Blocks() as demo:
        gr.Markdown("# Chat with Structured Data")

        chatbot = gr.Chatbot(label="Chatbot", elem_id="chatbot", height=400, type="messages", group_consecutive_messages=False)
        context_box = gr.Textbox(lines=8, interactive=False, label="Data from SQL database")
        query_input = gr.Textbox(show_label=False, placeholder="Enter your query here...", container=False)
        submit_button = gr.Button("Submit")

        submit_button.click(
            fn=generate_response,
            inputs=[query_input, chatbot],
            outputs=[query_input, chatbot, context_box]
        )

    demo.launch(server_name=host, server_port=port)


if __name__ == "__main__":
    parser = backend.get_parser()
    args = parser.parse_args()
    settings = vars(args)

    main(settings.get("host", "0.0.0.0"), settings.get("port", 7860))
