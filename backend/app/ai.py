"""AI providers: encrypted keys and one chat() for Anthropic, OpenAI(-compatible) and Gemini.
The agent speaks a small JSON protocol over plain chat, so every provider works the same way."""
import json, re
import httpx
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select
from sqlalchemy.orm import Session
from . import config
from .models import AiProvider

KINDS = ('anthropic', 'openai', 'openai_compatible', 'gemini')


class AiError(Exception):
    pass


def _fernet() -> Fernet:
    return Fernet(config.env('SECRET_KEY').encode())


def encrypt(key: str) -> str:
    return _fernet().encrypt(key.encode()).decode()


def decrypt(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken as e:
        raise AiError('stored key cannot be decrypted (SECRET_KEY changed?)') from e


def default_provider(s: Session) -> AiProvider | None:
    return s.scalars(select(AiProvider).order_by(AiProvider.is_default.desc(), AiProvider.id)).first()


def chat(p: AiProvider, system: str, messages: list[dict], max_tokens: int = 1500, timeout: float = 60) -> str:
    """messages: [{'role': 'user'|'assistant', 'content': str}]. Returns the reply text. Never logs keys."""
    key = decrypt(p.key_encrypted)
    try:
        if p.kind == 'anthropic':
            r = httpx.post((p.base_url or 'https://api.anthropic.com') + '/v1/messages', timeout=timeout,
                           headers={'x-api-key': key, 'anthropic-version': '2023-06-01'},
                           json={'model': p.model, 'max_tokens': max_tokens, 'system': system, 'messages': messages})
            r.raise_for_status()
            return ''.join(b.get('text', '') for b in r.json()['content'])
        if p.kind in ('openai', 'openai_compatible'):
            r = httpx.post((p.base_url or 'https://api.openai.com/v1').rstrip('/') + '/chat/completions', timeout=timeout,
                           headers={'Authorization': f'Bearer {key}'},
                           json={'model': p.model, 'max_tokens': max_tokens, 'messages': [{'role': 'system', 'content': system}, *messages]})
            r.raise_for_status()
            return r.json()['choices'][0]['message']['content'] or ''
        if p.kind == 'gemini':
            r = httpx.post(f'https://generativelanguage.googleapis.com/v1beta/models/{p.model}:generateContent', timeout=timeout,
                           headers={'x-goog-api-key': key},
                           json={'systemInstruction': {'parts': [{'text': system}]}, 'generationConfig': {'maxOutputTokens': max_tokens},
                                 'contents': [{'role': 'model' if m['role'] == 'assistant' else 'user', 'parts': [{'text': m['content']}]} for m in messages]})
            r.raise_for_status()
            return ''.join(x.get('text', '') for x in r.json()['candidates'][0]['content']['parts'])
    except httpx.HTTPStatusError as e:
        raise AiError(f'the provider answered HTTP {e.response.status_code}') from None
    except (httpx.HTTPError, KeyError, IndexError, ValueError):
        raise AiError('could not reach the provider or read its answer') from None
    raise AiError('unknown provider kind')


def first_json(text: str) -> dict | None:
    """The first JSON object in a model reply (models often wrap it in prose or code fences)."""
    dec = json.JSONDecoder()
    for m in re.finditer(r'\{', text):
        try:
            obj, _ = dec.raw_decode(text[m.start():])
            if isinstance(obj, dict):
                return obj
        except ValueError:
            continue
    return None
