"""One bounded agent loop. Role contracts live in roles.py; workflow order in lab.py."""
import json

from roles import ROLES, result_errors, system_prompt


def run_agent(harness, role, task, context=None, steps=4):
    spec = ROLES[role]
    harness.stage(*spec.stage)
    context = harness.prepare_context(role, context)
    schema = json.dumps(spec.schema)
    messages = [
        {'role': 'system', 'content': system_prompt(role)},
        {'role': 'user', 'content': json.dumps({'task': task, 'request': harness.request, 'context': context})},
    ]
    for step in range(steps):
        if step == steps - 1:
            messages.append({'role': 'user', 'content': 'Final step: finish now, reporting evidence gaps if necessary.'})
        try:
            reply = harness.model(role, messages)
        except json.JSONDecodeError:
            messages.append({'role': 'user', 'content': 'Return exactly ONE valid JSON action object. Finish schema: ' + schema})
            continue
        if 'action' not in reply:
            candidate = reply.get('result', reply)
            if isinstance(candidate, dict) and all(key in candidate for key in spec.required):
                harness.log(role, 'normalized_finish_envelope', {'fields': list(candidate)})
                reply = {'action': 'finish', 'result': candidate}
        action = reply.get('action')
        if action == 'finish':
            result = reply.get('result')
            errors = result_errors(role, result) if isinstance(result, dict) else ['Result must be an object']
            if not errors:
                return result
            harness.log(role, 'contract_rejected', {'errors': errors})
            messages.extend([
                {'role': 'assistant', 'content': json.dumps(reply)},
                {'role': 'user', 'content': 'Invalid result for your role: ' + '; '.join(errors) + '. Finish schema: ' + schema},
            ])
            continue
        if action not in spec.tools:
            harness.log(role, 'action_rejected', {'action': action})
            messages.extend([
                {'role': 'assistant', 'content': json.dumps(reply)},
                {'role': 'user', 'content': 'Action not permitted for your role. Allowed tools: ' + ', '.join(spec.tools) + '. Finish schema: ' + schema},
            ])
            continue
        result = harness.tool(role, reply)
        messages.extend([
            {'role': 'assistant', 'content': json.dumps(reply)},
            {'role': 'user', 'content': 'Tool result data: ' + json.dumps(result)},
        ])
    raise RuntimeError(role + ' did not finish within its step budget.')
