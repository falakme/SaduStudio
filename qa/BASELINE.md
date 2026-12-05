# Local baseline before marketplace lifecycle changes

Captured 2026-12-05 against the isolated SQLite database `/tmp/sadu-market-qa-baseline/sadu.sqlite` using the original Flask process on `127.0.0.1:3117`.

## Automated checks

- `PYTHONPATH=/tmp/sadu-market-qa-deps SADU_DATA_DIR=/tmp/sadu-market-qa-baseline python -m unittest discover -s tests -v`: 26 tests discovered, 25 passed, 1 failed. `test_commission_moves_between_buyer_weaver_and_operations` expected legacy operations review to return 302 but received 409 (`tests/test_backend.py:195`).
- Browser run with Chromium (`CHROMIUM_PATH=/usr/bin/chromium`) captured the English and Arabic mobile Studio screens. Legacy e2e then created a commission, but stopped when its administrator review locator was absent. That run exercises the known mandatory review gate and is not an end-to-end success.

## Screenshots

- `qa/baseline/mobile-studio.png`
- `qa/baseline/mobile-studio-arabic.png`

The baseline describes the production-main starting point; later lifecycle work changes the running application and should be verified separately.
