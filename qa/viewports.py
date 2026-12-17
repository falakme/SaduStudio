"""Check the Studio layout and mobile review flow in Chromium."""
import argparse
import os
from pathlib import Path

from playwright.sync_api import expect, sync_playwright
from studio_flow import advance_to_lettering, review_design

from auth import sign_in_as_admin


SIZES = [(320, 720), (390, 844), (430, 900), (768, 1024),
         (1440, 900), (1920, 1080), (844, 390)]
PRODUCTS = ("bookmark", "scarf", "dress", "pillow")


def check_workbench(page, evidence, name):
    for width in (320, 390, 1440):
        page.set_viewport_size({"width": width, "height": 844})
        assert page.evaluate("document.documentElement.scrollWidth") <= width, (name, width)
    page.set_viewport_size({"width": 390, "height": 844})
    page.screenshot(path=evidence / f"{name}-390.png", full_page=True)


def check_editor_flow(browser, base_url, evidence):
    page = browser.new_page(viewport={"width": 1440, "height": 950}, reduced_motion="reduce")
    page.goto(base_url + "/studio?product=scarf")
    initial = page.locator("#weave canvas")
    expect(page.locator("#weave")).to_have_attribute("aria-busy", "false")
    starting_preview = initial.evaluate("canvas => canvas.toDataURL()")
    page.get_by_role("button", name="Indigo", exact=True).click()
    expect(page.get_by_role("button", name="Indigo", exact=True)).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#weave")).to_have_attribute("aria-busy", "false")
    assert initial.evaluate("canvas => canvas.toDataURL()") != starting_preview

    page.locator("#edit-yarn-1").click()
    page.get_by_role("button", name="Madder red", exact=True).click()
    expect(page.locator("#active-yarn")).to_contain_text("Madder red")
    expect(page.locator("#yarn-choice-madder")).to_have_attribute("aria-pressed", "true")
    page.screenshot(path=evidence / "editor-materials.png")

    page.get_by_role("button", name="Continue to pattern").click()
    expect(page.get_by_role("heading", name="Choose a pattern")).to_be_focused()
    page.get_by_role("button", name="Stepped rhythm").click()
    expect(page.get_by_role("button", name="Stepped rhythm")).to_have_attribute("aria-pressed", "true")
    expect(page.locator("#pattern-presets canvas")).to_have_count(3)
    expect(page.locator("#band-selectors canvas")).to_have_count(3)
    expect(page.get_by_role("group", name="Shape", exact=True).get_by_role("button")).to_have_count(4)
    expect(page.locator("#repeat")).to_be_visible()
    page.get_by_role("group", name="Shape", exact=True).get_by_role("button", name="Zigzag").click()
    expect(page.locator("#band-shape-chevron")).to_have_attribute("aria-pressed", "true")
    page.get_by_role("group", name="Color", exact=True).get_by_role("button", name="Date black").click()
    expect(page.locator("#band-color-name")).to_have_text("Date black")
    expect(page.get_by_role("button", name="Stepped rhythm")).to_have_attribute("aria-pressed", "false")
    page.screenshot(path=evidence / "editor-bands.png")
    page.get_by_role("switch", name="Flip").click()
    expect(page.locator("#mirror")).to_be_checked()
    page.get_by_role("button", name="Increase repeats").click()
    expect(page.locator("#repeat")).to_have_text("3")
    page.get_by_role("button", name="Duplicate band").click()
    expect(page.locator("#select-band-1")).to_have_attribute("aria-pressed", "true")
    page.get_by_role("button", name="Move earlier").click()
    expect(page.locator("#select-band-0")).to_have_attribute("aria-pressed", "true")
    page.get_by_role("button", name="Remove band").click()
    expect(page.locator("#band-selectors canvas")).to_have_count(3)

    page.set_viewport_size({"width": 390, "height": 844})
    page.locator("#mobile-editor-open").click()
    expect(page.locator("#band-clear")).to_be_in_viewport(ratio=1)
    page.screenshot(path=evidence / "editor-bands-mobile.png")
    page.locator("#band-clear").click()
    expect(page.locator("#band-controls")).to_be_hidden()
    page.locator("#band-restore").click()
    expect(page.locator("#mirror")).to_be_checked()
    expect(page.locator("#band-selectors canvas")).to_have_count(3)
    page.locator("#mobile-editor-close").click()
    page.set_viewport_size({"width": 1440, "height": 950})

    page.get_by_role("button", name="Continue to lettering").click()
    page.locator("#inscription").fill("Amna")
    page.locator("#editor-back").click()
    expect(page.locator("#repeat")).to_have_text("3")
    lettering = page.get_by_role("tab", name="Lettering")
    page.get_by_role("tab", name="Pattern").focus()
    page.keyboard.press("ArrowRight")
    expect(lettering).to_be_focused()
    expect(lettering).to_have_attribute("aria-selected", "true")
    expect(page.locator("#inscription")).to_have_value("Amna")
    review_design(page)
    expect(page.locator("#request-dialog")).to_be_visible()
    expect(page.locator("#request-personalization")).to_have_text("Amna")
    page.close()


