import sys

from .test_2_picture_more import InTheApp as B
class D(B):
    def test_it(self):
        s = self.begin({"overlays": [{"file": "media/red.png", "x": 100, "y": 100, "w": 100, "h": 60, "end": 2}], "adjust": {"brightness": .4}})
        with self.page(s) as page:
            page.evaluate("select('sim')")
            page.wait_for_selector("#sim-screen .ov-still")
            page.evaluate("""() => { const p = HTMLMediaElement.prototype.pause; HTMLMediaElement.prototype.pause = function () { (window.PZ = window.PZ || []).push(new Error().stack); return p.call(this); };
               window.addEventListener('pause', (e) => (window.PZ = window.PZ || []).push('event ' + e.target.currentTime + ' ended ' + e.target.ended), true); }""")
            page.click("#sim-video")
            for i in range(2):
                page.wait_for_timeout(1500)
                print(page.evaluate("[window.PZ, document.querySelector('#sim-screen video')?.dataset, document.querySelector('#sim-still').textContent, document.hidden]"), page.evaluate("getComputedStyle(document.querySelector('#sim-screen video')).cssText.slice(0,0) + JSON.stringify(document.querySelector('#sim-screen video').getBoundingClientRect())")); 0 and print(page.evaluate("(() => { const v = document.querySelector('#sim-screen video'); return [document.querySelector('#sim-still')?.textContent, document.querySelector('#sim-screen')?.innerHTML.slice(0, 600), v?.currentTime, v?.paused, v?.error?.message, !!S.probes['media/blue.webm']]; })()"))

    def test_two(self):
        s = self.begin({"source": "media/card.mp4", "angles": ["media/two.mp4", "media/three.mp4"]}, **{n: lambda p: self.card(p, seconds=2) for n in ("card.mp4", "two.mp4", "three.mp4")})
        with self.page(s) as page:
            self.title(page)
            page.evaluate("addEventListener('contextmenu', (e) => { window.CM = [e.target.outerHTML.slice(0, 200), contextItems(e.target)?.length]; }, true)")
            l = page.locator(".tl-lane.angle"); print(l.count(), l.nth(1).bounding_box())
            l.nth(1).click(button="right", position={"x": 60, "y": 10})
            page.wait_for_timeout(300)
            print(page.evaluate("[window.CM, document.querySelector('.popup')?.outerHTML.slice(0,300)]"))
