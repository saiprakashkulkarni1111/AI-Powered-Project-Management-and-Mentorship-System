from datetime import datetime, timezone


TOKEN_FIELDS = ("prompt_tokens", "output_tokens", "total_tokens")


def empty_token_usage():
    return {
        "prompt_tokens": 0,
        "output_tokens": 0,
        "total_tokens": 0,
        "calls_count": 0,
        "last_model": None,
        "last_updated_at": None,
    }


def _token_count(value):
    return value if type(value) is int and value >= 0 else 0


def usage_entry_from_response(response, model, agent_name):
    metadata = getattr(response, "usage_metadata", None)
    return {
        "agent_name": agent_name,
        "prompt_tokens": _token_count(
            getattr(metadata, "prompt_token_count", None)
        ),
        "output_tokens": _token_count(
            getattr(metadata, "candidates_token_count", None)
        ),
        "total_tokens": _token_count(
            getattr(metadata, "total_token_count", None)
        ),
        "last_model": model,
    }


def aggregate_token_usage(entries):
    usage = empty_token_usage()
    for entry in entries:
        for field in TOKEN_FIELDS:
            usage[field] += _token_count(entry.get(field))
        usage["calls_count"] += 1
        usage["last_model"] = entry.get("last_model") or usage["last_model"]
        usage["last_updated_at"] = entry.get("created_at") or usage["last_updated_at"]
    return usage


class AgentResult(dict):
    def __init__(self, data, usage_entries=()):
        super().__init__(data)
        self.usage_entries = [dict(entry) for entry in usage_entries]
        self.usage = aggregate_token_usage(self.usage_entries)


class AgentTextResult(str):
    def __new__(cls, text, usage_entry):
        result = super().__new__(cls, text)
        result.usage_entry = dict(usage_entry)
        return result


def record_token_usage(db, project_id, usage_entry):
    now = datetime.now(timezone.utc)
    prompt_tokens = _token_count(usage_entry.get("prompt_tokens"))
    output_tokens = _token_count(usage_entry.get("output_tokens"))
    total_tokens = _token_count(usage_entry.get("total_tokens"))
    model = usage_entry.get("last_model")
    agent_name = usage_entry.get("agent_name", "project_agent")

    result = db.projects.update_one(
        {"_id": project_id},
        {
            "$inc": {
                "token_usage.prompt_tokens": prompt_tokens,
                "token_usage.output_tokens": output_tokens,
                "token_usage.total_tokens": total_tokens,
                "token_usage.calls_count": 1,
            },
            "$set": {
                "token_usage.last_model": model,
                "token_usage.last_updated_at": now,
            },
        },
    )
    if result.matched_count != 1:
        raise RuntimeError("Could not record token usage for the project.")

    db.token_usage_logs.insert_one(
        {
            "project_id": project_id,
            "agent_name": agent_name,
            "prompt_tokens": prompt_tokens,
            "output_tokens": output_tokens,
            "total_tokens": total_tokens,
            "created_at": now,
        }
    )
    updated_project = db.projects.find_one({"_id": project_id})
    return (updated_project or {}).get("token_usage", empty_token_usage())


def record_token_usage_entries(db, project_id, entries):
    entries = list(entries or [])
    if not entries:
        updated_project = db.projects.find_one({"_id": project_id})
        return (updated_project or {}).get("token_usage", empty_token_usage())

    now = datetime.now(timezone.utc)
    total_prompt = 0
    total_output = 0
    total_all = 0
    last_model = None
    logs = []
    for entry in entries:
        prompt_tokens = _token_count(entry.get("prompt_tokens"))
        output_tokens = _token_count(entry.get("output_tokens"))
        total_tokens = _token_count(entry.get("total_tokens"))
        total_prompt += prompt_tokens
        total_output += output_tokens
        total_all += total_tokens
        if entry.get("last_model"):
            last_model = entry["last_model"]
        logs.append(
            {
                "project_id": project_id,
                "agent_name": entry.get("agent_name", "project_agent"),
                "prompt_tokens": prompt_tokens,
                "output_tokens": output_tokens,
                "total_tokens": total_tokens,
                "created_at": now,
            }
        )

    from pymongo import ReturnDocument

    updated_project = db.projects.find_one_and_update(
        {"_id": project_id},
        {
            "$inc": {
                "token_usage.prompt_tokens": total_prompt,
                "token_usage.output_tokens": total_output,
                "token_usage.total_tokens": total_all,
                "token_usage.calls_count": len(entries),
            },
            "$set": {
                "token_usage.last_model": last_model,
                "token_usage.last_updated_at": now,
            },
        },
        return_document=ReturnDocument.AFTER,
    )
    if updated_project is None:
        raise RuntimeError("Could not record token usage for the project.")

    db.token_usage_logs.insert_many(logs)
    return updated_project.get("token_usage", empty_token_usage())
