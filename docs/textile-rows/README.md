# Workspace checks

Run `python qa/textile_rows.py` with Playwright Chromium installed. The test
uses an isolated database, compares the locked recipe with both order views,
and checks for different patterns rendered with identical colors. It checks
unread grouping, title styles and horizontal overflow at 390 and 1440 pixels.

Orders | Messages | Updates
--- | --- | ---
![Orders](orders-en-390.webp) | ![Messages](messages-en-390.webp) | ![Updates](updates-en-390.webp)

Saved designs | Conversation | Weaver queue
--- | --- | ---
![Designs](designs-ar-390.webp) | ![Conversation](thread-ar-390.webp) | ![Queue](maker-ar-390.webp)

![Customer orders](orders-en-1440.webp)
![Arabic operations queue](operator-ar-1440.webp)
