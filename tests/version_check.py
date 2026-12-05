# Copyright © 2026 Christopher Snow.
"""App status checks deployed metadata, never a source branch."""
import json
from pathlib import Path
from app_status import manual_check
from playwright.sync_api import expect

RELEASE = json.loads((Path(__file__).resolve().parents[1] / 'dist/release.json').read_text())

def mock_version(context):
    # All version requests are local. The normal static server supplies metadata.
    context.route('https://api.github.com/**', lambda route: route.abort())

def check_version(browser, base_url):
    context = browser.new_context(service_workers='block', viewport={'width': 360, 'height': 800})
    state = {'release': RELEASE, 'status': 200, 'age': '0', 'cache_control':'no-store'}
    context.route('**/release.json?*', lambda route: route.fulfill(status=state['status'], json=state['release'], headers={'Age':state['age'],'Cache-Control':state['cache_control']}))
    page = context.new_page(); page.goto(base_url); page.locator('#app-status-open').click()
    indicator = page.locator('#version-status')
    expect(page.get_by_role('heading',name='Course status',exact=True)).to_have_count(1)
    expect(page.locator('#check-update')).to_be_hidden()
    expect(page.locator('#retry-update')).to_be_hidden()
    expect(indicator).to_have_text('Up to date online. Not saved for offline use.')
    expect(page.locator('#offline-status')).to_have_text('Offline downloads are unavailable')
    expect(page.locator('#running-version')).to_be_hidden()
    page.locator('#app-status-details > summary').click()
    original = page.locator('#running-version').inner_text()
    page.locator('#app-status-details > summary').click()
    context.set_offline(True); expect(indicator).to_have_text('Cannot check for updates')
    state['release'] = {**RELEASE, 'id':'0'*64}
    context.set_offline(False); expect(indicator).to_have_text('Update available')
    expect(page.locator('#running-version')).to_have_text(original)
    state.update(age='17',cache_control='max-age=600')
    manual_check(page); expect(indicator).to_have_text('Update available')
    expect(page.locator('#release-detail')).to_contain_text('10 minutes')
    expect(page.locator('#download-update')).to_be_visible()
    state.update(age='600')
    manual_check(page);expect(indicator).to_have_text('Couldn’t check for updates')
    expect(page.locator('#download-update')).to_be_hidden()
    expect(page.locator('#release-detail')).to_be_empty()
    expect(page.locator('#retry-update')).to_be_visible()
    expect(page.locator('#check-update')).to_be_hidden()
    state.update(age='0',cache_control='no-store')
    for bad in ['http', 'malformed', 'cached']:
        state.update(status=503 if bad=='http' else 200, release={} if bad=='malformed' else RELEASE, age='10' if bad=='cached' else '0')
        page.locator('#retry-update').click(); expect(indicator).to_have_text('Couldn’t check for updates')
        expect(page.locator('#retry-update')).to_be_enabled()
    state.update(status=200, release=RELEASE, age='0')
    # Hold a real fetch beyond the page's deadline, then deliver a stale success.
    held=[]
    context.unroute('**/release.json?*')
    context.route('**/release.json?*', lambda route: held.append(route))
    page.locator('#retry-update').focus();page.locator('#retry-update').press('Enter')
    expect(page.locator('#retry-update')).to_have_text('Checking…')
    expect(page.locator('#retry-update')).to_be_disabled()
    expect(indicator).to_have_text('Couldn’t check for updates',timeout=12000)
    expect(page.locator('#retry-update')).to_have_text('Retry')
    expect(page.locator('#retry-update')).to_be_focused()
    for route in held:
        try: route.fulfill(json=RELEASE)
        except Exception: pass  # Chromium may already have disposed the aborted request.
    expect(indicator).to_have_text('Couldn’t check for updates')
    context.unroute('**/release.json?*')
    context.route('**/release.json?*', lambda route:route.fulfill(json=RELEASE))
    page.locator('#retry-update').click(); expect(indicator).to_have_text('Up to date online. Not saved for offline use.')
    expect(page.locator('#retry-update')).to_be_hidden()
    expect(page.locator('#course-status')).to_be_focused()
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    page.keyboard.press('Escape'); expect(page.locator('#app-status-open')).to_be_focused()
    context.close()
    check_background_abort(browser,base_url)
    check_update_notice(browser,base_url)
    print('PASS: deployed identity, mismatch, offline/reconnect, failure, malformed/cached metadata, immutable running identity, keyboard focus')


