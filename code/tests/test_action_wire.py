import json
from src.memory.agent.reasoner import AGENT_ACTION_RESPONSE_SCHEMA, OpenAICompatibleAgentReasoner
from src.memory.llm.llm_client import OpenAILLMClient


def test_tool_object_transport_still_validates_schema(monkeypatch):
    client = OpenAILLMClient(api_key="offline")
    action = {"action_kind": "TOOL_CALL", "content": None,
              "tool_name": "calculator", "tool_arguments": {"expression": "5 + 8"}}
    def reply(request):
        return json.dumps({"choices": [{"message": {"content": json.dumps(action)},
                                        "finish_reason": "stop"}]}).encode()
    monkeypatch.setattr(client, "_read_response_with_deadline", reply)
    wire = client.generate_json("system", "question",
                                response_schema=AGENT_ACTION_RESPONSE_SCHEMA, schema_name="agent_action")
    assert isinstance(wire["tool_arguments"], str)
    assert OpenAICompatibleAgentReasoner._parse_and_validate_action(wire).tool_arguments == action["tool_arguments"]
