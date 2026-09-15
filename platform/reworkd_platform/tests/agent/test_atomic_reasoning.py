from pathlib import Path

from reworkd_platform.web.api.agent.atomic_reasoning import (
    ATOMIC_STEPS,
    deconstruct_input,
    has_required_report_sections,
    observed_input_for_task,
)


def test_atomic_steps_are_ordered() -> None:
    assert ATOMIC_STEPS == (
        "deconstruct",
        "contextualize",
        "hypothesize",
        "formulate",
    )


def test_deconstruct_http_does_not_invent_fields() -> None:
    raw = (
        "POST /api/cart/checkout?step=confirm HTTP/1.1\n"
        "Host: shop.example\n"
        "Authorization: Bearer secret-token\n"
        "Content-Type: application/json\n"
        "\n"
        '{"cart_id":"cart-1","country":"US"}'
    )

    components = deconstruct_input(raw)

    assert components.kind == "http"
    assert components.method == "POST"
    assert components.path == "/api/cart/checkout"
    assert components.query_keys == ("step",)
    assert components.query_params["step"] == "confirm"
    assert components.header_names == ("Host", "Authorization", "Content-Type")
    assert components.headers["Authorization"] == "[redacted]"
    assert components.headers["Host"] == "shop.example"
    assert "cart_id" in components.json_keys
    assert "country" in components.json_keys
    assert "payment_method" not in components.json_keys
    assert "X-Powered-By" not in components.header_names


def test_deconstruct_json_lists_only_present_keys() -> None:
    components = deconstruct_input('{"user":{"id":"u-1","role":"member"}}')

    assert components.kind == "json"
    assert components.json_keys == ("user", "user.id", "user.role")
    assert components.json_types["user.id"] == "string"
    assert "email" not in components.json_keys


def test_deconstruct_empty_and_plain_text() -> None:
    empty = deconstruct_input("   ")
    assert empty.kind == "empty"

    text = deconstruct_input("Review the checkout notes from QA.")
    assert text.kind == "text"
    assert "checkout notes" in text.raw_excerpt


def test_deconstruct_ignores_malformed_http_method() -> None:
    components = deconstruct_input("FETCH /secret HTTP/1.1\nHost: example")
    assert components.kind == "text"


def test_secret_json_keys_are_named_not_echoed() -> None:
    components = deconstruct_input('{"api_key":"abcd","name":"Ada"}')
    block = components.to_prompt_block()
    assert "api_key" in block
    assert "abcd" not in block
    assert "Secret-looking JSON keys" in block


def test_observed_input_deduplicates_identical_task_and_argument() -> None:
    block = observed_input_for_task('{"id":1}', '{"id":1}')
    assert block.count("Kind: json") == 1


def test_has_required_report_sections() -> None:
    complete = """
## Deconstruct
Method POST and path /api/cart/checkout are present.

## Contextualize
This is an authenticated cart checkout request. The backend framework is unknown.

## Hypothesize
Ownership of cart_id is unknown without server-side checks.

## Formulate
Read the cart with the observed cart_id. Do not submit a purchase.
"""
    incomplete = """
## Deconstruct
A JSON body with cart_id.

## Hypothesize
The cart might be guessable.
"""
    assert has_required_report_sections(complete) is True
    assert has_required_report_sections(incomplete) is False


def test_atomic_reasoning_prompt_source_contains_required_contract() -> None:
    source = (
        Path(__file__).resolve().parents[2] / "web" / "api" / "agent" / "prompts.py"
    )
    text = source.read_text(encoding="utf-8")
    assert "atomic_reasoning_prompt" in text
    assert "observed_input" in text
    for heading in ("Deconstruct", "Contextualize", "Hypothesize", "Formulate"):
        assert f"## {heading}" in text
    assert "Do not invent" in text
    assert "exploit proof-of-concept" in text
