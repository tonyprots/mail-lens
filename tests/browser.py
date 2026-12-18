"""Интеграционная проверка на синтетике. Запуск из корня проекта через python3 tests/browser.py."""
import argparse
import struct
import json
import sys
import threading
import time
import tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright

base = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(base))
from mail_lens.server import App
from mail_lens.sample import demo

class TestSource:
    def __init__(self, token):
        assert token=='local-test'
    def inspect(self):
        return ['mail.search_messages']
    def folders(self):
        return [{'id':'box','name':'Пример папки'}]
    def collect(self,start,end,queries,**options):
        for i in range(5):
            options['progress']({'examined':i, 'messages':i})
            time.sleep(.08)
        return {'messages':demo(2025), 'coverage':{'limited':True,'partial':True}}

def check_slide_png(page):
    """Слайд целиком в обоих форматах. При смене дня сохраняется именно новый выбор."""
    original=page.viewport_size
    page.click('.wr-segment[data-val=days]')
    button=page.get_by_role('button',name='Сохранить слайд в PNG')
    def save(size):
        with page.expect_download() as grab:
            button.click()
        data=grab.value.path().read_bytes()
        assert grab.value.suggested_filename=='my-mail-2026-days.png'
        assert data[:8]==b'\x89PNG\r\n\x1a\n' and struct.unpack('>II',data[16:24])==size
        assert len(data)>10000 and b'acTL' not in data
        assert button.is_enabled()
        return data
    before=save((1920,1080))
    slider=page.get_by_role('slider',name='Письма по дням')
    slider.press('Home')
    assert slider.get_attribute('aria-valuenow')=='1'
    slider.press('ArrowDown')
    assert slider.get_attribute('aria-valuenow')=='8'
    slider.press('End')
    assert slider.get_attribute('aria-valuenow')==slider.get_attribute('aria-valuemax')
    page.locator('[data-day]:not(.wr-picked)').first.click()
    selected=page.locator('.wr-picked').get_attribute('data-day')
    assert save((1920,1080))!=before
    page.set_viewport_size(dict(width=360,height=640))
    save((1080,1920))
    assert page.locator('.wr-picked').get_attribute('data-day')==selected
    page.set_viewport_size(original)

def check_wrapped_desktop(page):
    """Короткое окно ноутбука. Проверяем геометрию до автопрокрутки Playwright при клике."""
    original=page.viewport_size
    for width,height in [(1440,820),(1366,688),(1280,640)]:
        page.set_viewport_size(dict(width=width,height=height))
        page.click('.wr-invite')
        page.wait_for_selector('.wr-cover')
        scenes=page.locator('.wr-segment').evaluate_all('nodes=>nodes.map(el=>el.dataset.val)')
        assert scenes and scenes[0]=='cover' and scenes[-2:]==['stamp','project'],scenes
        period=page.locator('#wr-period')
        period.select_option('2025')
        page.click('.wr-segment[data-val=days]')
        assert page.locator('.wr-year').get_attribute('aria-valuemax')=='365'
        period.select_option('2026')
        for scene in scenes:
            page.wait_for_selector('.wr-stage.wr-'+scene)
            assert page.locator('[data-act=wr-png]').count()==int(scene!='stamp')
            page.wait_for_selector('.wr-forward')
            issues=page.locator('main[data-view=wrapped]').evaluate('''async main=>{
                await document.fonts.ready
                await Promise.all([...main.querySelectorAll('img')].map(img=>img.decode()))
                for(const a of main.getAnimations({subtree:true})){
                    if(Number.isFinite(a.effect.getComputedTiming().endTime))a.finish()
                }
                const root=document.scrollingElement, bad=[]
                if(scrollX || scrollY || root.scrollHeight>innerHeight || root.scrollWidth>innerWidth)
                    bad.push(['прокрутка',scrollX,scrollY,root.scrollWidth,root.scrollHeight])
                const stage=main.querySelector('.wr-stage').getBoundingClientRect()
                const controls=main.querySelector('.wr-controls').getBoundingClientRect()
                if(stage.bottom>controls.top+1)bad.push(['перекрытие',stage.bottom-controls.top])
                const screen={left:0,top:0,right:innerWidth,bottom:innerHeight}
                for(const el of main.querySelectorAll('*')){
                    if(!(el instanceof HTMLElement || el instanceof SVGSVGElement))continue
                    const r=el.getBoundingClientRect()
                    if(!r.width || !r.height)continue
                    const box=el.closest('.wr-content')?stage:screen
                    const name=el.getAttribute('class') || el.dataset.act || el.localName
                    if(r.left<box.left-1 || r.right>box.right+1 || r.top<box.top-1 || r.bottom>box.bottom+1)
                        bad.push([name,'за границей',r.left,r.top,r.right,r.bottom])
                    if(el.clientWidth && el.clientHeight && !el.matches('input') &&
                        (el.scrollWidth>el.clientWidth+2 || el.scrollHeight>el.clientHeight+2))
                        bad.push([name,'обрезка',el.scrollWidth-el.clientWidth,el.scrollHeight-el.clientHeight])
                }
                return bad.slice(0,5)
            }''')
            assert not issues,(width,height,scene,issues)
            if scene=='project':
                page.evaluate("""() => Object.defineProperty(navigator,'share',{
                    configurable:true,value:async data=>{window.shared=data}
                })""")
                page.click('[data-act=wr-link]')
                url=page.locator('.wr-project-actions a').first.get_attribute('href')
                assert page.evaluate('window.shared')=={'url':url}
                assert url.startswith('https://github.com/') and url.endswith('/mail-lens')
                assert page.locator('.wr-project-actions a[rel~="noreferrer"]').count()==2
            page.click('.wr-forward')
        page.wait_for_selector('.wr-invite')
    page.set_viewport_size(original)
    print('Мой 2026, проверено сцен на трёх размерах окна',len(scenes)*3,flush=True)

