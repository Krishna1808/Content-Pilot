import os
import logging

logger = logging.getLogger("ContentPilot.TemplateManager")


def load_template(agent_name: str, template_type: str, **kwargs) -> str:
    """
    Load an agent prompt from templates/<agent_name>/<template_type>.txt.
    Prompt content lives outside Python so it can be tuned without code edits.
    """
    file_path = os.path.join("templates", agent_name, f"{template_type}.txt")

    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Prompt template not found: {file_path}")

    with open(file_path, "r", encoding="utf-8") as f:
        template_content = f.read()

    if kwargs:
        return template_content.format(**kwargs)
    return template_content