def check_fabric_zoom(browser, base_url, evidence):
    page = browser.new_page(viewport={"width": 1440, "height": 900},
                            device_scale_factor=2, reduced_motion="reduce")
    page.goto(base_url + "/studio?product=scarf")
    preview = page.locator("#weave")
    detail = page.get_by_role("button", name="Detail", exact=True)
    detail.click()
    expect(preview).to_have_attribute("aria-busy", "false")
    original_width = preview.locator("canvas").evaluate("(canvas) => canvas.width")
    zoom_in = page.get_by_role("button", name="Zoom in")
    for _ in range(3):
        zoom_in.click()
    expect(page.locator("#zoom-level")).to_have_text("300%")
    expect(preview).to_have_attribute("aria-busy", "false")
    assert preview.locator("canvas").evaluate("""
        (canvas, originalWidth) => {
            const bounds = canvas.getBoundingClientRect();
            const fit = Math.min(bounds.width / canvas.width, bounds.height / canvas.height);
            return canvas.width > originalWidth && fit * devicePixelRatio <= 1.01;
        }
    """, original_width), "Zoomed fabric should render at the display's pixel density"
    page.locator(".preview-surface").screenshot(path=evidence / "scarf-detail-300.png")
    page.get_by_role("button", name="Fit product to view").click()
    expect(page.locator("#zoom-level")).to_have_text("100%")
    expect(preview).to_have_attribute("aria-busy", "false")
    assert preview.locator("canvas").evaluate("(canvas) => canvas.width") == original_width
    page.close()


def check_phone_preview(browser, base_url):
    page = browser.new_page(viewport={"width": 393, "height": 852}, is_mobile=True,
                            has_touch=True, device_scale_factor=3, reduced_motion="reduce")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    # Block the model before the Studio begins preloading other products.
    page.route("**/dress-model.webp*", lambda route: route.abort())
    # First paint must not depend on a resize or an image.decode() promise.
    page.add_init_script("""window.ResizeObserver = class { observe() {} };
        HTMLImageElement.prototype.decode = () => Promise.reject(new Error('Decode failed'));""")
    page.goto(base_url + "/studio?product=scarf")
    preview = page.locator("#weave")
    expect(preview.locator(".model-photo")).to_be_visible()
    expect(preview).to_have_attribute("aria-busy", "false")
    canvas = preview.locator("canvas")
    assert canvas.evaluate("""c => {
        const ctx = c.getContext('2d');
        return ctx.getImageData(c.width/2, c.height/2, 1, 1).data[3] > 0;
    }""")
    page.locator('[data-product="dress"]').click()
    expect(page.locator("#flat-mode")).to_have_attribute("aria-pressed", "true")
    expect(preview).to_have_attribute("aria-busy", "false")
    expect(canvas).to_be_visible()
    assert not errors, errors
    page.route("**/weave.js*", lambda route: route.abort())
    page.goto(base_url + "/studio?product=pillow")
    expect(page.locator(".preview-reference img")).to_be_visible()
    expect(page.locator(".preview-reference a")).to_be_visible()
    page.close()


def check_preview_retry(browser, base_url, evidence):
    page = browser.new_page()
    failures = []
    page.on("pageerror", lambda error: failures.append(str(error)))
    requests = 0
    # Layout changes can trigger another paint during the initial page load.
    # Keep the image offline until the user can actually press Retry.
    offline = True

    def load_artwork(route):
        nonlocal requests
        requests += 1
        if offline:
            route.abort()
        else:
            route.continue_()

    page.route("**/bookmark-sample.webp*", load_artwork)
    page.goto(base_url + "/studio?product=bookmark")
    retry = page.get_by_role("button", name="Try preview again")
    expect(retry).to_be_visible()
    page.screenshot(path=evidence / "preview-error-en.png")
    offline = False
    retry.click()
    expect(page.locator("#weave canvas")).to_be_visible()
    expect(page.locator("#weave")).to_have_attribute("aria-busy", "false")
    assert requests >= 2 and not failures, failures
    page.close()


