from shauryafall.codex import CodexBrain


def test_only_the_apps_own_tools_are_allowed():
    sent = []
    brain = CodexBrain(None, {}, print, print)
    brain._rpc = lambda p, obj: sent.append(obj)
    for i, name in enumerate(("fall", "node_repl")):
        brain._answer(None, {"id": i, "method": "mcpServer/elicitation/request", "params": {"serverName": name}})
    brain._answer(None, {"id": 2, "method": "item/commandExecution/requestApproval", "params": {}})
    assert [x.get("result", {}).get("action") for x in sent] == ["accept", "decline", None]
    assert "error" in sent[2]