def check_background_abort(browser,base_url):
    context=browser.new_context(service_workers='block')
    candidate={**RELEASE,'id':'0'*64}
    context.route('**/release.json?*',lambda route:route.fulfill(json=candidate))
    page=context.new_page();page.goto(base_url);page.locator('#app-status-open').click()
    expect(page.locator('#version-status')).to_have_text('Update available')
    held=[]
    context.unroute('**/release.json?*')
    context.route('**/release.json?*',lambda route:held.append(route))
    manual_check(page)
    expect(page.locator('#version-status')).to_have_text('Checking for updates')
    page.evaluate("Object.defineProperty(document,'visibilityState',{configurable:true,value:'hidden'});document.dispatchEvent(new Event('visibilitychange'))")
    expect(page.locator('#version-status')).to_have_text('Update available')
    expect(page.locator('#download-update')).to_be_visible()
    for route in held:
        try:route.fulfill(json=RELEASE)
        except Exception:pass
    expect(page.locator('#version-status')).to_have_text('Update available')
    context.unroute('**/release.json?*')
    context.route('**/release.json?*',lambda route:route.fulfill(json=RELEASE))
    page.evaluate("delete document.visibilityState;document.dispatchEvent(new Event('visibilitychange'))")
    expect(page.locator('#version-status')).to_have_text('Up to date online. Not saved for offline use.')
    context.close()



def check_update_notice(browser, base_url):
    # Exercise the real metadata check and controls on the current course.
    # The release fixture avoids depending on unrelated live deployments.
    context = browser.new_context(service_workers='block', viewport={'width': 360, 'height': 800})
    deployment = {'release': RELEASE}
    context.route('**/release.json?*', lambda route: route.fulfill(json=deployment['release']))
    page = context.new_page()
    page.goto(base_url + 'v2/first-kernel.html')
    offline = page.locator('#app-status-open')
    badge = offline.locator('[data-badge="update"]')
    toast = page.locator('#update-toast')
    editor = page.frame_locator('[data-kernel-workbench]').get_by_role('textbox', name='CUDA source')
    expect(offline).to_have_text('Offline', use_inner_text=True)
    expect(page.locator('#app-status-summary')).to_have_text('Up to date online')
    expect(editor).to_be_editable()
    editor.focus()
    deployment['release'] = {**RELEASE, 'id': '0' * 64}
    page.evaluate("dispatchEvent(new Event('online'))")
    expect(badge).to_be_visible()
    page.wait_for_timeout(1600)
    expect(toast).to_be_hidden()
    expect(editor).to_be_focused()

    # Opening the managed runner is another interaction that must defer the
    # notice. When it closes, the idle period starts again.
    runner = page.locator('#code-runner-open')
    runner.click()
    expect(page.locator('#code-runner-dialog')).to_be_visible()
    page.wait_for_timeout(1600)
    expect(toast).to_be_hidden()
    page.keyboard.press('Escape')
    # Escape may restore focus to the editor. Move it to the persistent product
    # control without opening another dialog.
    offline.focus()
    expect(toast).to_be_visible(timeout=5000)
    expect(offline).to_be_focused()
    expect(page.locator('#update-announcement')).to_contain_text('A new version of CUDA C++ Lab is available.')
    results = Path(__file__).resolve().parents[1] / 'test-results' / 'update-notice'
    results.mkdir(parents=True, exist_ok=True)
    for width in [320, 360, 390, 768, 1440]:
        for theme in ['light', 'dark']:
            page.set_viewport_size({'width': width, 'height': 800})
            page.evaluate('theme=>document.documentElement.dataset.theme=theme', theme)
            expect(toast).to_be_visible()
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            rect = toast.bounding_box()
            assert rect['x'] >= 0 and rect['x'] + rect['width'] <= width
            assert rect['y'] >= 0 and rect['y'] + rect['height'] <= 800
            assert offline.bounding_box()['height'] >= 48
            for action in ['#review-update', '#dismiss-update']:
                assert toast.locator(action).bounding_box()['height'] >= 48
            page.screenshot(path=str(results/f'notice-{width}-{theme}.png'))
    toast.get_by_role('button', name='Later').click()
    expect(toast).to_be_hidden()
    expect(offline).to_be_focused()
    expect(badge).to_be_visible()
    offline.press('Enter')
    expect(page.locator('#app-status-dialog')).to_be_visible()
    page.keyboard.press('Escape')
    expect(offline).to_be_focused()

    page.reload()
    expect(badge).to_be_visible()
    page.wait_for_timeout(1600)
    expect(toast).to_be_hidden()
    deployment['release'] = {**RELEASE, 'id': '1' * 64}
    page.reload()
    expect(badge).to_be_visible()
    offline.focus()
    expect(toast).to_be_visible(timeout=5000)
    toast.get_by_role('button', name='Review update').click()
    expect(page.locator('#course-status')).to_be_focused()
    expect(page.locator('#app-status-details')).to_have_js_property('open', True)
    expect(page.locator('#release-detail')).to_contain_text('Offline copy size:')
    expect(toast).to_be_hidden()
    page.screenshot(path=str(results/'review-update.png'))
    page.keyboard.press('Escape')
    expect(offline).to_be_focused()
    context.close()
    print('PASS: idle release notice, editor and runner-panel guard, Later, persistent update badge, once per release, review details and keyboard focus', flush=True)