def check_long_lists(page):
    """Поиск сохраняет фокус, выдача растёт порциями, суммы относятся к нужному билету."""
    for view,field,rows,more in [('subscriptions','#plan-search','.bl-plan-entry','plan-more'),
                                 ('lists','#stream-search','.hx-stream','more-streams')]:
        page.click(f'nav [data-go={view}]')
        search=page.locator(field)
        search.fill('Образец 100')
        page.wait_for_function('selector=>document.querySelectorAll(selector).length===1',arg=rows)
        assert search.evaluate('el=>el===document.activeElement && el.selectionStart===el.value.length')
        assert 'Образец 100' in page.inner_text(rows)
        search.fill('Образец')
        button=page.locator(f'[data-act={more}]').first
        button.wait_for()
        assert page.locator(rows).count()==20 and search.evaluate('el=>el===document.activeElement')
        button.click()
        assert page.locator(rows).count()==40
    page.click('nav [data-go=film]')
    assert page.locator('.sh-line').count()==20
    page.click('[data-act=show-more][data-val=dated]')
    assert page.locator('.sh-line').count()==40
    page.click('.sh-line summary')
    assert '540,50 ₽' in ' '.join(page.inner_text('.sh-line[open]').split())


def check_corrections(browser,output=None):
    """В автономном файле видны пропуски. Поправки переживают новый обзор только по согласованию."""
    from mail_lens.engine import report
    from mail_lens.standalone import render_html
    sample=report(demo(2026),today='2026-12-13')
    sample['coverage'].update(partial=True,reading_stopped=True,rate_limited=True,body_processed=5,
                              body_planned=21,body_requests=6,resume_available=True,read_errors=1)
    ticket='event-'+'a'*20
    sample['events'].append(dict(sample['events'][0],id=ticket,date='',end='',ticket=True,status='review',
                                 booked='2026-10-10',title='Тестовый билет'))
    page=browser.new_page(viewport={'width':1390,'height':900},locale='ru-RU',accept_downloads=True)
    page.set_default_timeout(7000)
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    def intercept(route):
        if route.request.url.startswith(('file:','blob:','data:')):
            return route.continue_()
        errors.append('Сетевой запрос из HTML')
        route.abort()
    page.route('**/*',intercept)
    def act(key):
        page.click(f'[data-act={key}]')
    def check(view):
        assert page.evaluate("""()=>{
            const rects=selector=>[...document.querySelectorAll(selector)].filter(e=>e.offsetHeight).map(e=>e.getBoundingClientRect())
            const good=nodes=>nodes.every((r,i)=>!i||r.top-nodes[i-1].bottom>=7.99)
            return document.documentElement.scrollWidth<=innerWidth&&
                [...document.querySelectorAll('.fix-summary')].every(e=>good(
                    [...e.children].map(c=>c.getBoundingClientRect())))&&
                ['main > *','.coverage-warning > p','dialog[open] > *','.nav-tools > *'].every(s=>good(rects(s)))
        }"""),view
        if output:page.screenshot(path=str(output/f'corrections-{view}.png'),full_page=True)
    try:
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'overview.html'
            path.write_text(render_html(sample),encoding='utf-8')
            page.goto(path.as_uri())
            assert '5 из 21' in page.inner_text('.coverage-warning')
            page.click('.coverage-warning summary')
            warning=page.inner_text('.coverage-warning')
            assert '5 из 21' in warning and 'ограничила' in warning and 'в течение суток' in warning
            assert page.evaluate("""async()=>{const img=new Image();img.src=document.querySelector('link[rel=icon]').href
                await img.decode();return img.src.startsWith('data:image/svg+xml')&&img.naturalWidth>0}""")
            check('warning')
            page.click('nav [data-go=wrapped]')
            assert '5 из 21' in page.inner_text('#notice') and not page.locator('.coverage-warning').count()
            page.click('.wr-top [data-act=wr-close]')
            page.click('nav [data-go=film]')
            page.click('[data-id=sh-undated]>summary')
            row=page.locator(f'[data-id=show-{ticket}]')
            row.locator('summary').click()
            row.locator('[data-act=fix-date]').click()
            page.fill('#fix-date','2026-12-24')
            check('date')
            act('ok')
            assert '24' in row.inner_text() and not page.locator('[data-id=sh-undated]').count()
            page.click('nav [data-go=life]')
            route=page.locator('.jr-ledger [data-id^=jr-trip-]')
            assert route.count()==2
            route.first.locator('summary').click()
            route.first.locator('[data-act=exclude-trip]').click()
            act('ok')
            assert route.count()==1
            act('fixes')
            assert page.locator('[data-act=undo-fix]').count()==2
            check('list')
            act('save-fixes')
            for field in ('#fix-pass','#fix-repeat'):page.fill(field,'synthetic-test-password')
            with page.expect_download() as grab:act('ok')
            backup=grab.value.path().read_bytes()
            assert grab.value.suggested_filename.endswith('.lensfix')
            page.reload()
            assert page.wait_for_selector('.jr-ledger') and route.count()==2
            act('fixes')
            act('open-fixes')
            page.set_input_files('#fix-file',{'name':'test.lensfix','mimeType':'application/octet-stream','buffer':backup})
            page.fill('#fix-pass','synthetic-test-password')
            act('ok')
            assert 'Подтвердите' in page.inner_text('#problem')
            page.check('#same-mailbox')
            act('ok')
            page.wait_for_selector('dialog[open]',state='hidden')
            assert route.count()==1 and 'поправок — 2' in page.inner_text('#notice')
            act('fixes')
            page.locator('[data-act=undo-fix]').last.click()
            assert route.count()==2
            act('back')
            page.set_viewport_size({'width':320,'height':840})
            act('theme')
            page.click('#menu')
            page.click('nav [data-go=film]')
            assert not page.locator('[data-id=sh-undated]').count()
            check('mobile')
            page.click('#menu')
            act('fixes')
            check('mobile-list')
            act('undo-fix')
            assert page.locator('[data-id=sh-undated]').count()
            assert not page.evaluate('localStorage.length||sessionStorage.length')
            assert not errors,errors[:3]
    finally:
        page.close()
    print('Проверены предупреждение, правки билета и поездки, перенос через .lensfix и отмена',flush=True)

