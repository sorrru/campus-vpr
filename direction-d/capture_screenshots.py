"""Rebuild the documentation gallery via a local server and real browser."""
import os
from pathlib import Path
import threading
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

import app

HERE = Path(__file__).resolve().parent


def capture(page, output):
    errors = []
    page.on('pageerror', lambda e: errors.append(str(e)))
    page.set_default_timeout(90000)

    def save(name):
        page.mouse.move(0, 0)
        page.evaluate("window.scrollTo(0,0)")
        page.evaluate("""async () => {
            await document.fonts.ready;
            await Promise.all([...document.images].filter(im => im.offsetWidth && im.src)
              .map(im => {im.loading='eager'; return im.decode();}));
        }""")
        page.wait_for_timeout(450)
        if errors:
            raise RuntimeError(str(errors))
        page.screenshot(path=output / (name+'.jpg'), quality=93, full_page=True, animations='disabled')

    page.locator('#filename').filter(has_text='P05_B_front').wait_for()
    page.click('#vote')
    save('P05_B_front')
    page.click('[data-id=P06_C_front]')
    page.locator('#filename').filter(has_text='P06_C_front').wait_for()
    save('P06_C_front')
    page.click('[data-id=P17_B_left]')
    page.locator('#filename').filter(has_text='P17_B_left').wait_for()
    page.click('a[href="#fusion"]')
    page.locator('#matchViewer svg').first.wait_for()
    page.locator('#matchViewer .match-head').filter(has_text='P17_A_front').wait_for()
    save('fusion')
    page.click('a[href="#results"]')
    page.click('[data-outcome=miss]')
    page.select_option('#caseModelFilter','resnet50-v2')
    save('results')
    page.click('[data-tab=params]')
    save('parameters')
    page.click('[data-tab=speed]')
    save('cpu')
    page.click('[data-tab=quality]')
    page.click('[data-gallery=cross]')
    page.click('[data-outcome=high]')
    save('cross')
    page.click('.jump3[data-id="P06_C_front"]')
    page.locator('#pipelineModel').filter(has_text='ResNet50').wait_for()
    page.locator('#matchViewer svg').first.wait_for()
    save('cross-failure')
    page.click('a[href="#locate"]')
    page.set_input_files('#file', HERE/'examples/clocktower-extra.jpg')
    page.locator('#filename').filter(has_text='clocktower-extra').wait_for()
    if '钟楼' not in page.locator('#title').inner_text():
        raise RuntimeError('请核对上传样例的实际预测')
    save('clocktower-extra')


def main():
    if not app.MODEL.exists() or not app.has_opencv():
        raise RuntimeError('截图需要 DINOv2 权重及 OpenCV，请先完成实时推理环境配置。')
    dest = HERE/'screenshots'
    dest.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=dest) as tmp, app.build_server('127.0.0.1', 0) as server, sync_playwright() as pw:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            browser = pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'))
            page = browser.new_page(viewport={'width': 1520, 'height': 980}, device_scale_factor=1.25)
            page.goto(f'http://127.0.0.1:{server.server_port}')
            capture(page, Path(tmp))
            browser.close()
            for f in Path(tmp).glob('*.jpg'):
                f.replace(dest/f.name)
        finally:
            server.shutdown()


if __name__ == '__main__':
    main()
