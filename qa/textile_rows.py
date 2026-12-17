"""Render locked orders alongside newer saved revisions in disposable Chromium sessions."""
import base64
import io
import json
import logging
import os
from pathlib import Path
import secrets
import sys
import tempfile
from threading import Thread
from unittest.mock import patch

from PIL import Image, ImageChops, ImageStat
from playwright.sync_api import sync_playwright, expect
from werkzeug.serving import make_server

from auth import register, sign_in_as_admin

OUT = Path(os.getenv("SADU_ROWS_OUTPUT", "qa/output/textile-rows"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def seed(web, buyer, maker):
    from design import starter, encode
    with web.app.app_context(), web.s.write(web.db()):
        db = web.db()
        owner, weaver = [db.execute("SELECT id FROM accounts WHERE email=?", (email,)).fetchone()[0]
                         for email in (buyer, maker)]
        stamp = web.s.now()
        for i, key in enumerate(("pillow", "scarf", "bookmark", "dress", "pillow")):
            recipe = starter(web.s.current_rules(db), key)
            recipe["palette"] = ["indigo", "ivory", "ink", "sand"]
            if i == 0:
                recipe["bands"][0]["motif"] = "diamond"
            if i == 1:
                recipe["inscription"] = "Hana"
            design = web.s.uid()
            order = f"AC1020{i:02}abc"
            db.execute("INSERT INTO designs VALUES (?,?,?)", (design, owner, web.s.uid()))
            db.execute("INSERT INTO revisions VALUES (?,1,?)", (design, encode(recipe)))
            # Editing the saved design must not change the old order, even after refresh.
            if not i:
                edited = starter(web.s.current_rules(db), key)
                db.execute("INSERT INTO revisions VALUES (?,2,?)", (design, encode(edited)))
                db.execute("INSERT INTO design_drafts VALUES (?,?,?,NULL,?,?)",
                           (owner, key, key, encode(edited), stamp))
            state = "weaving" if i != 4 else "delivered"
            db.execute("""INSERT INTO orders (id,buyer,design,revision,route,state,created,marketplace)
                          VALUES (?,?,?,1,'pickup',?,?,1)""", (order, owner, design, state, stamp-i))
            db.execute("INSERT INTO offers VALUES (?,?,?,1,?,?,?,?,?)",
                       (web.s.uid(), order, weaver, "accepted" if i != 4 else "complete",
                        stamp, stamp+86400, 1, web.PRODUCTS[key]["payout"]))
            web.s.change(db, order, state, "maker")
            if i == 4:
                db.execute("INSERT INTO records VALUES (?,?,?,NULL)", ("fixture", order, stamp))
            if not i:
                for text in ("Hello", "Thank you", "I have started weaving"):
                    db.execute("""INSERT INTO market_messages(order_id,maker,sender,role,body,created)
                        VALUES (?,?,?,'maker',?,?)""", (order, weaver, weaver, text, stamp+1))
                db.execute("INSERT INTO market_cases(order_id,reporter,description,created) VALUES (?,?,?,?)",
                           (order, owner, "Pickup arrangements", stamp))


def check_cutout(canvas):
    # A blank canvas or an opaque photo rectangle must both fail.
    expect(canvas).to_be_visible()
    assert canvas.evaluate("""c => {
        const ctx = c.getContext('2d');
        const {width:w, height:h} = c;
        return [[0,0],[0,h-1],[w-1,0],[w-1,h-1]].every(
            ([x,y]) => ctx.getImageData(x,y,1,1).data[3] === 0
        ) && ctx.getImageData(w/2,h/2,1,1).data[3] > 200;
    }""")


def check_delivery(browser, buyer, base):
    # New context with session cookies only, no HTTP cache or design storage.
    context = browser.new_context(storage_state=buyer.context.storage_state(), is_mobile=True,
                                  has_touch=True, device_scale_factor=3, viewport={"width":390,"height":790})
    page = context.new_page()
    page.set_default_timeout(9000)
    timings = """performance.getEntriesByType('resource')
        .filter(r=>r.name.includes('/static/thumb/')).map(r=>r.transferSize)"""
    for visit in ("cold", "warm"):
        page.goto(base + "/orders")
        expect(page.locator(".buyer-list canvas")).to_have_count(5)
        for canvas in page.locator(".buyer-list canvas").all():
            check_cutout(canvas)
        sizes = page.evaluate(timings)
        assert len(sizes) == 8, sizes
        assert (sum(sizes) > 0) == (visit == "cold"), sizes
        print(visit, sum(sizes), "thumbnail bytes", flush=True)
        images = page.locator(".buyer-list canvas").evaluate_all("nodes=>nodes.map(n=>n.toDataURL())")
        if visit == "cold":
            original = images
        else:
            # Subpixel antialiasing on fringe curves may vary across frames.
            for cold, warm in zip(original, images):
                a, b = [Image.open(io.BytesIO(base64.b64decode(url.split(",")[1]))) for url in (cold, warm)]
                assert a.size == b.size
                assert max(ImageStat.Stat(ImageChops.difference(a, b)).mean) < .1
        assert page.locator(".buyer-list canvas").first.evaluate("c=>c.width>=2*c.clientWidth")
    # Simulate a mobile browser restoring a cleared canvas after memory pressure.
    first = page.locator(".buyer-list canvas").first
    first.evaluate("""c => {
        c.getContext('2d').clearRect(0, 0, c.width, c.height);
        c.dispatchEvent(new Event('contextrestored'));
    }""")
    expect(page.locator(".buyer-list canvas")).to_have_count(5)
    check_cutout(first)
    # Hold the first product offline. Other products must still appear. Then
    # reject the compact map, forcing the original product asset fallback.
    stalled = []
    page.route("**/thumb/pillow-rounded-warp.png*", lambda route: stalled.append(route))
    page.goto(base + "/orders", wait_until="domcontentloaded")
    expect(page.locator(".buyer-list canvas")).to_have_count(3)
    assert len(stalled) == 1
    stalled[0].abort()
    expect(page.locator(".buyer-list canvas")).to_have_count(5)
    page.unroute("**/thumb/pillow-rounded-warp.png*")
    page.route("**/*scarf-warp.png*", lambda route: route.abort())
    page.goto(base + "/orders")
    expect(page.locator(".buyer-list .unavailable")).to_have_text("Scarf")
    context.close()


def run(web, base, browser):
    buyer, maker, admin = [browser.new_page(reduced_motion="reduce") for _ in range(3)]
    seed(web, register(buyer, base), register(maker, base, role="Weaver"))
    check_delivery(browser, buyer, base)
    sign_in_as_admin(admin, base)
    errors = []
    pages = [(buyer, [("home", "/"), ("studio", "/studio?product=scarf"), ("orders", "/orders"),
                      ("messages", "/messages"), ("updates", "/notifications"),
                      ("thread", "/orders/AC102000abc/messages"), ("account", "/account"),
                      ("order", "/orders/AC102000abc"), ("support", "/support/1"),
                      ("passport", "/verify/fixture")]),
             (maker, [("maker", "/maker"), ("earnings", "/maker/earnings"),
                      ("work", "/orders/AC102000abc"), ("maker-chat", "/messages")]),
             (admin, [("operator", "/operator"), ("tickets", "/operator/support")])]
    for page, _ in pages:
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.set_default_timeout(6000)
    for lang in ("en", "ar"):
        for page, _ in pages:
            if lang == "ar":
                page.goto(base + "/account")
                page.locator('form[action="/language"] button').first.click()
                expect(page.locator("html")).to_have_attribute("lang", lang)
        for width in (390, 1440):
            titles = {}
            for page, routes in pages:
                page.set_viewport_size({"width": width, "height": 900})
                for name, path in routes:
                    url = base + path + ("?locale="+lang if name == "passport" else "")
                    assert page.goto(url).ok, url
                    assert page.locator("html").get_attribute("lang") == lang, name
                    if name == "maker":
                        page.locator("#completed summary").click()
                    if name == "updates":
                        expect(page.locator('[name=kind][value=message]')).to_have_count(1)
                        badge = page.locator("form:has([name=kind][value=message]) .activity-badge")
                        if lang == "en" and width == 390:
                            expect(badge).to_contain_text("3")
                        else:
                            expect(badge).to_have_count(0)
                    if name == "orders":
                        thumbs = page.locator(".buyer-list [data-textile]")
                        expect(thumbs).to_have_count(5)
                        for thumb in thumbs.all():
                            thumb.scroll_into_view_if_needed()
                            expect(thumb.locator("canvas")).to_be_visible()
                        locked = json.loads(thumbs.first.get_attribute("data-textile"))
                        assert locked["palette"][0] == "indigo"
                        saved = page.locator(".buyer-designs [data-textile]").first
                        assert json.loads(saved.get_attribute("data-textile"))["palette"][0] == "madder"
                        hashes = thumbs.evaluate_all("nodes=>nodes.map(n=>n.querySelector('canvas').toDataURL())")
                        assert len(set(hashes)) == 5, "Pattern change did not affect the pillow"
                        for design in page.locator(".buyer-designs [data-textile]").all():
                            design.scroll_into_view_if_needed()
                            expect(design.locator("canvas")).to_be_visible()
                        page.screenshot(path=OUT / f"designs-{lang}-{width}.png")
                        page.evaluate("scrollTo({top:0,behavior:'instant'})")
                    if name in ("order", "work"):
                        assert locked == json.loads(page.locator("#order-weave").text_content())["recipe"]
                    if name in ("messages", "updates", "thread", "maker", "earnings", "operator", "tickets", "maker-chat", "support"):
                        thumb = page.locator(".textile-thumb:visible").first
                        thumb.scroll_into_view_if_needed()
                        expect(thumb.locator("canvas")).to_be_visible()
                        assert json.loads(thumb.get_attribute("data-textile"))["palette"][0] == "indigo"
                    if name != "home" and page.locator("h1:visible").count():
                        titles[name] = page.locator("h1:visible").first.evaluate(
                            "el=>{const s=getComputedStyle(el);return [s.fontFamily,s.fontSize,s.fontWeight].join('/')}")
                    page.wait_for_function("""() => [...document.querySelectorAll('.textile-thumb[data-textile]')].every(el => {
                        const box = el.getBoundingClientRect();
                        return !box.width || box.bottom < 0 || box.top > innerHeight || el.querySelector('canvas');
                    })""")
                    if name in ("order", "work", "passport"):
                        check_cutout(page.locator("#order-preview canvas, #record-preview canvas").first)
                    page.evaluate("document.fonts.ready")
                    assert page.locator("footer").count() == int(name == "home"), name
                    assert page.evaluate("""() => [...document.body.querySelectorAll('*')].every(el =>
                        !el.getClientRects().length || !/monospace|courier|menlo|consolas/i.test(
                            getComputedStyle(el).fontFamily))"""), name
                    page.screenshot(path=OUT / f"{name}-{lang}-{width}.png")
                    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1"), (name, lang, width)
                    if name == "passport":
                        detail = page.locator(".record-detail")
                        preview = page.locator("#record-preview canvas")
                        original = preview.evaluate("c=>c.toDataURL()")
                        detail.press("Enter")
                        expect(detail).to_have_attribute("aria-pressed", "true")
                        expect(preview).to_have_attribute("aria-label", detail.get_attribute("data-detail-label"))
                        assert preview.evaluate("c=>c.toDataURL()") != original
                        page.screenshot(path=OUT / f"detail-{lang}-{width}.png")
                        detail.press("Space")
                        expect(detail).to_have_attribute("aria-pressed", "false")
                        check_cutout(preview)
                    if name in ("order", "passport"):
                        if name == "order":
                            page.locator(".design-notes > summary").click()
                        page.locator(".record-pattern > summary").click()
                        samples = page.locator(".record-pattern canvas")
                        expect(samples).to_have_count(page.locator(".record-pattern li").count())
                        expect(samples.first).to_be_visible()
                        page.screenshot(path=OUT / f"{name}-bands-{lang}-{width}.png")
                    nav = page.locator("header .primary-nav")
                    if name == "home":
                        assert nav.evaluate("el=>getComputedStyle(el).position !== 'fixed'")
                    elif width == 390 and name != "passport":
                        expect(nav).to_be_visible()
                        box = nav.bounding_box()
                        assert box and abs(box["y"] + box["height"] - 900) < 1, (name, box)
            print(lang, width, len(titles), "headings", flush=True)
            assert len(set(titles.values())) == 1, titles
    assert not errors, errors


if __name__ == "__main__":
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {
            "SADU_DATA_DIR": tmp, "SADU_PUBLIC_ORIGIN": "", "OPENAI_API_KEY": "",
            "SADU_OPERATIONS_PASSWORD": secrets.token_urlsafe(32)}):
        import app
        assert app.db_path.parent == Path(tmp)
        with make_server("127.0.0.1", 0, app.app, threaded=True) as server, sync_playwright() as pw:
            Thread(target=server.serve_forever, daemon=True).start()
            browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
            try:
                run(app, f"http://127.0.0.1:{server.server_port}", browser)
            finally:
                browser.close()
                server.shutdown()
