import pytest

from trustkit.pii import Pseudonymizer, find, luhn_ok, ssn_ok

TICKET = (
    "Hi, this is Mia (mia.patel@wacomedicalsupply.com, 254-555-0142). Refund to card "
    "4111 1111 1111 1111 please. My SSN is 123-45-6789 if you need it. "
    "Order ref 1234-5678-9012-3456. Call 254-555-0142 again tomorrow."
)


@pytest.mark.parametrize(
    "number, ok",
    [
        ("4111 1111 1111 1111", True),
        ("4111111111111111", True),
        ("5555-5555-5555-4444", True),
        ("4111 1111 1111 1112", False),
        ("1234-5678-9012-3456", False),
        ("12345", False),
    ],
)
def test_luhn(number, ok):
    assert luhn_ok(number) is ok


def test_ssn_rules():
    assert ssn_ok("123", "45", "6789")
    for parts in [
        ("000", "45", "6789"),
        ("666", "45", "6789"),
        ("912", "45", "6789"),
        ("123", "00", "6789"),
        ("123", "45", "0000"),
    ]:
        assert not ssn_ok(*parts)


def test_find_checks_before_it_flags():
    kinds = [(f.kind, f.value) for f in find(TICKET)]
    assert kinds == [
        ("EMAIL", "mia.patel@wacomedicalsupply.com"),
        ("PHONE", "254-555-0142"),
        ("CARD", "4111 1111 1111 1111"),
        ("SSN", "123-45-6789"),
        ("PHONE", "254-555-0142"),
    ]  # the order ref fails Luhn: kept


def test_the_model_never_sees_the_values():
    p = Pseudonymizer(b"k" * 32)
    hidden = p.hide(TICKET)
    for secret in ("mia.patel@", "254-555-0142", "4111 1111", "123-45-6789"):
        assert secret not in hidden
    assert hidden.count("<PHONE_1>") == 2  # same value, same token
    assert "<EMAIL_1>" in hidden and "<CARD_1>" in hidden and "<SSN_1>" in hidden
    assert "1234-5678-9012-3456" in hidden
    draft = "Thanks <EMAIL_1>. We will call <PHONE_1>. <UNKNOWN_9> stays."
    assert p.reveal(draft) == (
        "Thanks mia.patel@wacomedicalsupply.com. We will call 254-555-0142. <UNKNOWN_9> stays."
    )


def test_tokens_number_per_kind_and_do_not_leak_between_tickets():
    one, two = Pseudonymizer(b"a" * 32), Pseudonymizer(b"a" * 32)
    assert one.hide("a@x.com b@y.com a@x.com") == "<EMAIL_1> <EMAIL_2> <EMAIL_1>"
    assert two.hide("b@y.com") == "<EMAIL_1>"  # a fresh map per ticket
    assert two.reveal("<EMAIL_2>") == "<EMAIL_2>"  # tokens mean nothing elsewhere
