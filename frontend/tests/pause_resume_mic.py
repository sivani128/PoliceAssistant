"""Browser test of Pause/Resume with a fake microphone (Chrome flags) and a stand-in socket. Needs /tmp/pa/fake.wav and the web app on :3000."""
import asyncio, sys
from playwright.async_api import async_playwright
STUB = """
(() => {
  window.__sent = 0; window.__socks = []; window.__pings = 0;
  class FakeWS {
    constructor(url) { this.url = url; this.readyState = 0; this.binaryType = 'blob'; window.__socks.push(this); setTimeout(() => { this.readyState = 1; this.onopen && this.onopen(); }, 50); }
    send(d) {
      if (typeof d === 'string') { const m = JSON.parse(d); if (m.type === 'ping') window.__pings++; if (m.type === 'auth') setTimeout(() => this.onmessage && this.onmessage({data: JSON.stringify({type:'ready'})}), 20);
        if (m.type === 'end') { this.readyState = 3; setTimeout(() => this.onclose && this.onclose({code: 1000}), 10); } return; }
      window.__sent++; setTimeout(() => this.onmessage && this.onmessage({data: JSON.stringify({type:'empty'})}), 20);
    }
    close() { this.readyState = 3; this.onclose && this.onclose({code: 1000}); }
  }
  FakeWS.OPEN = 1; FakeWS.CONNECTING = 0; FakeWS.CLOSED = 3;
  window.WebSocket = FakeWS;
  const gum = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices); window.__streams = [];
  navigator.mediaDevices.getUserMedia = async (c) => { const st = await gum(c); window.__streams.push(st); return st; };
  window.__lostMic = () => window.__streams.forEach(st => st.getTracks().forEach(t => t.stop()));
})();
"""
async def main():
    async with async_playwright() as p:
        b=await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox","--use-fake-ui-for-media-stream","--use-fake-device-for-media-stream","--use-file-for-fake-audio-capture=/tmp/pa/fake.wav"])
        ctx=await b.new_context(permissions=["microphone"]); await ctx.add_init_script(STUB); pg=await ctx.new_page()
        W="http://localhost:3000"
        await pg.goto(f"{W}/login"); await pg.get_by_role("button", name="Fill in demo officer").click()
        await pg.get_by_role("button", name="Sign in", exact=True).click(); await pg.wait_for_url("**/complaints", timeout=20000)
        await pg.goto(f"{W}/complaints/new"); await pg.wait_for_selector("#cn", timeout=20000)
        sent = lambda: pg.evaluate("window.__sent")
        await pg.get_by_role("button", name="Start", exact=True).click(); await pg.wait_for_timeout(7000)
        a = await sent(); print("before pause: utterances", a)
        await pg.get_by_role("button", name="Pause").click(); await pg.wait_for_timeout(5000)
        m = await sent(); print("during pause:", m - a)
        await pg.get_by_role("button", name="Resume").click(); await pg.wait_for_timeout(7000)
        r = await sent(); print("after resume:", r - m)
        await pg.get_by_role("button", name="Pause").click(); await pg.wait_for_timeout(3000)
        await pg.get_by_role("button", name="Resume").click(); await pg.wait_for_timeout(7000)
        print("after 2nd resume:", await sent() - r)
        # connection drops during a pause
        await pg.get_by_role("button", name="Pause").click()
        await pg.evaluate("window.__socks.forEach(s => { if (s.readyState === 1) { s.readyState = 3; s.onclose && s.onclose({code: 1006}); } })")
        await pg.wait_for_timeout(1500)
        print("alerts after drop:", await pg.locator("[role=alert]").all_inner_texts(), "sockets:", await pg.evaluate("window.__socks.length"))
        q = await sent()
        await pg.get_by_role("button", name="Resume").click(); await pg.wait_for_timeout(7000)
        print("after drop + resume:", await sent() - q, "alerts:", await pg.locator("[role=alert]").all_inner_texts())
        # microphone lost during a pause
        await pg.get_by_role("button", name="Pause").click()
        await pg.evaluate("document.querySelectorAll('*').length")
        await pg.evaluate("window.__lostMic && window.__lostMic()")
        q = await sent()
        await pg.get_by_role("button", name="Resume").click(); await pg.wait_for_timeout(7000)
        print("after mic lost + resume:", await sent() - q)
        await pg.get_by_role("button", name="Pause").click(); await pg.wait_for_timeout(21000)
        print("pings during 21 s pause:", await pg.evaluate("window.__pings"))
        print("status:", await pg.locator("text=/Listening…|Waiting for speech|Paused/").first.inner_text())
        await b.close()
asyncio.run(main())