def check_reload(browser):
    """Обновление сохраняет выбор в этой вкладке. Копирование адреса и очистка не возвращают данные."""
    from mail_lens.engine import report
    general=report(demo(2026),today='2026-12-13')
    general['marketOrders']=[dict(year=str(2000+i%20),title=f'Магазин {i}',count=1,receipts=1)
                             for i in range(2001)]
    for batch,group in enumerate(('subscriptions','lists','events')):
        example=general[group][0]
        general[group].extend(dict(example,id=f'{batch}{i:015x}',title=f'Образец {i}')
                              for i in range(101))
    latest=max(general['events'],key=lambda event:event['date'])
    next(o for o in general['operations'] if o['event']==latest['id'])['amount']=54050
    with App(api=TestSource,initial=dict(general,showWrapped=True),restore=lambda:general) as server:
        context=browser.new_context(viewport={'width':1390,'height':900},locale='ru-RU')
        context.set_default_timeout(5000)
        errors=[]
        context.on('page',lambda tab:tab.on('pageerror',lambda _:errors.append('Ошибка страницы')))
        def intercept(route):
            if route.request.url.startswith(server.origin+'/'):
                route.continue_()
            else:
                errors.append('Непредусмотренный внешний запрос')
                route.abort()
        context.route('**/*',intercept)
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            page=context.new_page()
            def loaded(tab,selector):
                tab.wait_for_selector(selector)
                assert tab.evaluate('!location.hash && !location.search && !sessionStorage.length && !localStorage.length')
            def locked(tab):
                loaded(tab,'main #connect, main h1:text-is("Сеанс закрыт")')
                assert not tab.locator('nav:visible,.wr-stage,.db-page,#plan-search').count()
            def open_session():
                try:
                    page.goto(server.origin+'/#'+server.secret)
                except Exception:
                    raise AssertionError('Не удалось открыть синтетическую сводку') from None
            open_session()
            loaded(page,'.wr-cover')
            page.click('.wr-segment[data-val=mail]')
            page.wait_for_selector('.wr-mail')
            page.reload()
            loaded(page,'.wr-mail')
            check_slide_png(page)
            page.click('.wr-segment[data-val=stamp]')
            page.click('[data-act=wr-custom]')
            assert page.is_checked('dialog input[data-print=received]')
            page.uncheck('dialog input[data-print=received]')
            page.click('dialog [data-act=ok]')
            # У «Билета» свой набор, исходная настройка «Писем» сюда не переносится.
            page.click('[data-act=wr-design][data-val="1"]')
            page.click('[data-act=wr-custom]')
            page.check('dialog input[data-print=received]')
            page.uncheck('dialog input[data-print=rhythm]')
            page.click('dialog [data-act=ok]')
            page.click('[data-act=wr-format][data-val="0"]')
            # Получатель не открывается. Проверяем единственный файл и отсутствие URL сеанса.
            page.locator('.wr-preview img').evaluate('el=>el.decode()')
            def static_frame():
                with page.expect_download() as grab:
                    page.click('[data-act=wr-save]')
                data=grab.value.path().read_bytes()
                assert data[:8]==b'\x89PNG\r\n\x1a\n' and struct.unpack('>II',data[16:24])==(1080,1080)
                assert b'acTL' not in data
                return data
            animation=page.locator('.wr-preview canvas')
            if animation.is_visible():
                page.click('[data-act=wr-play]')
            still=static_frame()
            page.click('[data-act=wr-play]')
            animation.wait_for(state='visible')
            page.wait_for_timeout(160)
            assert static_frame()==still and animation.is_visible()
            if page.locator('[data-act=wr-video]').count():
                page.click('[data-act=wr-video]')
                page.click('[data-act=wr-video]')
                page.wait_for_function("document.querySelector('#wr-result').textContent==='Запись отменена'")
                with page.expect_download(timeout=18000) as video:
                    page.click('[data-act=wr-video]')
                clip=video.value.path().read_bytes()
                assert len(clip)>1500
                assert (video.value.suggested_filename.endswith('.mp4') and clip[4:8]==b'ftyp' or
                        video.value.suggested_filename.endswith('.webm') and clip[:4]==bytes.fromhex('1a45dfa3'))
                assert static_frame()==still
            page.evaluate("""() => {
                Object.defineProperties(navigator,{
                  share:{configurable:true,value:undefined},
                  clipboard:{configurable:true,value:{write:async data=>{window.copied=data[0].types}}}
                })
            }""")
            page.click('[data-act=wr-design][data-val="0"]')
            if page.evaluate("typeof ClipboardItem==='function'"):
                assert page.locator('[data-act=wr-share]').get_attribute('aria-label')=='Скопировать PNG'
                page.click('[data-act=wr-share]')
                assert page.evaluate('window.copied')==['image/png']
            page.evaluate("""() => {
                Object.defineProperties(navigator,{
                  canShare:{value:()=>true},
                  share:{value:async data=>{
                    const f=data.files[0]
                    window.payload=[Object.keys(data),data.files.length,f.type,f.name]
                    throw new DOMException('cancel','AbortError')
                  }}
                })
            }""")
            page.click('[data-act=wr-design][data-val="1"]')
            assert page.locator('[data-act=wr-share]').get_attribute('aria-label')=='Поделиться'
            page.click('[data-act=wr-share]')
            assert page.evaluate('window.payload')==[['files'],1,'image/png','my-mail-2026.png']
            assert not page.is_visible('dialog[open]')
            for _ in range(2):
                page.reload()
                loaded(page,'.wr-stamp')
                assert page.is_visible('[data-act=wr-format][data-val="0"][aria-pressed=true]')
                assert page.is_visible('[data-act=wr-design][data-val="1"][aria-pressed=true]')
                page.click('[data-act=wr-custom]')
                assert page.is_checked('dialog input[data-print=received]')
                assert not page.is_checked('dialog input[data-print=rhythm]')
                page.uncheck('dialog input[data-print=received]')
                page.click('dialog [data-act=back]')
                assert not page.is_visible('dialog[open]')
            page.click('[data-act=wr-design][data-val="0"]')
            page.click('[data-act=wr-custom]')
            assert not page.is_checked('dialog input[data-print=received]')
            assert page.is_checked('dialog input[data-print=rhythm]')
            page.click('dialog [data-act=back]')
            page.click('.wr-top [data-act=wr-close]')
            page.click('nav [data-go=subscriptions]')
            page.wait_for_selector('main[data-view=subscriptions] #plan-results')
            other=context.new_page()
            other.goto(page.url)
            locked(other)
            other.close()
            page.reload()
            loaded(page,'main[data-view=subscriptions] #plan-results')
            check_long_lists(page)
            page.click('header [data-go=privacy]')
            page.click('main [data-act=save]')
            for field in ('#pass','#repeat'):page.fill(field,'local-test-phrase')
            with page.expect_download() as grab:
                page.click('dialog [data-act=ok]')
            backup=grab.value.path().read_bytes()
            page.click('main [data-act=clear]')
            page.click('dialog [data-act=ok]')
            page.wait_for_selector('main #connect')
            page.reload()
            locked(page)
            # Открытие .lens не даёт разрешения хранить расшифрованные данные при перезагрузке.
            page.goto('about:blank')
            open_session()
            page.click('main [data-act=restore]')
            page.set_input_files('#copy',{'name':'history.lens','mimeType':'application/octet-stream','buffer':backup})
            page.fill('#pass','local-test-phrase')
            page.click('dialog [data-act=ok]')
            loaded(page,'.db-page')
            page.click('nav [data-go=orders]')
            assert 'Магазин 1999' in page.inner_text('main')
            page.reload()
            locked(page)
            assert not errors,errors[:3]
        finally:
            context.close()
            server.shutdown()
            thread.join()
    print('Проверено обновление итогов, открытки и подписок, защита новой вкладки и очистка',flush=True)

