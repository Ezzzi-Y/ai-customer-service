from importlib.resources import files


def load_prompt(name: str) -> str:
    prompt_path = files("app.agents.prompts").joinpath(f"{name}.md")
    return prompt_path.read_text(encoding="utf-8")
