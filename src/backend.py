import argparse
import json
import pathlib
import sqlite3
import sys

from typing import Any

import fastapi
import sqlglot
import uvicorn

from openai import OpenAI
from transformers import AutoTokenizer

DB_CONN = pathlib.Path(__file__).parent.parent / "database.db"
DEFAULT_HEADERS = {
    "Content-Type": "application/json",
}

app = fastapi.FastAPI()
settings = {}


def get_parser() -> argparse.ArgumentParser:
    _parser = argparse.ArgumentParser()
    _parser.add_argument(
        "--host",
        type=str,
        default="0.0.0.0",
        help="Host IP of the application service",
    )
    _parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Port of the application service",
    )
    _parser.add_argument(
        "--llm-instruct-host",
        type=str,
        default="localhost",
        help="Host of remote instruct LLM instance",
    )
    _parser.add_argument(
        "--llm-instruct-port",
        type=int,
        default=8080,
        help="Port of remote instruct LLM instance",
    )
    _parser.add_argument(
        "--llm-instruct-api-key",
        type=str,
        default=None,
        help="API key for remote instruct LLM calls",
    )
    _parser.add_argument(
        "--llm-instruct-tokenizer",
        type=str,
        default="ibm-granite/granite-3.2-8B-instruct",
        help="Tokenizer used for instruct LLM",
    )
    _parser.add_argument(
        "--llm-code-host",
        type=str,
        default="localhost",
        help="Host of remote code LLM instance",
    )
    _parser.add_argument(
        "--llm-code-port",
        type=int,
        default=8081,
        help="Port of remote code LLM instance",
    )
    _parser.add_argument(
        "--llm-code-api-key",
        type=str,
        default=None,
        help="API key for remote code LLM calls",
    )
    _parser.add_argument(
        "--llm-code-tokenizer",
        type=str,
        default="ibm-granite/granite-3.2-8B-instruct",
        help="Tokenizer used for code LLM",
    )
    _parser.add_argument(
        "--db-file",
        type=str,
        default=None,
        help="DB file",
    )

    return _parser


def _get_table_schemas(connection) -> dict[str, list[dict[str, str]]]:
    result = {}
    for (table_name,) in connection.execute(
        """
        select NAME from SQLITE_MASTER where TYPE='table' order by NAME;
        """
    ):
        column_definitions = []

        for (
            column_id, column_name, column_type,
            column_not_null, column_default, column_pk,
        ) in connection.execute("pragma table_info('{}');".format(table_name)):
            column_definitions.append({
                "id": column_id,
                "name": column_name,
                "type": column_type,
                "not null": column_not_null,
                "default value": column_default,
                "primary key column": column_pk,
            })

        result[table_name] = column_definitions

    return result


def _generate_sql(schema: str, user_prompt: str, llm_client: OpenAI = None, tokenizer: Any = None) -> str:
    if not llm_client:
        if settings.get("llm_code_base_url"):
            base_url = settings.get("llm_code_base_url")
        else:
            base_url = f"http://{settings.get('llm_code_host'):{settings.get('llm_code_port')}}"

        llm_client = OpenAI(
            api_key=settings.get("llm_code_api_key"),
            base_url=base_url,
            default_headers=DEFAULT_HEADERS,
        )

    if not tokenizer:
        tokenizer = AutoTokenizer.from_pretrained(settings.get("llm_code_tokenizer"))

    conversation = [
        {
            "role": "system",
            "content": (
                "You are an AI assistant tasked with generating SQL queries. "
                "Return only clean SQL code; do not include additional "
                "commentary or markdown formatting. "
                #"Generate SQL statements based on the provided database schema. "
                "Do not include tables or fields that do not exist in the schema."
                #"The generated SQL statement must include SELECT and FROM."
            ),
        },
        {
            "role": "system",
            "content": (
                "Here is the json object including multiple tables with their "
                "respective schemas."
                f"\n\n{schema}"
            ),
        },
        {
            "role": "user",
            "content": user_prompt,
        },
    ]

    instructions = tokenizer.apply_chat_template(
        conversation=conversation,
        tokenize=False,
        add_generation_prompt=True,
    )

    response = llm_client.completions.create(
        prompt=instructions,
        model=llm_client.models.list().data[0].id,
        max_tokens=1000,
        stop=[";", "\n", "<|"],
    )

    return response.content


