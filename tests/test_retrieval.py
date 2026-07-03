from app.retrieval import retrieve_sources, score_chunk, tokenize


class StubChunk:
    text = "Tax declaration documents must be submitted on time."
    section_ref = "Article 5"


class StubDocument:
    title = "Tax declaration law"
    filename = "tax.doc"


def test_tokenize_removes_common_words() -> None:
    assert tokenize("What is the tax declaration rule?") == {"tax", "declaration", "rule"}


def test_score_chunk_ranks_matching_terms() -> None:
    score = score_chunk({"tax", "declaration"}, StubChunk(), StubDocument())
    assert score > 0


def test_retrieve_sources_falls_back_to_initial_chunks(monkeypatch) -> None:
    class FakeSettings:
        retrieval_top_k = 1

    class FakeResult:
        def all(self):
            return [(StubChunk(), StubDocument())]

    class FakeSession:
        def execute(self, _query):
            return FakeResult()

    StubChunk.id = 10
    StubChunk.page_number = 1
    StubDocument.id = 20
    monkeypatch.setattr("app.retrieval.settings", FakeSettings())

    sources = retrieve_sources(FakeSession(), "unmatched")

    assert len(sources) == 1
    assert sources[0].chunk_id == 10
