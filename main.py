from __future__ import annotations

from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.messages.content import create_file_block, create_text_block
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field
from uipath.platform import UiPath
from uipath.platform.attachments import Attachment
from uipath_langchain.agent.multimodal.types import MAX_FILE_SIZE_BYTES
from uipath_langchain.agent.multimodal.utils import download_file_base64
from uipath_langchain.chat.chat_model_factory import get_chat_model

SYSTEM_PROMPT = """
You are a precise CSV-to-JSON extraction engine.

Read the attached CSV file and extract all tabular data into the requested JSON schema.
You MUST output complete, valid JSON. Do not stop mid-generation.

Rules:
- Preserve every data row and every column you can recover from the CSV.
- Use one object per row in `records`.
- Normalize column names into clear JSON keys.
- If the CSV has missing, blank, or duplicate headers, create stable keys such as `column_1` and explain the normalization in `notes`.
- Preserve identifiers, codes, and values with leading zeroes as strings.
- Use `null` for blank cells when appropriate.
- Keep `notes` short and only use them for important structure assumptions.

IMPORTANT: Output the complete JSON structure immediately. Do not use extended reasoning - proceed directly to extraction.
""".strip()

USER_PROMPT = """
Extract the attached CSV into the structured JSON schema.

Return:
- `source_file_name`: the input file name
- `columns`: the normalized columns used in `records`
- `records`: all extracted rows
- `notes`: only the assumptions needed to understand the extraction
""".strip()

# Required alias for job attachment detection at runtime.
__Job_attachment = Attachment

_uipath: UiPath | None = None
_llm: BaseChatModel | None = None


class AgentInput(BaseModel):
    csv_file: Attachment


class OutputColumn(BaseModel):
    key: str = Field(description="Normalized JSON key used in each output record.")
    source_header: str | None = Field(
        default=None,
        description="Original CSV header text when a header row exists.",
    )
    inferred_type: str | None = Field(
        default=None,
        description=(
            "Best-effort type such as string, integer, number, boolean, date, "
            "datetime, or null."
        ),
    )
    description: str | None = Field(
        default=None,
        description="Short description of what the column appears to represent.",
    )


class CsvExtractionPayload(BaseModel):
    source_file_name: str | None = Field(
        default=None,
        description="Name of the CSV file that was processed.",
    )
    columns: list[OutputColumn] = Field(
        default_factory=list,
        description="Column definitions for the extracted table.",
    )
    records: list[dict[str, str]] = Field(
        default_factory=list,
        description="All extracted CSV rows represented as JSON objects.",
    )
    notes: list[str] = Field(
        default_factory=list,
        description="Important assumptions or cleanup notes needed for the output.",
    )


class AgentOutput(BaseModel):
    source_file_name: str
    row_count: int
    columns: list[OutputColumn] = Field(default_factory=list)
    records: list[dict[str, str]] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


def get_uipath_client() -> UiPath:
    global _uipath

    if _uipath is None:
        _uipath = UiPath()
    return _uipath


def get_llm() -> BaseChatModel:
    global _llm

    if _llm is None:
        _llm = get_chat_model(
            model="gemini-2.5-pro",
            temperature=0.0,
            max_tokens=64000,
            agenthub_config="agentsruntime",
        )
    return _llm


async def build_csv_file_block(csv_file: Attachment) -> dict[str, Any]:
    blob_access = await get_uipath_client().attachments.get_blob_file_access_uri_async(
        key=csv_file.id
    )
    base64_csv = await download_file_base64(
        blob_access.uri,
        max_size=MAX_FILE_SIZE_BYTES,
    )
    return create_file_block(
        base64=base64_csv,
        mime_type=csv_file.mime_type,
        filename=blob_access.name,
    )


def derive_columns(records: list[dict[str, str]]) -> list[OutputColumn]:
    ordered_keys: list[str] = []

    for record in records:
        for key in record:
            if key not in ordered_keys:
                ordered_keys.append(key)

    return [OutputColumn(key=key) for key in ordered_keys]


async def extract_csv(state: AgentInput) -> AgentOutput:
    llm = get_llm().with_structured_output(CsvExtractionPayload)
    csv_block = await build_csv_file_block(state.csv_file)

    payload = await llm.ainvoke(
        [
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(
                content_blocks=[
                    create_text_block(USER_PROMPT),
                    csv_block,
                ]
            ),
        ]
    )
    extraction = CsvExtractionPayload.model_validate(payload)
    columns = extraction.columns or derive_columns(extraction.records)

    return AgentOutput(
        source_file_name=extraction.source_file_name or state.csv_file.full_name,
        row_count=len(extraction.records),
        columns=columns,
        records=extraction.records,
        notes=extraction.notes,
    )


builder = StateGraph(AgentInput, output=AgentOutput)
builder.add_node("extract_csv", extract_csv)
builder.add_edge(START, "extract_csv")
builder.add_edge("extract_csv", END)

compiled_graph = builder.compile(name="sheet_extract_agent")
graph = compiled_graph


# async def main(input_data: AgentInput) -> AgentOutput:
#     result = await compiled_graph.ainvoke(input_data)
#     return AgentOutput.model_validate(result)
