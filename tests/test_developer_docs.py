
from ota.ingest.client import ClientConfig
from ota.ingest.developer_docs import (
    DeveloperDocsClient,
    _extract_results,
)


def make_document(
    *,
    doc_type="dx_document",
    title="Content Server REST API",
    url="/ce/products/content-management/documentation/example",
    body="<p>Use the REST API to create a document.</p>",
):
    return {
        "resultTitle": title,
        "resultUrl": url,
        "summary": "Search result summary",
        "sourceName": "Content Management",
        "rawResult": {
            "id": "doc-123",
            "type": doc_type,
            "display_name": title,
            "allContent": body,
            "productName": "Content Management",
        },
    }


def make_payload(content):
    return {
        "results": {
            "all_results": {
                "content": content,
                "totalElements": len(content),
            }
        }
    }


def test_extracts_public_document_and_full_body():
    payload = make_payload([make_document()])

    items, total = _extract_results(payload)

    assert total == 1
    assert len(items) == 1
    assert items[0]["title"] == "Content Server REST API"
    assert items[0]["product"] == "Content Management"
    assert "create a document" in items[0]["summary"]
    assert items[0]["url"].startswith("https://developer.opentext.com/")


def test_preserves_page_length_but_ignores_non_document_results():
    payload = make_payload([
        make_document(),
        make_document(
            doc_type="forum_post",
            title="Community discussion",
        ),
    ])

    items, total = _extract_results(payload)

    assert total == 2
    assert len(items) == 2
    assert items[0]["title"] == "Content Server REST API"
    assert items[1] == {}
    assert items[0]["title"] != items[1].get("title")
  
def test_handles_raw_result_as_json_string():
    document = make_document()
    import json

    document["rawResult"] = json.dumps(document["rawResult"])

    items, _ = _extract_results(make_payload([document]))

    assert len(items) == 1
    assert items[0]["title"] == "Content Server REST API"


def test_empty_or_unexpected_payload_returns_no_results():
    assert _extract_results({}) == ([], None)
    assert _extract_results({"results": {"all_results": {"content": []}}}) == ([], None)

def test_client_uses_zero_based_item_offset():
    class FakeResponse:
        status_code = 200
        headers = {}

        def json(self):
            return make_payload([make_document()])
        
    class FakeSession:
        def __init__(self):
            self.url = None

        def get(self, url, headers=None, timeout=None):
            self.url = url
            return FakeResponse()

    session = FakeSession()
    client = DeveloperDocsClient(
        ClientConfig(
            base_url="https://developer.opentext.com",
            robots_txt="User-agent: *\nAllow: /\n",
            min_interval_s=0,
        ),
        session=session,
        sleep=lambda _: None,
    )

    client.fetch_page(6, 5, "Content Server REST API")

    assert "pageSize=5" in session.url
    assert "itemOffset=5" in session.url
    assert "aggregateResults=true" in session.url
    assert "Content+Server+REST+API" in session.url
