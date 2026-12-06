"""Optional browser verification; requires Playwright and an installed Chromium.

Not part of the base runtime. Start `python -m audio_watermark serve` first.
"""
import argparse
import json
from pathlib import Path
from playwright.sync_api import sync_playwright


def main():
    p=argparse.ArgumentParser();p.add_argument('--url',default='http://127.0.0.1:8000');p.add_argument('--out',required=True)
    args=p.parse_args();out=Path(args.out);out.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        page=browser.new_page(viewport={'width':1280,'height':900},color_scheme='light')
        errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
        page.goto(args.url);page.wait_for_selector('#sample')
        with page.expect_response(lambda r:r.url.endswith('/api/sample'),timeout=60000) as response:
            page.locator('#sample').click()
        assert response.value.status==200,response.value.text()
        page.wait_for_function("!document.getElementById('apply').disabled")
        with page.expect_response(lambda r:r.url.endswith('/api/attack'),timeout=60000) as response:
            page.locator('#apply').click()
        assert response.value.status==200,response.value.text()
        page.wait_for_function("!document.getElementById('detect').disabled")
        with page.expect_response(lambda r:r.url.endswith('/api/detect'),timeout=60000) as response:
            page.locator('#detect').click()
        assert response.value.status==200,response.value.text()
        assert response.value.json()['report']['n_flagged_frames']>0
        page.wait_for_function("!document.getElementById('recover').disabled")
        page.locator('#force').check()
        with page.expect_response(lambda r:r.url.endswith('/api/recover'),timeout=60000) as response:
            page.locator('#recover').click()
        assert response.value.status==200,response.value.text()
        page.wait_for_selector('#plots img');page.wait_for_function("Array.from(document.querySelectorAll('#plots img')).every(x=>x.complete&&x.naturalWidth>0)")
        page.screenshot(path=str(out/'desktop.png'),full_page=True)
        desktop_overflow=page.evaluate('document.documentElement.scrollWidth>innerWidth')
        page.set_viewport_size({'width':390,'height':844});page.emulate_media(color_scheme='dark')
        page.screenshot(path=str(out/'mobile-dark.png'),full_page=True)
        mobile_overflow=page.evaluate('document.documentElement.scrollWidth>innerWidth')
        result={'page_errors':errors,'desktop_overflow':desktop_overflow,'mobile_overflow':mobile_overflow,
                'audio_controls':page.locator('audio').count(),'images':page.locator('#plots img').count(),
                'http_flow':'sample -> attack -> detect -> recover (force explicitly checked)'}
        (out/'browser_result.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
        print(json.dumps(result))
        browser.close()
        assert not errors and not desktop_overflow and not mobile_overflow


if __name__=='__main__':main()
