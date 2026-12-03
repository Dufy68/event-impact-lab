"""OpenAI-compatible transport and JSON decoding; no workflow decisions."""
import json
import os
import re
import urllib.error
import urllib.request


def complete(role, messages, *, transport, remaining, log, record_usage):
    if transport:
        response, usage = transport(role, messages)
    else:
        base = os.environ.get('LLM_BASE_URL', '').rstrip('/')
        model = os.environ.get('LLM_MODEL', '')
        if not base or not model:
            raise RuntimeError('Set LLM_BASE_URL and LLM_MODEL for live mode. Use preview without credentials.')
        if not (base.startswith('https://') or base.startswith(('http://127.0.0.1:', 'http://localhost:'))):
            raise ValueError('Use HTTPS or a loopback model endpoint.')
        body = {'model': model, 'messages': messages}
        if os.environ.get('LLM_JSON_MODE') == '1':
            body['response_format'] = {'type': 'json_object'}
        if os.environ.get('LLM_THINKING_MODE') in ('enabled', 'disabled'):
            body['thinking'] = {'type': os.environ['LLM_THINKING_MODE']}
        body[os.environ.get('LLM_TOKEN_FIELD', 'max_completion_tokens')] = int(os.environ.get('LLM_MAX_OUTPUT_TOKENS', '1800'))
        headers = {'Content-Type': 'application/json'}
        if os.environ.get('LLM_API_KEY'):
            headers['Authorization'] = 'Bearer ' + os.environ['LLM_API_KEY']
        request = urllib.request.Request(base + '/chat/completions', data=json.dumps(body).encode(), headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=min(45, max(0.1, remaining))) as response:
                raw = json.load(response)
        except urllib.error.HTTPError as error:
            raise RuntimeError('Model endpoint returned HTTP %s; inspect provider configuration.' % error.code) from None
        except (urllib.error.URLError, TimeoutError):
            raise RuntimeError('Model connection failed or timed out.') from None
        response = raw['choices'][0]['message']['content']
        usage = raw.get('usage', {})
        log(role, 'provider_response', {'model': raw.get('model'), 'finish_reason': raw['choices'][0].get('finish_reason')})
    record_usage(usage)
    if isinstance(response, str):
        response = re.sub(r'^```(?:json)?\s*|\s*```$', '', response.strip())
        try:
            response = json.loads(response)
        except json.JSONDecodeError as error:
            log(role, 'invalid_model_json', {'error': str(error), 'final_content': response[:4000]})
            raise
    if not isinstance(response, dict):
        raise ValueError('Model must return a JSON object.')
    log(role, 'model_output', response)
    return response
