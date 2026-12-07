import pytest
from app.auth import hash_password, verify_password

@pytest.mark.parametrize("value", ["", "a", "ab", "abc", "x"*257])
def test_reject_invalid_password_length(value):
    with pytest.raises(ValueError):
        hash_password(value)

def test_accept_four_characters():
    encoded = hash_password("abcd")
    assert encoded.startswith("$argon2id$")
    assert verify_password(encoded, "abcd")