def check_share_menu(page,check):
    mobile=page.is_visible('#menu')
    if mobile:page.click('#menu')
    share=page.locator('nav [data-act=share-tool]')
    share.scroll_into_view_if_needed()
    geometry=page.locator('nav').evaluate("""nav=>{
        const rows=[...nav.querySelectorAll(':scope > button[data-go]')].filter(e=>e.offsetHeight)
        const rects=rows.map(e=>e.getBoundingClientRect())
        const tool=nav.querySelector('[data-act=share-tool]')
        const labels=[...rows,tool].map(e=>e.querySelector('span').getBoundingClientRect().left)
        return {gaps:rects.slice(1).map((r,i)=>r.top-rects[i].bottom),
            aligned:new Set(labels).size===1,
            below:tool.getBoundingClientRect().top-nav.querySelector('#asof').getBoundingClientRect().bottom,
            fits:tool.getBoundingClientRect().bottom<=nav.getBoundingClientRect().bottom+1}
    }""")
    assert set(geometry['gaps'])=={8} and geometry['aligned'],geometry
    assert geometry['below']>=8 and geometry['fits'],geometry
    check('menu')
    for native in (True,False):
        page.evaluate("""native=>{
            window.shared=[]
            Object.defineProperty(navigator,'share',{configurable:true,
                value:native?async payload=>shared.push(payload):undefined})
            Object.defineProperty(navigator,'clipboard',{configurable:true,
                value:{writeText:async text=>shared.push(text)}})
        }""",native)
        if mobile and not page.is_visible('nav'):page.click('#menu')
        share.click()
        link=page.locator('dialog[open] .project-link')
        note=page.locator('dialog[open] .project-link + .note')
        assert note.is_visible() and 'звезду на GitHub' in ' '.join(note.inner_text().split())
        rect=link.bounding_box()
        assert note.bounding_box()['y']>=rect['y']+rect['height']+8
        url=link.get_attribute('href')
        assert url.startswith('https://github.com/') and url.endswith('/mail-lens')
        assert link.get_attribute('rel')=='noopener noreferrer' and link.get_attribute('referrerpolicy')=='no-referrer'
        assert not page.evaluate('window.shared')
        action=page.locator('dialog [data-act=share-link]')
        assert action.inner_text()==('Поделиться ссылкой' if native else 'Скопировать ссылку')
        action.click()
        assert page.evaluate('window.shared')==[{'url':url} if native else url]
        if not native:
            assert page.inner_text('dialog .project-result')=='Ссылка скопирована'
            check('share-tool')
        page.keyboard.press('Escape')
        assert page.is_visible('main[data-view=year]') and not page.is_visible('dialog')
        assert page.locator('#menu' if mobile else 'nav [data-act=share-tool]').evaluate('e=>e===document.activeElement')
    page.evaluate('()=>{delete navigator.share;delete navigator.clipboard;delete window.shared}')

