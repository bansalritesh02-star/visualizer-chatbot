from agents.ask_claude_sdk_agent import _extract_stream_content


def test_extracts_text_delta():
    event = {
        "type": "content_block_delta",
        "delta": {"type": "text_delta", "text": "hello"},
    }
    assert _extract_stream_content(event) == ("text", "hello")


def test_extracts_thinking_delta_as_reasoning():
    event = {
        "type": "content_block_delta",
        "delta": {"type": "thinking_delta", "thinking": "let me check"},
    }
    assert _extract_stream_content(event) == ("reasoning", "let me check")


def test_ignores_empty_and_unrelated_deltas():
    assert _extract_stream_content({"type": "content_block_start"}) is None
    assert _extract_stream_content({
        "type": "content_block_delta",
        "delta": {"type": "thinking_delta", "thinking": ""},
    }) is None
    assert _extract_stream_content({
        "type": "content_block_delta",
        "delta": {"type": "signature_delta", "signature": "abc"},
    }) is None
