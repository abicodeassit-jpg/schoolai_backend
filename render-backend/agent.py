import json
import os
from typing import Any
import httpx
from fastapi import HTTPException

ACTION_NAMES = ['navigate_page', 'get_form_schema', 'fill_form', 'reset_form', 'submit_form', 'search_records']

def action_declarations(screens: list[dict[str, Any]]) -> list[dict[str, Any]]:
    routes = ', '.join(s['route'] for s in screens)
    return [{
        'name': name,
        'description': f'Execute the registered UI action {name}. Authorized routes: {routes}',
        'parameters': {'type': 'object', 'properties': {
            'route': {'type': 'string', 'description': 'Authorized screen route.'},
            'values': {'type': 'object', 'description': 'Form field values keyed by the runtime schema.'},
            'query': {'type': 'string'},
            'confirmed': {'type': 'boolean', 'description': 'Must be true only after explicit user confirmation.'}
        }}
    } for name in ACTION_NAMES]

async def call_gemini(api_key: str, model: str, contents: list[dict[str, Any]], screens: list[dict[str, Any]]) -> dict[str, Any]:
    body = {'system_instruction': {'parts': [{'text': 'You are a UI action assistant. Use only the declared actions. Discover schemas with get_form_schema before filling. Ask for missing required fields. Never set confirmed true without explicit confirmation from the user. Do not invent routes or fields.'}]}, 'contents': contents, 'tools': [{'function_declarations': action_declarations(screens)}], 'tool_config': {'function_calling_config': {'mode': 'AUTO'}}}
    url = f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent'
    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(url, params={'key': api_key}, json=body)
    if response.is_error:
        raise HTTPException(502, 'Gemini agent request failed.')
    return response.json()

def extract_response(payload: dict[str, Any]) -> dict[str, Any]:
    candidate = (payload.get('candidates') or [{}])[0]
    parts = candidate.get('content', {}).get('parts', [])
    text = ''.join(p.get('text', '') for p in parts if p.get('text'))
    call = next((p.get('functionCall') for p in parts if p.get('functionCall')), None)
    return {'text': text, 'function_call': call}
