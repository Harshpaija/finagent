from typing import TypedDict


class AgentState(TypedDict, total=False):
    # request
    query: str
    conversation_id: str
    user_id: str
    document_ids: list[str] | None
    history: list[dict]
    history_summary: str | None

    # supervisor output
    route: str
    plan: dict
    resolved_query: str
    sub_queries: list[str]

    # agent outputs
    retrieved_documents: list[dict]
    calculations: list[dict]
    external_sources: list[dict]
    evidence: list[dict]

    # generation / verification
    draft_answer: str
    verification_result: dict
    iteration: int
    final_answer: str
