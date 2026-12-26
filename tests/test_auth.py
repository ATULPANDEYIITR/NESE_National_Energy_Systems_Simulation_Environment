import unittest

from nese.auth import (
    AuthenticationError,
    hash_password,
    normalize_username,
    token_hash,
    validate_password,
    verify_password,
)


class AuthenticationPrimitiveTests(unittest.TestCase):
    def test_password_hash_is_salted_and_verifiable(self):
        first = hash_password("Correct-Horse-Battery-42")
        second = hash_password("Correct-Horse-Battery-42")
        self.assertNotEqual(first, second)
        self.assertTrue(verify_password("Correct-Horse-Battery-42", first))
        self.assertFalse(verify_password("incorrect-password-123", first))

    def test_password_policy_rejects_short_or_simple_password(self):
        for value in ("short1", "onlyletterswithoutnumbers", "123456789012"):
            with self.subTest(password=value):
                with self.assertRaises(AuthenticationError):
                    validate_password(value)

    def test_username_is_normalized_and_validated(self):
        self.assertEqual(normalize_username("  NESE.Admin  "), "nese.admin")
        for value in ("ab", "bad username", "../admin", "user@host"):
            with self.subTest(username=value):
                with self.assertRaises(AuthenticationError):
                    normalize_username(value)

    def test_password_verifier_rejects_oversized_password_before_hashing(self):
        encoded = hash_password("Correct-Horse-Battery-42")
        self.assertFalse(verify_password("x" * 257, encoded))

    def test_token_hash_is_one_way_sha256_hex(self):
        self.assertEqual(len(token_hash("example-token")), 64)
        self.assertNotEqual(token_hash("example-token"), "example-token")


if __name__ == "__main__":
    unittest.main()