def walkthrough(browser,server,width,output,sweep,*,desktop=False):
    page=browser.new_page(viewport={'width':width,'height':1000 if width>1000 else 830},locale='ru-RU',accept_downloads=True)
    page.set_default_timeout(5000)
    errors=[]
    page.on('pageerror',lambda e: errors.append(str(e)))
    page.on('console',lambda msg:errors.append(msg.text) if msg.type=='error' else None)
    def intercept(route):
        if route.request.url.startswith(server.origin+'/'):
            route.continue_()
        else:
            errors.append('Непредусмотренный внешний запрос')
            route.abort()
    page.route('**/*',intercept)
    from mail_lens.engine import report
    from mail_lens.profile import MailProfile
    sample=report(demo(2026),today='2026-12-13')
    profile=MailProfile('2026-12-13')
    for y in range(2008,2027):
        for m in range(1,13):
            for i in range(1, 3+(y*m)%26):
                row=dict(date=f'{y}-{m:02d}-{i:02d}',sender=['notice-fixture@ozon.ru','notice-fixture@wildberries.ru','notice-fixture@rzd.ru','notice-fixture@kinopoisk.ru','notice-fixture@github.com','notice-fixture@tutu.ru','notice-fixture@kassir.ru'][i%7],subject='Акции недели')
                profile.add(row,sent=i%11==0)
    # Вкладка подтверждений появляется только с подходящим письмом.
    profile.add(dict(date='2026-12-01',sender='shop@wildberries.ru',subject='Ваш заказ доставлен'))
    sample['profile']=dict(profile.result(),complete=True)
    sample['shopping']=[{'title':'Магазин','count':3},{'title':'Книжная лавка','count':2}]
    sample['order_count']=5
    sample['marketOrders']=[
        dict(year='2025',title='Wildberries',count=1,receipts=1,months=[1]+[0]*11),
        dict(year='2026',title='Яндекс Маркет',count=16,receipts=3,months=[1,2,0,1,1,1,4,0,3,2,0,1]),
        dict(year='2026',title='Ozon',count=0,receipts=19,months=[1,2,0,3,2,2,1,1,4,0,2,1]),
    ]
    sample['taxiRides']=[dict(source=s,date=f'2026-{1+i%11:02}-09',type=['Комфорт','Эконом','Бизнес'][i%3],currency='RUB',amount=23400+i*700,meters=2400+i*600,minutes=15+i,hour=i%24) for i,s in enumerate(sample['sources'])]
    previous='a'*32
    sample['sources'][previous]=dict(date='2025-01-19',subject='Отчёт о поездке',domain='taxi.yandex.ru',body=False)
    sample['taxiRides'].append(dict(source=previous,date='2025-01-19',type='Эконом',currency='RUB',amount=21600))
    for group in sample['lists']:
        group.update(recent=2,previous=0,unread=1,daily=[0]*28+[1,1])
    sample['mailLinks']={ref:str(100000+i) for i,ref in enumerate(sample['sources'])}
    page.add_init_script(r"""window.open=(url,where,flags)=>{
      if(!/^https:\/\/mail\.yandex\.ru\/#message\/\d+$/.test(url)||where!=='_blank'||flags!=='noopener,noreferrer')throw new Error('Переход')
      window.originalOpened=true
    }""")
    server.initial=sample
    page.goto(server.origin+'/#'+server.secret)
    page.locator('h1').filter(has_text='Ваша почта').first.wait_for()
    assert page.evaluate('''async()=>{const l=document.querySelector('link[rel=icon]');let im=new Image();im.src=l.href;await im.decode();return new DOMParser().parseFromString(decodeURIComponent(l.href.split(',')[1]),'image/svg+xml').rootElement.nodeName==='svg' && im.naturalWidth>0}''')
    assert '#' not in page.url
    result=[]
    def act(key,where=''):
        page.locator(where+'[data-act="'+key+'"]').first.click()
    def go(name):
        if name in ('privacy','access','health'):
            page.click('header [data-go=privacy]')
            if name=='access':page.click('main [data-go=access]')
            if name=='health':page.click('main [data-go=health]')
        else:
            if page.is_visible('#menu'):page.click('#menu')
            page.click('nav [data-go="'+name+'"]')
        assert page.locator('h1').count()==1
        assert 'Операция не завершилась' not in page.inner_text('#notice'), name
        assert page.locator('main[data-view='+name+']').count()==1
    def expand():
        page.evaluate('document.querySelectorAll("main details").forEach(d=>d.open=true)')
    def open_film():
        go('film')
        expand()
        assert not page.locator('main [data-act=edit]').count()
    def edit_trip():
        go('life')
        expand()
        act('edit','.jr-tools ')
    def check(view):
        page.evaluate('document.fonts.ready')
        info=page.evaluate(sweep) if sweep else {}
        info['view']=view
        info.update(page.evaluate('''()=>{
            const nodes=[...document.querySelectorAll('main *, header *, nav *, dialog *')].filter(e=>e.offsetWidth&&e.offsetHeight)
            const visible=nodes.filter(e=>[...e.childNodes].some(n=>n.nodeType===3&&n.textContent.trim()))
            const sizes=[...new Set(visible.map(e=>getComputedStyle(e).fontSize))].sort()
            const clipped=nodes.filter(e=>e.clientWidth>0 && e.scrollWidth-e.clientWidth>2 && !['INPUT','SELECT','TEXTAREA'].includes(e.tagName)).map(e=>[e.localName,e.className,e.scrollWidth-e.clientWidth]).slice(0,8)
            const hit=nodes.filter(e=>e.matches("button,summary") && (e.offsetWidth<40||e.offsetHeight<40)).map(e=>e.textContent.slice(0,20))
            const headings=[...document.querySelectorAll("main h1,main h2,main h3")].map(e=>Number(e.tagName[1]))
            return {sizes,clipped,hit,headings,skip:headings.some((v,i)=>i>0&&v-headings[i-1]>1),wide:document.documentElement.scrollWidth>innerWidth}
        }'''))
        result.append(info)
        if output and width in [1390,360]:
            page.screenshot(path=str(output/f'v5-{width}-{view}.png'),animations='disabled')
    check('year')
    check_share_menu(page,check)
    if desktop:check_wrapped_desktop(page)
    assert not page.locator('#lookup-input').count()
    page.click('.hx-service-link')
    check('services')
    assert page.is_visible('[data-act=service-mode][data-val=annual][aria-pressed=true]')
    page.click('[data-act=service-mode][data-val=annual]')
    check('annual-services')
    act('annual-sender')
    assert 'За 2026 год' in page.inner_text('dialog[open]')
    page.keyboard.press('Escape')
    page.click('[data-act=service-mode][data-val=recent]')
    act('service-type')
    check('category')
    act('sender')
    page.keyboard.press('Escape')
    page.click('[data-act=service-mode][data-val=confirmations]')
    check('confirmations')
    page.click('main [data-go=year]')
    if width in [1390,360]:
        # Выбор в меню запоминается отдельно для каждой страницы.
        page.click('main [data-go=taxi]')
        assert page.inner_text('h1')=='Такси'
        page.click('[data-act=cab-year][data-val="2025"]')
        go('orders')
        assert page.is_visible('[data-act=shop-year][data-val="2026"][aria-pressed=true]')
        page.click('[data-act=shop-year][data-val="2025"]')
        assert 'Wildberries' in page.inner_text('main')
        go('taxi')
        assert page.is_visible('[data-act=cab-year][data-val="2025"][aria-pressed=true]')
        go('year')
        page.click('main [data-go=orders]')
        assert page.inner_text('h1')=='Заказы'
        assert page.is_visible('[data-act=shop-year][data-val="2026"][aria-pressed=true]')
        page.click('[data-act=shop-year][data-val="2025"]')
        go('year')
        page.click('.wr-invite')
        page.wait_for_selector('.wr-cover')
        page.keyboard.press('ArrowRight')
        assert page.locator('.wr-mail').is_visible()
        page.keyboard.press('ArrowLeft')
        assert page.locator('.wr-cover').is_visible()
        page.click('.wr-segment[data-val=services]')
        page.click('[data-act=wr-jump][data-val=services]')
        assert page.is_visible('[data-act=service-mode][data-val=annual][aria-pressed=true]')
        go('wrapped')
        page.click('.wr-segment[data-val=everyday]')
        page.click('[data-act=wr-jump][data-val=taxi]')
        assert page.inner_text('main[data-view=taxi] h1')=='Такси'
        assert page.is_visible('[data-act=cab-year][data-val="2026"][aria-pressed=true]')
        go('wrapped')
        page.click('.wr-segment[data-val=shopping]')
        # У второго магазина есть уведомления без заказов. Для него не должно быть графика.
        assert page.locator('.wr-shopping .ev-spark>div').count()==12
        assert 'Яндекс Маркет' in page.inner_text('.wr-shopping')
        assert 'Ozon' not in page.inner_text('.wr-shopping')
        page.click('[data-act=wr-shopping]')
        assert page.inner_text('main[data-view=orders] h1')=='Заказы'
        assert page.is_visible('[data-act=shop-year][data-val="2026"][aria-pressed=true]')
        assert not page.locator('[data-act=cab-year]').count()
        assert page.evaluate('window.scrollY')==0
        go('wrapped')
        page.click('.wr-segment[data-val=culture]')
        genre=page.locator('[data-act=wr-genre]').first
        name=genre.get_attribute('data-val')
        genre.click()
        assert page.inner_text('.sh-categories [aria-pressed=true] span')==name
        go('wrapped')
        page.click('.wr-segment[data-val=money]')
        for i in range(page.locator('.wr-expense').count()):
            category=page.locator('.wr-expense').nth(i)
            amount=category.locator('.wr-line b').inner_text()
            grouped=category.get_attribute('aria-haspopup')=='dialog'
            category.click()
            if grouped:
                details=page.locator('dialog[open] [data-act=wr-expense-detail]')
                details.first.wait_for()
                assert details.count()>1
                amount=details.first.locator('b').inner_text()
                details.first.click()
                assert not page.is_visible('dialog[open]')
            assert page.inner_text('.bl-category-total .bl-total')==amount
            assert page.locator('.bl-ledger li').count()>0
            check('spending-'+str(i))
            act('clear-category')
            assert not page.locator('.bl-ledger').count()
            go('wrapped')
        page.click('.wr-segment[data-val=cover]')
        page.keyboard.press('Escape')
        page.wait_for_selector('.db-page')
        page.click('[data-act=sender-period][data-val=recent]')
        page.click('[data-act=sender-period][data-val=all]')
        act('sender')
        page.mouse.click(1,1)
        assert not page.is_visible('dialog')
        act('theme')
        page.wait_for_timeout(170)
        check('dark')
        act('theme')
        if page.is_visible('.db-pager'):
            start=page.locator('.db-bar:visible').first.get_attribute('data-val')
            page.click('.db-pager button[data-val="-1"]')
            assert page.locator('.db-bar:visible').first.get_attribute('data-val')!=start
            page.click('.db-pager button[data-val="1"]')
    assert page.locator('.db-bar').count()==19
    assert page.locator('.db-bar[aria-pressed=true]').count()==0
    page.click('[data-act=period][data-val="2025"]')
    assert page.locator('.db-bar').count()==12
    assert page.locator('.db-bar[aria-pressed=true]').count()==0
    check('months')
    page.click('[data-act=piece][data-val="2025-03"]')
    assert 'Март 2025' in page.inner_text('.db-summary')
    page.click('[data-act=flow][data-val=sent]')
    check('sent')
    page.click('.db-reset')
    cells=page.locator('.hx-cell')
    cells.first.hover()
    assert page.inner_text('#hx-day')==cells.first.get_attribute('data-hint')
    page.locator('.hx-grid').focus()
    page.keyboard.press('ArrowRight')
    assert page.inner_text('#hx-day')==cells.nth(7).get_attribute('data-hint')
    page.click('main [data-go=lists]')
    assert not page.locator('[data-act=unsubscribe]').count()
    stream=page.locator('.hx-stream').first
    fallback=stream.get_by_role('button',name='Отписаться в Почте',exact=True)
    example=stream.locator('.hx-example')
    assert fallback.get_attribute('data-val')==example.get_attribute('data-val')
    for button in (fallback,example):
        page.evaluate('window.originalOpened=false')
        button.click()
        assert page.evaluate('window.originalOpened') and not page.is_visible('dialog[open]')
    check('unsubscribe')
    act('keep-stream')
    assert page.locator('[data-act=keep-stream]').first.get_attribute('aria-pressed')=='true'
    act('keep-stream')
    assert page.locator('[data-act=keep-stream]').first.get_attribute('aria-pressed')=='false'
    old=page.locator('.hx-stream').count()
    act('keep-stream')
    page.click('[data-act=stream-scope][data-val=open]')
    assert page.locator('.hx-stream').count()==old-1
    if old>1:
        act('keep-stream')
        assert page.locator('[data-act=keep-stream]').first.get_attribute('aria-pressed')=='true'
        act('keep-stream')
        assert page.locator('[data-act=keep-stream]').first.get_attribute('aria-pressed')=='false'
    page.click('[data-act=stream-scope][data-val=""]')
    page.fill('#stream-search','zzz-no-result')
    assert not page.locator('.hx-stream').count()
    page.fill('#stream-search','')
    assert page.locator('.hx-stream').count()==old
    for name in ['life','film','money','subscriptions','lists','taxi','orders','health','access','privacy']:
        go(name)
        check(name)
        if name=='health': assert not page.locator('#lookup').count()
        if name=='access':
            assert page.input_value('#bodies')=='0' and not page.is_checked('#allTexts')
            page.fill('#token','local-test')
            for value,expected in [('0','Тексты запрашивать не будем'),('801','не больше 801'),
                                   (None,'все подходящие письма')]:
                if value is None:
                    page.check('#allTexts')
                    assert not page.is_visible('#bodies') and page.is_disabled('#bodies')
                else:
                    page.fill('#bodies',value)
                page.click('#connect [type=submit]')
                assert expected in page.inner_text('dialog')
                if value is None:
                    assert 'сохранение статуса' in page.inner_text('dialog') and 'PDF' in page.inner_text('dialog')
                page.click('dialog [data-act=back]')
            page.select_option('#scope','focus')
            assert not page.is_visible('#allTexts') and not page.is_checked('#allTexts')
            assert page.is_enabled('#bodies') and page.input_value('#bodies')=='0'
            page.fill('#token','')
            for topic,word in [('plans','Ozon Premium'),('shows','театр'),('orders','заказ отменён'),
                               ('taxi','отчёт о поездке'),('life','itinerary')]:
                page.select_option('#topic',topic)
                terms=page.input_value('#queries').splitlines()
                assert word in terms and 1<=len(terms)<=50 and len(set(terms))==len(terms)
            page.fill('#queries','Моя выборка')
            assert page.input_value('#topic')=='custom'
            page.select_option('#topic','year')
            page.select_option('#topic','custom')
            assert page.input_value('#queries')=='Моя выборка'
            assert page.input_value('#bodies')=='0'
            page.select_option('#topic','plans')
            check('topics')
        if name=='orders':
            assert page.inner_text('h1')=='Заказы'
            assert not page.locator('[data-act=cab-month]').count()
        if name=='taxi':
            assert page.inner_text('h1')=='Такси'
            assert not page.locator('[data-act=shop-year]').count()
            assert not page.locator('nav [data-go=health]').count()
            page.locator('[data-act=cab-month]:enabled').first.click()
            assert page.locator('[data-act=cab-month][aria-pressed=true]').count()==1
            page.click('.ev-list summary')
            assert page.locator('.ev-ride').count()
            page.locator('[data-act=cab-class]').nth(1).click()
            assert page.locator('.ev-ride').count() and page.locator('[data-act=cab-class]').nth(1).get_attribute('aria-pressed')=='true'
            check('cab-month')
            page.locator('[data-act=cab-month][data-val=""]').first.click()
        if width in [1390,360] and name=='life':
            page.locator('.jr-place[data-act=journey-city]').first.click()
            check('city')
            page.locator('[data-act=journey-city][data-val=""]').first.click()
        if width in [1390,360] and name=='money':
            march=page.locator('[data-month="2026-03"]')
            march.click()
            assert march.get_attribute('aria-pressed')=='true'
            check('march')
            act('csv')
            with page.expect_download() as file:act('ok','dialog ')
            rows=file.value.path().read_text().splitlines()
            assert len(rows)>1 and all('2026-03-' in line for line in rows[1:])
            march.click()
            assert march.get_attribute('aria-pressed')=='false'
        expand()
        if name=='film':assert not page.locator('main [data-act=edit]').count()
        check(name+'-all')
    if width in [1390,360]:
        open_film()
        page.evaluate('window.originalOpened=false')
        act('letter','.sh-actions ')
        assert page.evaluate('window.originalOpened') and not page.is_visible('dialog[open]')
        edit_trip()
        page.select_option('#mark','star')
        page.fill('#memo','<img src=x onerror=alert(1)>')
        act('ok')
        assert page.locator('main img').count()==0
        go('privacy')
        act('save','main ')
        for sel in ['#pass','#repeat']:page.fill(sel,'local-test-phrase')
        with page.expect_download() as item:act('ok')
        backup=item.value.path().read_bytes()
        assert 'Северный'.encode() not in backup
        act('clear','main ')
        act('ok')
        act('restore')
        page.set_input_files('#copy',{'name':'demo.lens','mimeType':'application/octet-stream','buffer':backup})
        page.fill('#pass','local-test-phrase')
        act('ok')
        page.wait_for_selector('.db-bars')
        open_film()
        assert not page.locator('[data-act=letter]:visible').count()
        edit_trip()
        assert page.input_value('#mark')=='star'
        assert page.input_value('#memo')=='<img src=x onerror=alert(1)>'
        assert not page.locator('dialog img').count()
        act('back')
        go('money')
        act('csv')
        with page.expect_download() as item:act('ok')
        assert 'Дата оплаты' in item.value.path().read_text()
        go('subscriptions')
        page.evaluate('document.querySelectorAll("main details").forEach(d=>d.open=true)')
        act('calendar')
        with page.expect_download() as item:act('ok')
        assert '20261218' in item.value.path().read_text()
        go('health')
        act('medical')
        def local(records):
            page.set_input_files('#files',{'name':'example.json','mimeType':'application/json','buffer':json.dumps(records).encode()})
            page.click('#local button')
        local(demo(2025,True))
        page.wait_for_selector('dialog[open]')
        act('ok')
        page.wait_for_selector('.hx-medhead')
        check('medical')
        assert not page.is_visible('nav [data-go=money]')
        page.click('.db-more > summary')
        act('edit','#results ')
        page.select_option('#mark','doctor')
        act('ok')
        act('doctor')
        assert 'clinic' not in page.inner_text('dialog pre')
        act('back')
        go('access')
        page.click('[data-act=mode][data-val=general]')
        local(demo(2025))
        page.wait_for_selector('dialog[open]')
        act('ok')
        page.wait_for_selector('.db-bars')
        open_film()
        edit_trip()
        page.select_option('#mark','star')
        act('ok')
        go('access')
        local(demo(2025))
        page.check('#carry')
        act('ok')
        open_film()
        edit_trip()
        assert page.input_value('#mark')=='star'
        act('back')
        go('access')
        for stop in [True,False]:
            page.select_option('#scope','focus')
            page.fill('#token','local-test')
            act('check')
            page.wait_for_selector('#folderLabel')
            page.select_option('#folder','box')
            assert not page.is_visible('#themes')
            page.click('#connect [type=submit]')
            act('ok')
            if stop:
                act('stop')
                page.wait_for_selector('#connect')
            else:
                page.wait_for_selector('#carry')
                act('ok')
                page.wait_for_selector('.db-bars')
                assert 'только выбранные письма' in page.inner_text('main').lower()
                assert 'В обзоре только выбранные письма' in page.inner_text('.coverage-warning')
    assert not errors,errors[:3]
    assert not page.evaluate('localStorage.length||sessionStorage.length')
    page.close()
    return result

def run():
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',type=Path)
    parser.add_argument('--sweep',type=Path)
    parser.add_argument('--sizes',default='1390,360,768,1024,390,930,320')
    args=parser.parse_args()
    output=args.output
    sweep=args.sweep.read_text() if args.sweep else ''
    result=[]
    with App(api=TestSource) as server,sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        thread=threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            check_corrections(browser,output)
            check_reload(browser)
            for i,width in enumerate(map(int,args.sizes.split(','))):
                result+=walkthrough(browser,server,width,output,sweep,desktop=i==0)
                if output:(output/'v5-layout.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
                print(width,'готово',flush=True)
        finally:
            server.shutdown()
            thread.join()
            browser.close()
    print('Проверено состояний',len(result))
    flags=['overflow','gaps','clipped','hit','contrast','skip','wide']
    for k in flags:
        bad=[r for r in result if r.get(k)]
        if bad:print(k,len(bad),[(r.get('w'),r['view'],str(r[k])[:150]) for r in bad[:3]])
    assert not any(r.get(k) for r in result for k in flags)

if __name__=='__main__': run()
