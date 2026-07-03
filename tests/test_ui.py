from app.main import index


def test_root_serves_chat_ui() -> None:
    html = index()
    assert "Legal QA Chatbot" in html
    assert "Import documents" in html
    assert 'fetch("/chat"' in html
