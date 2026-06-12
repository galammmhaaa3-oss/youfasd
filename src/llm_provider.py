import os
from groq import Groq

_selected_model: str | None = "llama3-70b-8192"


def _client() -> Groq:
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        try:
            from config import ROOT_DIR
            import json
            config_path = os.path.join(ROOT_DIR, "config.json")
            if os.path.exists(config_path):
                with open(config_path, "r") as file:
                    api_key = json.load(file).get("groq_api_key", "")
        except Exception:
            pass
    return Groq(api_key=api_key or "NO_KEY")


def list_models() -> list[str]:
    """
    Lists common models available on Groq.

    Returns:
        models (list[str]): Sorted list of model names.
    """
    return [
        "llama3-70b-8192",
        "llama3-8b-8192",
        "mixtral-8x7b-32768",
        "gemma2-9b-it"
    ]


def select_model(model: str) -> None:
    """
    Sets the model to use for all subsequent generate_text calls.

    Args:
        model (str): A Groq model name.
    """
    global _selected_model
    _selected_model = model


def get_active_model() -> str | None:
    """
    Returns the currently selected model, or None if none has been selected.
    """
    return _selected_model


def generate_text(prompt: str, model_name: str = None) -> str:
    """
    Generates text using the Groq API.

    Args:
        prompt (str): User prompt
        model_name (str): Optional model name override

    Returns:
        response (str): Generated text
    """
    model = model_name or _selected_model or "llama3-70b-8192"
    client = _client()
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
    )
    return response.choices[0].message.content.strip()

