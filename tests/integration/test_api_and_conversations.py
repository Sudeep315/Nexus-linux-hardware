"""Integration tests for FastAPI routes, multi-turn conversation memory, and privacy modes."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.main import app


def test_health_capabilities_tools_and_diagnostics():
    client = TestClient(app)

    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "healthy"

    r_caps = client.get("/api/capabilities")
    assert r_caps.status_code == 200
    assert "available_tools" in r_caps.json()

    r_tools = client.get("/api/tools")
    assert r_tools.status_code == 200
    tool_names = {t["name"] for t in r_tools.json()}
    assert len(tool_names) == 13
    assert {"get_cpu_info", "get_memory_info", "get_memory_slots", "get_storage_info", "get_gpu_info"}.issubset(tool_names)

    r_diag = client.get("/api/diagnostics/report")
    assert r_diag.status_code == 200
    assert "database_stats" in r_diag.json()


def test_api_blocks_shell_injection_in_tool_execute():
    client = TestClient(app)
    resp = client.post(
        "/api/tools/execute",
        json={"tool_name": "dmidecode; rm -rf /", "arguments": {}},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "rejected"

    logs = client.get("/api/tools/logs").json()
    assert any(l["status"] == "rejected" for l in logs)


def test_multi_turn_conversation_context_and_export():
    client = TestClient(app)

    # Turn 1: Ask about RAM
    r1 = client.post("/api/chat", json={"message": "How much RAM do I have?"})
    assert r1.status_code == 200
    d1 = r1.json()
    conv_id = d1["conversation_id"]
    assert "get_memory_info" in d1["tools_invoked"]
    assert d1["data_transmitted_externally"] is False

    # Turn 2: Follow-up referring to "it" -> resolves to RAM upgrade without forgetting topic
    r2 = client.post("/api/chat", json={"conversation_id": conv_id, "message": "Can I upgrade it?"})
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["conversation_id"] == conv_id
    assert "ram" in d2["answer"].lower() or "memory" in d2["answer"].lower()

    # Turn 3: Switch to GPU
    r3 = client.post("/api/chat", json={"conversation_id": conv_id, "message": "What about the GPU?"})
    assert r3.status_code == 200
    d3 = r3.json()
    assert "get_gpu_info" in d3["tools_invoked"]

    # Turn 4: Installed vs usable RAM conceptual + real machine grounding
    r4 = client.post(
        "/api/chat",
        json={"conversation_id": conv_id, "message": "What is the difference between installed RAM and usable RAM?"},
    )
    assert r4.status_code == 200
    assert "usable" in r4.json()["answer"].lower()

    # Verify history & export
    detail = client.get(f"/api/conversations/{conv_id}")
    assert detail.status_code == 200
    assert len(detail.json()["messages"]) == 8  # 4 user + 4 assistant

    exp = client.get(f"/api/conversations/{conv_id}/export?fmt=markdown")
    assert exp.status_code == 200
    assert "NEXUS Hardware Session" in exp.json()["content"]


def test_privacy_cloud_consent_enforcement_and_ollama_tool_calling():
    client = TestClient(app)

    # Switch to cloud WITHOUT consent -> must NOT transmit externally
    client.put(
        "/api/settings/privacy",
        json={"ai_mode": "cloud", "cloud_consent_granted": False, "cloud_api_key": "sk-test-secret-123456"},
    )
    priv = client.get("/api/settings/privacy").json()
    assert priv["external_transmission_active"] is False
    assert priv["cloud_api_key_configured"] is True
    assert "sk-test" not in str(priv)  # Secret must never be exposed

    r_blocked = client.post("/api/chat", json={"message": "How much RAM do I have?"})
    assert r_blocked.status_code == 200
    assert r_blocked.json()["data_transmitted_externally"] is False
    assert any("consent" in w.lower() for w in r_blocked.json()["warnings"])

    # Now grant explicit consent and mock CloudOpenAIClient tool-calling loop
    client.put("/api/settings/privacy", json={"ai_mode": "cloud", "cloud_consent_granted": True})

    mock_cloud_responses = [
        {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": "",
                        "tool_calls": [
                            {"id": "call_1", "type": "function", "function": {"name": "get_cpu_info", "arguments": "{}"}}
                        ],
                    }
                }
            ]
        },
        {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": "Verified via get_cpu_info: CPU inspection completed cleanly.",
                    }
                }
            ]
        },
    ]

    with patch("app.agents.orchestrator.CloudOpenAIClient.chat_with_tools", new=AsyncMock(side_effect=mock_cloud_responses)):
        r_cloud = client.post("/api/chat", json={"message": "What processor do I have?"})
        assert r_cloud.status_code == 200
        body = r_cloud.json()
        assert body["data_transmitted_externally"] is True
        assert "get_cpu_info" in body["tools_invoked"]
        assert "Verified via get_cpu_info" in body["answer"]

    # Switch to local Ollama mode and verify mocked Ollama tool-calling loop
    client.put("/api/settings/privacy", json={"ai_mode": "local", "cloud_consent_granted": False})
    with (
        patch("app.agents.orchestrator.OllamaClient.check_status", new=AsyncMock(return_value=(True, ["qwen2.5:7b-instruct"]))),
        patch(
            "app.agents.orchestrator.OllamaClient.chat_with_tools",
            new=AsyncMock(
                side_effect=[
                    {"message": {"role": "assistant", "content": "", "tool_calls": [{"function": {"name": "get_os_info", "arguments": {}}}]}},
                    {"message": {"role": "assistant", "content": "Verified OS info from local Ollama tool loop."}},
                ]
            ),
        ),
    ):
        r_local = client.post("/api/chat", json={"message": "What OS am I running?"})
        assert r_local.status_code == 200
        b_loc = r_local.json()
        assert b_loc["data_transmitted_externally"] is False
        assert "get_os_info" in b_loc["tools_invoked"]
        assert b_loc["model_used"].startswith("ollama:")
