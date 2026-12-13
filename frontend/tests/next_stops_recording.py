"""Browser test: pressing Next while recording (or paused) stops the recording first, then goes to page 2. Uses pause_resume_mic.py stub."""
import asyncio, re
from playwright.async_api import async_playwright
src = open("tests/pause_resume_mic.py").read()
STUB = re.search(r'STUB = """(.*?)"""', src, re.S).group(1)
STUB = STUB.replace("if (m.type === 'end') {", "if (m.type === 'end') { window.__ended = (window.__ended||0)+1;")
async def run(pause_first):
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox","--use-fake-ui-for-media-stream","--use-fake-device-for-media-stream","--use-file-for-fake-audio-capture=/tmp/pa/fake.wav"])
        ctx=await b.new_context(permissions=["microphone"]); await ctx.add_init_script(STUB); pg=await ctx.new_page(); W="http://localhost:3000"
        await pg.goto(f"{W}/login"); await pg.get_by_role("button", name="Fill in demo officer").click()
        await pg.get_by_role("button", name="Sign in", exact=True).click(); await pg.wait_for_url("**/complaints", timeout=20000)
        await pg.goto(f"{W}/complaints/new"); await pg.wait_for_selector("#cn", timeout=20000)
        await pg.get_by_role("button", name="Start", exact=True).click(); await pg.wait_for_timeout(5300)
        if pause_first: await pg.get_by_role("button", name="Pause").click(); await pg.wait_for_timeout(500)
        sent = await pg.evaluate("window.__sent")
        await pg.get_by_role("button", name="Next: what happened").click()
        await pg.wait_for_url("**/record", timeout=25000)
        mic = await pg.evaluate("(window.__streams||[]).flatMap(s=>s.getTracks()).map(t=>t.readyState).join(',')")
        print(("paused" if pause_first else "recording"), "-> went to page 2 | end sent:", await pg.evaluate("window.__ended||0"),
              "| utterances before Next:", sent, "| mic tracks:", mic or "(new page)")
        await b.close()
async def main():
    await run(False); await run(True)
asyncio.run(main())
