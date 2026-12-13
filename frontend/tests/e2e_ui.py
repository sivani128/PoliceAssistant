"""Black-box browser test: an officer goes through a whole complaint in the real UI (Chrome, Playwright).

Usage: python tests/e2e_ui.py [web_url]   (default http://localhost:3000; the API must be running with demo users)
Uses typing instead of the microphone. Saves screenshots to /tmp/pa/shots/e2e-*.png. Exits non-zero on failure.
"""
import asyncio
import sys

from playwright.async_api import async_playwright, expect

WEB = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3000"
SHOTS = "/tmp/pa/shots/e2e"
passed, failed = [], []


def ok(cond, what):
    (passed if cond else failed).append(what)
    print(("PASS " if cond else "FAIL ") + what)


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        pg = await b.new_page(viewport={"width": 1440, "height": 1000})
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.on("dialog", lambda d: asyncio.ensure_future(d.accept()))

        # sign in
        await pg.goto(f"{WEB}/login")
        await pg.get_by_role("button", name="Fill in demo officer").click()
        await pg.get_by_role("button", name="Sign in", exact=True).click()
        await pg.wait_for_url("**/complaints", timeout=20000)
        ok(True, "officer signs in with the demo login")

        # new complaint: no language screen; the first page is the complainant's details
        await pg.get_by_role("link", name="New complaint").click()
        await pg.wait_for_url("**/complaints/new")
        await pg.wait_for_selector("#cn", timeout=20000)
        ok(await pg.locator("#lang, #clang").count() == 0, "no language to choose on the first page")
        ok(await pg.get_by_role("button", name="Start", exact=True).count() == 1 and await pg.get_by_role("button", name="Next: what happened").count() == 1,
           "first page: record the basic details here, then Next")

        # complainant details validation (inline message, nothing lost)
        await pg.fill("#ca", "abc")
        await pg.click("#cn")
        await pg.wait_for_timeout(1200)
        ok(await pg.get_by_text("Not saved").count() > 0, "an invalid age shows a clear 'Not saved' message")
        await pg.fill("#ca", "42")
        await pg.click("#cn")
        await pg.wait_for_timeout(1200)
        ok(await pg.get_by_text("Not saved").count() == 0, "a valid age saves and the message clears")
        await pg.get_by_role("button", name="Someone else").click()
        await pg.wait_for_timeout(800)
        ok(await pg.locator("#vr").count() == 1, "'Someone else' shows the person's name, relation and age")
        await pg.select_option("#vr", "son")
        await pg.wait_for_timeout(800)
        await pg.get_by_role("button", name="Next: what happened").click()
        await pg.wait_for_url("**/record", timeout=20000)
        ok(await pg.locator("#cn").count() == 0, "the record page no longer repeats the details form")

        # type what was said (offline AI: no microphone)
        typed = ["मेरा नाम रमेश कुमार है, मेरे पिता का नाम सुरेश कुमार है। मेरा फोन नंबर 9876543210 है।",
                 "मेरा बेटा सोनू 2 दिन पहले शाम 6 बजे से लापता है। वह बाज़ार के पास खेल रहा था।"]
        for t in typed:
            box = pg.locator("textarea").last
            await box.fill(t)
            await pg.get_by_role("button", name="Add", exact=True).click()
            await pg.wait_for_timeout(1200)
        ok(await pg.get_by_text("सोनू 2 दिन पहले").count() > 0, "typed turns appear in the conversation")
        ok(await pg.locator("[data-testid=language-detected] b").inner_text() == "Hindi",
           "the detected language is shown at the top for the officer to confirm")
        await pg.wait_for_selector("[data-slot=when][data-filled=yes]", timeout=45000)
        ok(await pg.locator("[data-slot=when][data-filled=yes]").count() == 1, "story board fills 'When' from the conversation")
        ok(await pg.locator("[data-testid=story-board] [aria-label='Speak the answer']").count() == 6,
           "every story tile has a mic to record the answer")
        ok(await pg.locator("[data-slot=when] >> text=/\\d{2}-\\d{2}-\\d{4}/").count() == 1, "story board shows the calculated date")
        ok(await pg.locator("[data-slot=witnesses][data-filled=no].story-glow").count() == 1, "an unsaid slot (Witnesses) glows")
        await pg.screenshot(path=f"{SHOTS}-1-record.png", full_page=True)

        await pg.get_by_role("button", name="Prepare the statement now").click()
        await pg.wait_for_url("**/review", timeout=30000)
        await pg.wait_for_timeout(2000)
        ok(True, "statement is prepared and the review page opens")
        body = await pg.content()
        ok("2 दिन पहले (" in body, "the date is calculated and written next to '2 दिन पहले'")
        ok(await pg.get_by_text("DATE CALCULATED").count() > 0 or "DATE_CALCULATED" in body or "calculated by the app" in body,
           "the calculated date is flagged for the officer")
        ok(await pg.get_by_text("Missing crucial information").count() == 0, "no separate missing-information box")
        ok(await pg.locator("[data-slot=witnesses][data-filled=no]").count() == 1, "an unsaid detail shows as a red tile")
        ok(await pg.get_by_text("· गवाह").count() == 1, "tile names also appear in the statement language (Witnesses · गवाह)")
        await pg.screenshot(path=f"{SHOTS}-2-review.png", full_page=True)
        await pg.wait_for_selector("[data-testid=english-check] p[lang=en]", timeout=20000)
        ok(await pg.locator("[data-testid=english-check] p[lang=en]").count() >= 2, "every statement paragraph has an English check copy")

        # Full conversation: original-language and English tabs
        await pg.get_by_role("button", name="Full conversation").click()
        ok(await pg.get_by_role("tab", name="In Hindi").count() == 1, "Full conversation has an 'In Hindi' tab")
        await pg.get_by_role("tab", name="In English").click()
        await pg.wait_for_selector("[data-testid=english-conversation] p[lang=en]", timeout=20000)
        ok(await pg.locator("[data-testid=english-conversation] p[lang=en]").count() >= 2, "'In English' shows every turn in English")
        await pg.screenshot(path=f"{SHOTS}-2b-english.png", full_page=True)
        await pg.get_by_role("tab", name="In Hindi").click()
        await pg.get_by_role("button", name="Full conversation").click()

        # approve every paragraph
        for _ in range(10):
            btn = pg.get_by_role("button", name="Approve", exact=True)
            if await btn.count() == 0:
                break
            await btn.first.click()
            await pg.wait_for_timeout(900)
        # acknowledge warnings that need it
        for _ in range(10):
            ack = pg.get_by_role("button", name="I have checked this")
            if await ack.count() == 0:
                break
            await ack.first.click()
            await pg.wait_for_timeout(700)
        for _ in range(10):
            btn = pg.get_by_role("button", name="Approve", exact=True)
            if await btn.count() == 0:
                break
            await btn.first.click()
            await pg.wait_for_timeout(900)
        ok(await pg.get_by_role("button", name="Approve", exact=True).count() == 0, "officer approves every paragraph")

        # resolve missing details
        for _ in range(12):
            btn = pg.get_by_role("button", name="Skip", exact=True)
            if await btn.count() == 0:
                break
            await btn.first.click()
            await pg.wait_for_timeout(900)
        await pg.wait_for_timeout(800)
        ok(await pg.get_by_text("All checks passed").count() > 0, "all checks pass once missing details are handled")
        await pg.screenshot(path=f"{SHOTS}-3-ready.png", full_page=True)

        rb = pg.get_by_role("button", name="Read back to complainant")
        ok(await rb.is_enabled(), "'Read back to complainant' is enabled")
        await rb.click()
        await pg.wait_for_url("**/readback", timeout=20000)
        await pg.wait_for_timeout(1500)
        fin = pg.get_by_role("button", name="Finalize complaint")
        ok(await fin.is_disabled(), "Finalize is disabled until both confirmations are ticked")
        for cb in await pg.get_by_role("checkbox").all():
            await cb.click()
        await fin.click()
        await pg.wait_for_url("**/finalize", timeout=20000)
        await pg.wait_for_timeout(1500)
        ok(await pg.get_by_text("Locked.").count() > 0, "complaint is finalized and locked")
        await pg.screenshot(path=f"{SHOTS}-4-finalize.png", full_page=True)

        # WhatsApp copy
        await pg.get_by_role("button", name="Send to complainant on WhatsApp").click()
        await pg.wait_for_timeout(1500)
        ok(await pg.input_value("#wa-phone") != "", "WhatsApp dialog fills in the complainant's number")
        ok(await pg.get_by_role("button", name="Open WhatsApp").is_disabled(), "'Open WhatsApp' needs the consent tick first")
        await pg.screenshot(path=f"{SHOTS}-5-whatsapp.png")

        ok(not errors, "no JavaScript errors on any page" + (f": {errors[:3]}" if errors else ""))
        await b.close()
    print(f"\n{len(passed)}/{len(passed) + len(failed)} checks passed")
    sys.exit(1 if failed else 0)


asyncio.run(main())
