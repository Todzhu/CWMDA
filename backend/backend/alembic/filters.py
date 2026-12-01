from typing import Any

# Keep retired feature data out of automatic DROP TABLE proposals.
RETIRED_TABLES = frozenset({
    'bio_analysis_run',
    'bio_analysis_step',
    'bio_agent_audit_log',
    'bio_agent_artifact',
    'bio_agent_message',
    'bio_tool_call',
    'bio_agent_project',
    'bio_agent_thread',
})


def include_object(
    obj: Any,
    name: str | None,
    type_: str,
    reflected: bool,  # noqa: FBT001
    compare_to: Any,
) -> bool:
    return not (type_ == 'table' and reflected and compare_to is None and name in RETIRED_TABLES)