def check_pillow_alignment(browser, base_url, evidence):
    page = browser.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
    # Simulate the previous pillow photo cached alongside the larger map.
    stale = page.request.get(base_url + "/static/pillow-sample.webp")
    assert stale.ok
    requests = []

    def load_pillow(route):
        requests.append(route.request.url)
        if len(requests) == 1:
            route.fulfill(response=stale)
        else:
            route.continue_()

    page.route("**/pillow-rounded.webp*", load_pillow)
    page.goto(base_url + "/studio?product=pillow")
    preview = page.locator("#weave")
    expect(preview).to_have_attribute("aria-busy", "false")
    expect(preview.locator("canvas")).to_be_visible()
    assert len(set(requests)) == 2, requests
    assert preview.locator("canvas").evaluate("""canvas => {
        const ctx = canvas.getContext('2d');
        // The fabric must end before the right and bottom margins.
        const clear = (x,y) => ctx.getImageData(x,y,1,1).data[2] > 225;
        return clear(canvas.width - 2, canvas.height / 2)
            && clear(canvas.width / 2, canvas.height - 2)
            && !clear(canvas.width / 2, canvas.height / 2);
    }"""), "Pillow artwork escaped the silhouette"
    preview.screenshot(path=evidence / "pillow-recovered.png")
    page.close()


def check_model_photos(browser, base_url, evidence):
    page = browser.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
    page.goto(base_url + "/studio?product=scarf")
    preview = page.locator("#weave")
    model = page.locator("#model-mode")
    for item in ("scarf", "bookmark", "dress", "pillow"):
        page.locator(f"[data-product='{item}']").click()
        expect(preview).to_have_attribute("aria-busy", "false")
        if item in ("bookmark", "pillow"):
            expect(model).to_be_hidden()
            expect(preview.locator(".model-photo")).to_have_count(0)
            continue
        expect(model).to_have_attribute("aria-pressed", "true")
        expect(preview.locator(".model-photo")).to_be_visible()
        page.locator(".preview-surface").screenshot(path=evidence / f"{item}-model.png")
        page.locator("#flat-mode").click()
        expect(preview).to_have_attribute("aria-busy", "false")
        expect(preview.locator(".model-photo")).to_have_count(0)
        model.click()
        expect(preview.locator(".model-photo")).to_be_visible()
        if item == "dress":
            page.locator("#mobile-editor-open").click()
            advance_to_lettering(page)
            page.locator("#inscription").fill("Amna Al Hasan")
            page.locator("#lettering-full-band").click()
            page.locator("#inspect-text").click()
            expect(page.locator("#zoom-level")).to_have_text("600%")
            expect(preview).to_have_attribute("aria-busy", "false")
            page.locator(".preview-surface").screenshot(path=evidence / "dress-lettering.png")
            for _ in range(3):
                page.locator("#zoom-in").click()
            expect(page.locator("#zoom-level")).to_have_text("1200%")
            expect(page.locator("#zoom-in")).to_be_disabled()
            page.locator("#zoom-reset").click()
            expect(page.locator("#zoom-level")).to_have_text("100%")
            page.locator("#mobile-editor-close").click()
    assert not page.evaluate("performance.getEntriesByType('resource').some(r => r.name.endsWith('.mesh'))")
    page.close()


