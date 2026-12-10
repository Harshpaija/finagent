"""Structured (Pydantic-validated) LLM outputs with JSON extraction and self-repair re-prompting."""
import json
import re
from typing import TypeVar

from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


def extract_json(text: str):
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    start = min([i for i in (text.find("{"), text.find("[")) if i != -1], default=-1)
    if start == -1:
        raise ValueError("No JSON found in model output")
    depth, in_str, esc = 0, False, False
    for i in range(start, len(text)):
        ch = text[i]
        if in_str:
            esc = (ch == "\\") and not esc
            if ch == '"' and not esc:
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch in "{[":
            depth += 1
        elif ch in "}]":
            depth -= 1
            if depth == 0:
                return json.loads(text[start : i + 1])
    raise ValueError("Unterminated JSON in model output")


async def structured_complete(llm, messages: list[dict], schema: type[T], retries: int = 2) -> T:
    schema_hint = json.dumps(schema.model_json_schema())
    msgs = [*messages, {"role": "system", "content": f"Respond with ONLY a JSON object matching this JSON schema:\n{schema_hint}"}]
    last_err: Exception | None = None
    for _ in range(retries + 1):
        res = await llm.complete(msgs, temperature=0.0, json_mode=True)
        try:
            return schema.model_validate(extract_json(res.text))
        except (ValueError, ValidationError) as e:
            last_err = e
            msgs = [
                *msgs,
                {"role": "assistant", "content": res.text},
                {"role": "user", "content": f"That output was invalid ({str(e)[:300]}). Return ONLY corrected JSON."},
            ]
    raise ValueError(f"Structured output failed after {retries + 1} attempts: {last_err}")