def generate_and_validate_sql(connection, user_prompt: str, n_tries: int = 3, llm_client: OpenAI = None, tokenizer: Any = None) -> str:
    attempt = 0
    result = None
    schema = _get_table_schemas(connection)
    schema_str = json.dumps(schema)

    while attempt < n_tries:
        try:
            result = _generate_sql(schema_str, user_prompt, llm_client=llm_client, tokenizer=tokenizer)
            sqlglot.parse_one(result)
            break
        except (sqlglot.errors.ParseError, sqlglot.errors.TokenError) as e:
            result = None
            print(f"A ParseError occurred in the {attempt} attempt: {e.errors}")

        attempt += 1

    if not result:
        print(f"No successful SQL generation in {n_tries}. Abort.")
        sys.exit(1)  # TODO: Proper return or Exception

    return sqlglot.transpile(result, write="sqlite", identity=True)[0]


def get_data(connection, sql_statement: str) -> list:
    cursor = connection.cursor()
    cursor.execute(sql_statement)
    column_names = [description[0] for description in cursor.description]
    records = cursor.fetchall()

    return [dict(zip(column_names, record)) for record in records]


def call_instruct_model(user_prompt: str, data: Any, llm_client: OpenAI = None, tokenizer: Any = None):
    if not llm_client:
        if settings.get("llm_instruct_base_url"):
            base_url = settings.get("llm_instruct_base_url")
        else:
            base_url = f"http://{settings.get('llm_instruct_host'):{settings.get('llm_instruct_port')}}"

        llm_client = OpenAI(
            api_key=settings.get("llm_instruct_api_key"),
            base_url=base_url,
            default_headers=DEFAULT_HEADERS,
        )

    if not tokenizer:
        tokenizer = AutoTokenizer.from_pretrained(settings.get("llm_instruct_tokenizer"))

    conversation = [
        {
            "role": "system",
            "content": (
                "You are an AI assistant answering questions based on "
                "structured data provided to you. "
                "You do not need more information than provided to you. "
                "Return short, conversational answers. "
                "If you cannot answer the question, state that you do not know."
            ),
        },
        {
            "role": "system",
            "content": (
                "Here is the SQL data provided to you: "
                f"\n\n{data}"
            ),
        },
        {
            "role": "user",
            "content": user_prompt,
        },
    ]

    instructions = tokenizer.apply_chat_template(
        conversation=conversation,
        tokenize=False,
        add_generation_prompt=True,
    )

    stream = llm_client.completions.create(
        prompt=instructions,
        model=llm_client.models.list().data[0].id,
        max_tokens=1000,
        stream=True,
    )

    for chunk in stream:
        yield chunk.content


def generate_result_stream(user_prompt: str):
    if settings.get("db_file"):
        DB_CONN = settings.get("db_file")
    connection = sqlite3.connect(DB_CONN, check_same_thread=False)
    generated_sql_statement = generate_and_validate_sql(connection, user_prompt)
    data = get_data(connection, generated_sql_statement)
    return call_instruct_model(user_prompt, data)


@app.post("/stream")
async def stream(prompt: str) -> fastapi.responses.StreamingResponse:
    return fastapi.responses.StreamingResponse(generate_result_stream(prompt), media_type="text/plain")


if __name__ == "backend":
    parser = get_parser()
    args = parser.parse_args()
    settings = vars(args)

if __name__ == "__main__":
    parser = get_parser()
    args = parser.parse_args()
    settings = vars(args)

    uvicorn.run("backend:app", host=settings.get("host"), port=int(settings.get("port")))
