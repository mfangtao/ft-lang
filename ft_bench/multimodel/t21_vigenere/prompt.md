# t21_vigenere — Vigenère cipher encode / decode

Write an FT program (`F main()`) that implements the Vigenère cipher.

## Contract

- Key: `key = "key"` (lowercase letters only).
- Plain text: `plain = "Attack At Dawn!"` (mixed case, spaces, punctuation).
- **Encode** (`vigenere(s, key, 0)`): each letter is shifted by the corresponding
  key letter. Key letter `a` = shift 0, `b` = 1, … `z` = 25. The key index
  advances **only on letters** (spaces and punctuation pass through unchanged
  and do not consume a key slot). Uppercase letters stay uppercase; lowercase
  stay lowercase.
- **Decode** (`vigenere(s, key, 1)`): same walk, but subtract the key shift
  instead of adding (wrap modulo 26).
- Print, **in this exact order**:

  1. `enc:<ciphertext>`
  2. `dec:<decoded plaintext>`
  3. `roundtrip:ok` if `dec == plain`, else `roundtrip:bad`
  4. `punct:ok` if `vigenere("Hi!","ab",0)` equals `"Hj!"`, else `punct:bad`

## Notes / pitfalls

- `Od(c)` gives the character code; `Ch(n)` converts back.
- Lowercase `a`–`z` is 97–122; uppercase `A`–`Z` is 65–90.
- Shift formula (lowercase): `Ch(97 + (Od(c)-97+sh) % 26)`.
- For decode, use shift `26 - k` (where `k` is the key letter value) so the
  modulo stays positive.
- Key index cycles with `% Z(key)`.
- Non-letters (space, `!`) pass through literally.

## Expected stdout (exact)

```
enc:Kxrkgi Kx Bkal!
dec:Attack At Dawn!
roundtrip:ok
punct:ok
```
