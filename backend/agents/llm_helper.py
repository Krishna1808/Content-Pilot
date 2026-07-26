def log_spend(
    spend_log_list: list,
    agent_name: str,
    tool_name: str,
    cost: float = 0.0,
) -> list:
    """Append one cost entry to the spend tracker list and return it."""
    from datetime import datetime

    running_total = sum(item.get("cost", 0.0) for item in spend_log_list) + cost
    spend_log_list.append(
        {
            "date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "agent": agent_name,
            "tool": tool_name,
            "cost": cost,
            "running_total": running_total,
        }
    )
    return spend_log_list
