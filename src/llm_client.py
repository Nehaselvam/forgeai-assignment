import json
from urllib.error import URLError
from urllib.request import Request, urlopen


OLLAMA_CHAT_URL = "http://localhost:11434/api/chat"
DEFAULT_MODEL = "llama3.2:1b"


def chat(messages, model=DEFAULT_MODEL):
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": {
            "temperature": 0.2,
            "num_predict": 600,
        },
    }

    request = Request(
        OLLAMA_CHAT_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urlopen(request, timeout=90) as response:
            result = json.loads(response.read().decode("utf-8"))
    except URLError as error:
        raise RuntimeError(
            "Could not reach Ollama. Make sure Ollama is running and the model "
            "has been downloaded."
        ) from error

    return result["message"]["content"]