def run(base_url, evidence):
    evidence.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        executable = os.environ.get("CHROMIUM_PATH")
        browser = playwright.chromium.launch(executable_path=executable)
        page = browser.new_page(viewport={"width": 1440, "height": 1000})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))

        page.goto(base_url, wait_until="networkidle")
        expect(page.get_by_role("heading", name="The art of Al Sadu")).to_be_visible()
        make = page.get_by_role("link", name="Design your piece")
        expect(make).to_be_visible()
        page.screenshot(path=evidence / "home-en.png", full_page=True, animations="disabled")
        make.click()
        page.locator(".market-product").first.click()
        page.wait_for_url("**/studio?product=scarf")
        sign_in_as_admin(page, base_url, "/studio")
        # A previous run may have saved Arabic on the Operations account.
        if page.locator("html").get_attribute("lang") != "en":
            page.locator('form[action="/language"] button').click()
            expect(page.locator("html")).to_have_attribute("lang", "en")

        for locale in ("en", "ar"):
            if locale == "ar":
                page.locator('form[action="/language"] button').click()
                expect(page.locator("html")).to_have_attribute("dir", "rtl")
            page.set_viewport_size({"width": 1440, "height": 1000})
            options = page.locator("#product-picker button[data-product]")
            options.first.focus()
            page.keyboard.press("ArrowLeft" if locale == "ar" else "ArrowRight")
            expect(options.nth(1)).to_be_focused()
            page.keyboard.press("End")
            expect(options.last).to_be_focused()
            for product in PRODUCTS:
                picker = page.locator(f"[data-product='{product}']")
                picker.click()
                expect(picker).to_have_attribute("aria-pressed", "true")
                expect(page.locator("#weave canvas").first).to_be_visible()
                expect(page.locator("#weave")).to_have_attribute("aria-busy", "false")
                fits = page.locator("#weave canvas").evaluate("""
                    canvas => {
                        const art = canvas.getBoundingClientRect();
                        const frame = canvas.closest(".preview-surface").getBoundingClientRect();
                        return art.left >= frame.left - 1 && art.right <= frame.right + 1 &&
                            art.top >= frame.top - 1 && art.bottom <= frame.bottom + 1;
                    }
                """)
                assert fits, (locale, product, "100% preview is clipped")
                if locale == "en":
                    page.screenshot(path=evidence / f"studio-{product}-en.png", full_page=True)

            for width, height in SIZES:
                page.set_viewport_size({"width": width, "height": height})
                assert page.evaluate("document.documentElement.scrollWidth") <= width, (locale, width)
                assert page.locator("header nav").evaluate(
                    "(nav) => nav.scrollWidth <= nav.clientWidth"
                ), (locale, width, "navigation clipped")
                expect(page.locator("#show-request")).to_have_count(0)
                expect(page.locator("#request-dialog")).to_be_hidden()
                if width in {390, 1440}:
                    page.screenshot(path=evidence / f"studio-{locale}-{width}.png", full_page=True)

        page.set_viewport_size({"width": 390, "height": 844})
        page.locator("[data-product='bookmark']").click()
        editor = page.locator("#mobile-editor-open")
        editor.click()
        expect(editor).to_have_attribute("aria-expanded", "true")
        advance_to_lettering(page)
        page.locator("#inscription").fill("آمنة Ali")
        page.locator("#mobile-editor-close").click()
        expect(editor).to_have_attribute("aria-expanded", "false")
        expect(editor).to_be_focused()
        expect(page.locator("#preview-state")).to_be_visible()
        expect(page.locator("#inscription")).to_have_value("آمنة Ali")
        editor.click()
        review_design(page)
        expect(page.locator("#request-dialog")).to_contain_text("آمنة Ali")
        expect(page.locator("#review-preview canvas")).to_be_visible()
        page.screenshot(path=evidence / "mobile-review-ar.png", animations="disabled")
        page.locator("#request-form button[type=submit]").click()
        page.wait_for_url("**/orders/**")
        expect(page.locator("html")).to_have_attribute("dir", "rtl")
        expect(page.locator("h1")).to_contain_text("علامة كتاب")
        page.goto(base_url + "/operator")
        check_workbench(page, evidence, "operator-ar")
        page.goto(base_url + "/maker")
        check_workbench(page, evidence, "maker-ar")
        assert not errors, errors
        check_editor_flow(browser, base_url, evidence)
        check_model_photos(browser, base_url, evidence)
        check_phone_preview(browser, base_url)
        check_preview_retry(browser, base_url, evidence)
        check_pillow_alignment(browser, base_url, evidence)
        check_fabric_zoom(browser, base_url, evidence)

    print("Four products rendered in English and Arabic at desktop. Both locales passed seven viewport checks. The guided editor, Arabic mobile commission, preview retry and high-density zoom passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:3000")
    parser.add_argument("--output", type=Path, default=Path("qa/output"))
    args = parser.parse_args()
    run(args.base_url.rstrip("/"), args.output)
