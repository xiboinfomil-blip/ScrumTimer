"""Local activities on the main screen; API traffic is mocked and never reaches Neon."""
import os
from copy import deepcopy

from playwright.sync_api import expect, sync_playwright
from browser_bootstrap import install_browser_bootstrap
from postponement_smoke import TEAM_ID, WorkspaceMock, saved

BASE = os.environ.get('BROWSER_TEST_URL', 'http://localhost:3000').rstrip('/')


def setup(browser, width, height, blocked=False, motion='reduce', people=2):
    context = browser.new_context(viewport={'width': width, 'height': height}, reduced_motion=motion, service_workers='block')
    bootstrap = install_browser_bootstrap(context)
    if blocked:
        context.add_init_script("""(() => {
            const original = Storage.prototype.setItem;
            Storage.prototype.setItem = function(key, value) {
                if (key.startsWith('standup.local-meter.v1.')) throw new Error('Storage unavailable');
                return original.call(this, key, value);
            };
        })()""")
    db = WorkspaceMock()
    db.daily = deepcopy(db.meter)
    if people > 2:
        db.team['roster'] = [{'id': f'p{i}', 'name': f'Personne {i}', 'present': True, 'mood': None, 'moodUpdatedAt': None} for i in range(people)]
    else:
        db.team['roster'].append({'id': 'charlie', 'name': 'Charlie', 'present': False, 'mood': None, 'moodUpdatedAt': None})
    context.route('**/api/**', db.api)
    context.route('**/mood-meters/catalog.json', lambda route: route.fulfill(json={'remote': True}))
    return context, bootstrap, db, context.new_page()


def enter_mood(page):
    page.get_by_role('button', name='Continuer vers les humeurs', exact=True).click()
    page.wait_for_url('**/mood*', timeout=15000)


def show_people(page, width):
    if width < 800:
        page.get_by_role('button', name='Humeurs de l’équipe', exact=True).click()
    expect(page.locator('.checkin-person').first).to_be_visible()


def row_for(page, name):
    row = page.locator('.checkin-person').filter(has=page.get_by_title(name, exact=True))
    pagination = page.locator('.checkin-list').locator('..')
    previous = pagination.get_by_role('button', name='Page précédente', exact=True)
    next_page = pagination.get_by_role('button', name='Page suivante', exact=True)
    page.wait_for_function("""() => new Promise(resolve => {
        let last = '', stable = 0;
        const check = () => {
            const list = document.querySelector('.checkin-list');
            const parent = list?.parentElement;
            const value = list && JSON.stringify([list.clientWidth, list.clientHeight,
                ...[...list.children].map(row => [row.getBoundingClientRect().height, row.textContent]),
                parent?.querySelector('nav')?.textContent]);
            stable = value && value === last ? stable + 1 : 0;
            last = value;
            if (stable >= 3) resolve(true); else requestAnimationFrame(check);
        };
        requestAnimationFrame(check);
    })""")
    enabled = lambda locator: locator.evaluate_all('buttons => buttons.some(button => !button.disabled)')
    for _ in range(100):
        if not enabled(previous):
            break
        previous.click()
    else:
        raise AssertionError('Could not reach the first page')
    for _ in range(100):
        if row.count():
            break
        assert enabled(next_page), f'{name} not found'
        next_page.click()
    else:
        raise AssertionError(f'{name} not found after 100 pages')
    expect(row).to_be_visible()
    return row


def assert_row_fits(row, width, height, meter):
    assert row.evaluate("""row => {
        const bounds = row.getBoundingClientRect();
        const list = row.closest('.checkin-list').getBoundingClientRect();
        return [...row.querySelectorAll('strong, button, input')].every(element => {
            const rect = element.getBoundingClientRect();
            return rect.top >= bounds.top - 1 && rect.bottom <= bounds.bottom + 1 &&
              rect.left >= bounds.left - 1 && rect.right <= bounds.right + 1 &&
              rect.top >= list.top - 1 && rect.bottom <= list.bottom + 1;
        });
    }"""), (width, height, meter, 'check-in controls clipped')


def run(browser, width, height, blocked=False):
    context, bootstrap, db, page = setup(browser, width, height, blocked)
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    db.team['roster'][0]['mood'] = 3
    db.team['roster'][0]['moodUpdatedAt'] = '2026-12-03T08:00:00.000Z'
    try:
        page.goto(BASE + '/participants')
        saved(page)
        select = page.locator('#team-activity')
        expect(select).to_be_enabled()
        select.select_option('rose')
        if blocked:
            expect(page.locator('#participants-page').get_by_role('alert')).to_contain_text('Stockage indisponible')
        enter_mood(page)
        panel = page.locator('[data-activity-meter="rose"]')
        expect(panel).to_be_visible()
        expect(page.locator('#default-mood-meter')).to_have_count(0)
        expect(page.locator('#meter-catalogue-select')).to_have_count(0)
        show_people(page, width)
        alice = row_for(page, 'Alice')
        expect(alice.get_by_role('button', name='Humeur 2 pour Alice')).to_have_count(0)
        assert_row_fits(alice, width, height, 'rose')
        alice.get_by_role('button', name='🌹 Réussite pour Alice', exact=True).click()
        alice.get_by_role('textbox', name='Précision pour Alice').fill('Victoire')
        alice.get_by_role('button', name='🌵 Difficulté pour Alice', exact=True).click()
        alice.get_by_role('textbox', name='Précision pour Alice').fill('Obstacle')
        alice.get_by_role('button', name='🌹 Réussite pour Alice', exact=True).click()
        expect(alice.get_by_role('textbox', name='Précision pour Alice')).to_have_value('Victoire')
        alice.get_by_role('button', name='🌵 Difficulté pour Alice', exact=True).click()
        expect(alice.get_by_role('textbox', name='Précision pour Alice')).to_have_value('Obstacle')
        page.get_by_role('link', name='Retour aux participants').click()
        page.get_by_role('button', name='Aperçu des activités', exact=True).click()
        preview = page.get_by_role('dialog', name='Aperçu des activités')
        preview.get_by_role('button', name='Choisir au hasard', exact=True).click()
        page.get_by_role('dialog', name='Changer d’activité ?').get_by_role('button', name='Annuler', exact=True).click()
        preview.get_by_role('button', name='Fermer', exact=True).click()
        expect(select).to_have_value('rose')
        select.select_option('traffic')
        page.get_by_role('dialog', name='Changer d’activité ?').get_by_role('button', name='Annuler', exact=True).click()
        expect(select).to_have_value('rose')
        select.select_option('traffic')
        page.get_by_role('dialog', name='Changer d’activité ?').get_by_role('button', name='Changer', exact=True).click()
        enter_mood(page)
        expect(page.locator('[data-activity-meter="traffic"]')).to_be_visible()
        show_people(page, width)
        next_button = page.get_by_role('button', name='Continuer vers le minuteur', exact=True)
        expect(next_button).to_be_disabled()
        for name, choice in [('Alice', '🟢 Prêt'), ('Bob', '🔴 Bloqué')]:
            row = row_for(page, name)
            row.get_by_role('button', name=f'{choice} pour {name}', exact=True).click()
            expect(row.get_by_role('button', name=f'{choice} pour {name}', exact=True)).to_have_attribute('aria-pressed', 'true')
            if name == 'Alice':
                expect(next_button).to_be_disabled()
        expect(next_button).to_be_enabled()
        if blocked:
            expect(page.get_by_role('alert').first).to_contain_text('Stockage indisponible')
        if not blocked:
            page.reload()
            show_people(page, width)
        for name, choice in [('Alice', '🟢 Prêt'), ('Bob', '🔴 Bloqué')]:
            row = row_for(page, name)
            expect(row.get_by_role('button', name=f'{choice} pour {name}', exact=True)).to_have_attribute('aria-pressed', 'true')
            expect(row.get_by_role('button', name=f'Humeur 2 pour {name}', exact=True)).to_have_count(0)
        expect(page.locator('[aria-label="Feu tricolore de Charlie"]')).to_have_count(0)
        saved(page)
        page.get_by_role('button', name='Continuer vers le minuteur', exact=True).click()
        expect(page.locator('#timer-page')).to_be_visible()
        if width < 1100:
            page.get_by_role('button', name='Pense-bête & humeur', exact=True).click()
        results = page.get_by_test_id('local-meter-results')
        expect(results.get_by_text('Feu tricolore', exact=True)).to_be_visible()
        results.locator('summary').click()
        expect(results.get_by_text('Alice · 🟢 Prêt', exact=True)).to_be_visible()
        expect(results.get_by_text('Bob · 🔴 Bloqué', exact=True)).to_be_visible()
        if blocked:
            expect(results.get_by_role('alert')).to_contain_text('stockage indisponible')
        if not blocked:
            page.reload()
            expect(page.locator('#timer-page')).to_be_visible()
            if width < 1100:
                page.get_by_role('button', name='Pense-bête & humeur', exact=True).click()
            expect(page.get_by_test_id('local-meter-results')).to_contain_text('Feu tricolore')
        if width < 1100:
            page.get_by_role('button', name='Minuteur', exact=True).click()
        page.locator('#next-button').click()
        page.locator('#next-button').click()
        expect(page.get_by_role('region', name='Point quotidien du jour', exact=True)).to_be_visible()
        assert len(db.rounds) == 1
        assert {person['id'] for person in db.rounds[0]['people']} == {'alice', 'bob'}
        assert all(person['mood'] is None and person['meterTitle'] is None for person in db.rounds[0]['people'])
        assert db.team['roster'][0]['mood'] == 3
        assert not db.unexpected and not errors, (db.unexpected, errors)
        bootstrap.assert_no_unexpected_api()
        print(f'PASS local activity and timer results {width}x{height}, storage blocked={blocked}')
    finally:
        context.close()


def meter_layouts(browser, width, height):
    context, bootstrap, db, page = setup(browser, width, height)
    try:
        for meter, count in [('colors', 5), ('thermometer', 5), ('emoji', 5), ('volume', 4),
                             ('weather', 5), ('battery', 4), ('drinks', 5), ('expressions', 5),
                             ('soundtrack', 5), ('traffic', 3), ('plate', 4), ('mindset', 4), ('rose', 3)]:
            page.goto(BASE + '/participants')
            select = page.locator('#team-activity')
            expect(select).to_be_enabled()
            select.select_option(meter)
            page.goto(BASE + '/mood')
            panel = page.locator(f'[data-activity-meter="{meter}"]')
            expect(panel).to_be_visible()
            expect(panel.get_by_role('listitem')).to_have_count(count)
            expect(page.locator('#meter-catalogue-select')).to_have_count(0)
            if width < 800:
                panel.get_by_role('button', name='Renseigner les réponses').click()
                expect(page.locator('.checkin-person').first).to_be_visible()
            else:
                expect(panel.get_by_role('button', name='Renseigner les réponses')).to_be_hidden()
                show_people(page, width)
            row = row_for(page, 'Alice')
            expect(row.get_by_role('button', name='Humeur 2 pour Alice')).to_have_count(0)
            buttons = row.locator(f'[data-activity-choices="{meter}"]').get_by_role('button')
            expect(buttons).to_have_count(count)
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (width, meter)
            assert_row_fits(row, width, height, meter)
            for button in buttons.all():
                assert button.inner_text().strip() == button.get_attribute('aria-label').removesuffix(' pour Alice')
                button.scroll_into_view_if_needed()
                box = button.bounding_box()
                assert box and box['width'] >= 44 and box['height'] >= 44, (width, meter, box)
                assert box['x'] >= 0 and box['x'] + box['width'] <= width + 1, (width, meter, box)
                assert button.evaluate("""button => button.scrollWidth <= button.clientWidth &&
                    button.scrollHeight <= button.clientHeight"""), (width, meter, button.inner_text())
            if meter == 'thermometer':
                buttons.first.click()
                row_for(page, 'Bob').locator('[data-activity-choices="thermometer"]').get_by_role('button').first.click()
                if width < 800:
                    page.get_by_role('button', name='Activité', exact=True).click()
                expect(panel.locator('[data-temperature-markers] span')).to_have_count(2)
                panel.get_by_role('button', name='Effacer les réponses du jour').click()
                page.get_by_role('dialog', name='Effacer les réponses ?').get_by_role('button', name='Effacer', exact=True).click()
                expect(panel.locator('[data-temperature-markers] span')).to_have_count(0)
        assert not db.unexpected, db.unexpected
        bootstrap.assert_no_unexpected_api()
        print(f'PASS activity layouts {width}x{height}')
    finally:
        context.close()


def preview_shuffle(browser, width, height, motion):
    context, bootstrap, db, page = setup(browser, width, height, motion=motion)
    try:
        page.goto(BASE + '/participants')
        select = page.locator('#team-activity')
        expect(select).to_be_enabled()
        page.get_by_role('button', name='Aperçu des activités', exact=True).click()
        dialog = page.get_by_role('dialog', name='Aperçu des activités')
        cards = dialog.locator('[data-activity-id]')
        expect(cards).to_have_count(13)
        assert cards.evaluate_all("""cards => cards.every(card => {
            const button = card.querySelector('button');
            const descriptions = button.getAttribute('aria-describedby').split(' ');
            return descriptions.length === 2 && descriptions.every(id => document.getElementById(id)?.textContent.trim()) &&
              document.getElementById(descriptions[1]).children.length >= 3;
        })""")
        weather = dialog.get_by_role('button', name='Choisir Météo du jour', exact=True)
        expect(weather).to_have_accessible_description('Décrivez votre journée comme une météo. ☀️ Soleil ☁️ Nuage 🌧️ Pluie ⛈️ Orage 🌫️ Brouillard')
        weather.click()
        before = cards.evaluate_all('nodes => nodes.map(node => node.dataset.activityId)')
        dialog.get_by_role('button', name='Choisir au hasard', exact=True).click()
        if motion == 'no-preference':
            expect(dialog.get_by_role('status')).to_have_text('Le hasard mélange les activités…')
            page.wait_for_function("""before => JSON.stringify([...document.querySelectorAll('[data-activity-id]')].map(e => e.dataset.activityId)) !== JSON.stringify(before)""", arg=before)
        expect(dialog.get_by_role('status')).to_contain_text('Activité choisie :', timeout=10000)
        assert dialog.get_by_role('button', pressed=True).get_attribute('aria-label') != 'Choisir Météo du jour'
        title = dialog.get_by_role('status').inner_text().split(': ', 1)[1]
        dialog.get_by_role('button', name='Fermer', exact=True).click()
        expect(select).to_have_value('random')
        page.reload()
        expect(page.get_by_text('Aujourd’hui :', exact=False)).to_contain_text(title)
        if motion == 'no-preference':
            page.get_by_role('button', name='Aperçu des activités', exact=True).click()
            dialog.get_by_role('button', name='Choisir au hasard', exact=True).click()
            expect(dialog.get_by_role('status')).to_have_text('Le hasard mélange les activités…')
            dialog.get_by_role('button', name='Fermer', exact=True).click()
            page.wait_for_timeout(3000)
            expect(page.get_by_text('Aujourd’hui :', exact=False)).to_contain_text(title)
        else:
            enter_mood(page)
            expect(page.locator('#local-meter-title')).to_have_text(title)
        assert not db.unexpected, db.unexpected
        bootstrap.assert_no_unexpected_api()
        print(f'PASS preview and shuffle {width}x{height} {motion}')
    finally:
        context.close()


def pagination(browser):
    context, bootstrap, db, page = setup(browser, 320, 568, people=7)
    try:
        page.goto(BASE + '/participants')
        expect(page.locator('#team-activity')).to_be_enabled()
        page.locator('#team-activity').select_option('traffic')
        enter_mood(page)
        show_people(page, 320)
        for i in range(7):
            name = f'Personne {i}'
            row_for(page, name).get_by_role('button', name=f'🟢 Prêt pour {name}', exact=True).click()
        for i in range(7):
            name = f'Personne {i}'
            expect(row_for(page, name).get_by_role('button', name=f'🟢 Prêt pour {name}', exact=True)).to_have_attribute('aria-pressed', 'true')
        assert not db.unexpected, db.unexpected
        bootstrap.assert_no_unexpected_api()
        print('PASS activity response pagination 320x568')
    finally:
        context.close()


def readiness_retry(browser, blocked=False):
    context, bootstrap, db, page = setup(browser, 320, 568, blocked=blocked)
    failing = [True]
    def daily(route):
        if failing[0]:
            route.fulfill(status=503, json={'error': 'Indisponible'})
        else:
            route.fallback()
    context.route('**/api/daily-meter', daily)
    try:
        page.goto(BASE + '/participants')
        expect(page.locator('#team-activity')).to_be_enabled()
        page.locator('#team-activity').select_option('rose' if blocked else 'traffic')
        enter_mood(page)
        show_people(page, 320)
        row = row_for(page, 'Alice')
        choice = '🌹 Réussite' if blocked else '🟢 Prêt'
        expect(row.get_by_role('button', name=f'{choice} pour Alice')).to_be_enabled()
        assert not any(path == '/api/daily-meter' for path, _ in db.requests)
        assert_row_fits(row, 320, 568, 'activity with readiness error')
        assert not db.unexpected, db.unexpected
        bootstrap.assert_no_unexpected_api()
        print(f'PASS activity does not depend on daily mood service, storage blocked={blocked}')
    finally:
        context.close()


def original_flow(browser):
    context, bootstrap, db, page = setup(browser, 1366, 768)
    try:
        page.goto(BASE + '/participants')
        expect(page.locator('#team-activity')).to_have_value('none')
        enter_mood(page)
        show_people(page, 1366)
        next_button = page.get_by_role('button', name='Continuer vers le minuteur', exact=True)
        expect(next_button).to_be_disabled()
        row_for(page, 'Alice').get_by_role('button', name='Humeur 2 pour Alice').click()
        expect(next_button).to_be_disabled()
        row_for(page, 'Bob').get_by_role('button', name='Humeur 4 pour Bob').click()
        expect(next_button).to_be_enabled()
        next_button.click()
        expect(page.locator('#timer-page')).to_be_visible()
        page.locator('#next-button').click()
        page.locator('#next-button').click()
        expect(page.get_by_role('region', name='Point quotidien du jour', exact=True)).to_be_visible()
        assert {person['id']: person['mood'] for person in db.rounds[0]['people']} == {'alice': 2, 'bob': 4}
        assert not db.unexpected, db.unexpected
        bootstrap.assert_no_unexpected_api()
        print('PASS original mood check-in and report')
    finally:
        context.close()


def original_selection(browser, locked=False, raced=False, assigned=True):
    context, bootstrap, db, page = setup(browser, 1366, 768)
    db.remote = True
    db.meter = {'meterId': 'deck-1234567890abcdef1234', 'title': 'Même baromètre'}
    db.daily = deepcopy(db.meter) if assigned else None
    if locked:
        db.team['roster'][0]['mood'] = 2
    writes = []
    def daily(route):
        if route.request.method in ('POST', 'PATCH'):
            writes.append((route.request.method, deepcopy(route.request.post_data_json)))
            if raced:
                route.fulfill(status=409, json={'error': 'locked'})
                return
            db.daily = writes[-1][1]
        route.fulfill(json={'day': db.day, 'meter': deepcopy(db.daily)})
    context.route('**/api/daily-meter', daily)
    try:
        page.goto(BASE + '/participants')
        select = page.locator('#team-activity')
        expect(select).to_be_enabled()
        select.select_option('original')
        enter_mood(page)
        if locked or raced:
            expect(page.locator('#daily-meter-note')).to_contain_text('déjà verrouillé')
            expect(page.locator('#meter-catalogue-select')).to_have_value('0')
            assert db.daily == db.meter
            assert len(writes) == (1 if raced else 0)
        else:
            expect(page.locator('#default-mood-meter')).to_be_visible()
            expect(page.locator('#meter-catalogue-select')).to_have_value('-2')
            assert writes == [('PATCH' if assigned else 'POST', {'meterId': 'original', 'title': 'Baromètre original'})]
        assert not db.unexpected, db.unexpected
        bootstrap.assert_no_unexpected_api()
        print(f'PASS original selection with remote catalogue, locked={locked}, race={raced}, assigned={assigned}')
    finally:
        context.close()


def legacy_recovery(browser):
    context, bootstrap, db, page = setup(browser, 1366, 768)
    try:
        page.goto(BASE + '/mood')
        show_people(page, 1366)
        for name, mood in [('Alice', 2), ('Bob', 4)]:
            row_for(page, name).get_by_role('button', name=f'Humeur {mood} pour {name}').click()
        saved(page)
        page.get_by_role('button', name='Continuer vers le minuteur').click()
        expect(page.locator('#timer-page')).to_be_visible()
        page.locator('#start-button').click()
        page.locator('#start-button').click()
        first = page.locator('#speaker-name').inner_text()
        page.evaluate("""({id, day}) => {
            const key = 'standup.timer.tab.v1:' + id;
            const checkpoint = JSON.parse(sessionStorage.getItem(key));
            delete checkpoint.activity;
            sessionStorage.setItem(key, JSON.stringify(checkpoint));
            localStorage.setItem('standup.local-meter.v1.' + id, JSON.stringify({
                preference: 'traffic', day, meter: 'traffic',
                answers: {alice: {choice: 0, text: ''}}
            }));
        }""", {'id': TEAM_ID, 'day': db.day})
        for _ in range(2):
            page.reload()
            expect(page.locator('#timer-page')).to_be_visible()
            expect(page.locator('#speaker-name')).to_have_text(first)
            expect(page.locator('#speaker-mood')).to_be_visible()
            assert page.evaluate("""id => !('activity' in JSON.parse(sessionStorage.getItem('standup.timer.tab.v1:' + id)))""", TEAM_ID)
        page.locator('#next-button').click()
        expect(page.locator('#speaker-name')).not_to_have_text(first)
        page.reload()
        expect(page.locator('#timer-page')).to_be_visible()
        page.locator('#next-button').click()
        expect(page.get_by_role('region', name='Point quotidien du jour', exact=True)).to_be_visible()
        assert {person['id']: person['mood'] for person in db.rounds[0]['people']} == {'alice': 2, 'bob': 4}
        assert not db.unexpected, db.unexpected
        bootstrap.assert_no_unexpected_api()
        print('PASS legacy checkpoint recovery and numeric report with incomplete local activity')
    finally:
        context.close()


def legacy_postponed(browser, resume_page=False):
    context, bootstrap, db, page = setup(browser, 1366, 768)
    try:
        page.goto(BASE + '/mood')
        show_people(page, 1366)
        for name, mood in [('Alice', 2), ('Bob', 4)]:
            row_for(page, name).get_by_role('button', name=f'Humeur {mood} pour {name}').click()
        saved(page)
        page.get_by_role('button', name='Continuer vers le minuteur').click()
        expect(page.locator('#timer-page')).to_be_visible()
        saved(page)
        db.team['roster'][1].update({'mood': None, 'moodUpdatedAt': None, 'moodSlide': None})
        page.evaluate("""({id, day}) => {
            const key = 'standup.timer.tab.v1:' + id;
            const checkpoint = JSON.parse(sessionStorage.getItem(key));
            const context = JSON.parse(checkpoint.context);
            Object.assign(context.roster.find(person => person.id === 'bob'), {mood: null, moodUpdatedAt: null, moodSlide: null});
            checkpoint.context = JSON.stringify(context);
            checkpoint.postponed = ['bob'];
            Object.assign(checkpoint.timer.people.find(person => person.id === 'bob'), {mood: null, moodUpdatedAt: null, moodSlide: null, postponed: true});
            checkpoint.timer.activeId = 'alice';
            delete checkpoint.activity;
            sessionStorage.setItem(key, JSON.stringify(checkpoint));
            localStorage.setItem('standup.local-meter.v1.' + id, JSON.stringify({
                preference: 'traffic', day, meter: 'traffic',
                answers: {alice: {choice: 0, text: ''}}
            }));
        }""", {'id': TEAM_ID, 'day': db.day})
        page.reload()
        expect(page.locator('#speaker-name')).to_have_text('Alice')
        if resume_page:
            page.goto(BASE + '/mood?team=' + TEAM_ID + '&resume=timer')
            expect(page.locator('#default-mood-meter')).to_be_visible()
            row_for(page, 'Bob').get_by_role('button', name='Humeur 3 pour Bob').click()
            saved(page)
            page.get_by_role('button', name='Reprendre le tour en cours').click()
        else:
            page.get_by_role('button', name='En attente', exact=True).click()
            dialog = page.get_by_role('dialog', name='Un instant pour votre humeur')
            dialog.get_by_role('button', name='Humeur 3 pour Bob').click()
            saved(page)
            dialog.get_by_role('button', name='Revenir au tour').click()
        expect(page.locator('#speaker-name')).to_have_text('Alice')
        page.reload()
        expect(page.locator('#speaker-name')).to_have_text('Alice')
        assert page.evaluate("""id => !('activity' in JSON.parse(sessionStorage.getItem('standup.timer.tab.v1:' + id)))""", TEAM_ID)
        page.locator('#next-button').click()
        expect(page.locator('#speaker-name')).to_have_text('Bob')
        page.locator('#next-button').click()
        expect(page.get_by_role('region', name='Point quotidien du jour', exact=True)).to_be_visible()
        assert {person['id']: person['mood'] for person in db.rounds[0]['people']} == {'alice': 2, 'bob': 3}
        assert not db.unexpected, db.unexpected
        bootstrap.assert_no_unexpected_api()
        print(f'PASS legacy postponed mood and report, resume page={resume_page}')
    finally:
        context.close()


def invalidation(browser):
    context, bootstrap, db, page = setup(browser, 1366, 768)
    try:
        page.goto(BASE + '/participants')
        expect(page.locator('#team-activity')).to_be_enabled()
        page.locator('#team-activity').select_option('traffic')
        enter_mood(page)
        show_people(page, 1366)
        for name in ['Alice', 'Bob']:
            row_for(page, name).get_by_role('button', name=f'🟢 Prêt pour {name}').click()
        page.get_by_role('button', name='Continuer vers le minuteur').click()
        expect(page.locator('#timer-page')).to_be_visible()
        expect(page.get_by_role('navigation', name='Navigation du point quotidien').get_by_role('link', name='Minuteur')).to_be_visible()
        page.goto(BASE + '/mood')
        show_people(page, 1366)
        row_for(page, 'Alice').get_by_role('button', name='🔴 Bloqué pour Alice').click()
        page.goto(BASE + '/timer')
        page.wait_for_url('**/mood*')
        expect(page.get_by_role('button', name='Continuer vers le minuteur')).to_be_enabled()
        assert not db.unexpected, db.unexpected
        bootstrap.assert_no_unexpected_api()
        print('PASS changed activity answer invalidates the prepared lineup')
    finally:
        context.close()


def new_round_clears_answers(browser):
    context, bootstrap, db, page = setup(browser, 1366, 768)
    try:
        page.goto(BASE + '/participants')
        expect(page.locator('#team-activity')).to_be_enabled()
        page.locator('#team-activity').select_option('traffic')
        enter_mood(page)
        row_for(page, 'Alice').get_by_role('button', name='🟢 Prêt pour Alice').click()
        saved(page)
        page.get_by_role('button', name='Réglages et outils').click()
        page.get_by_role('menuitem', name='Nouveau bilan').click()
        page.get_by_role('dialog', name='Commencer un nouveau bilan ?').get_by_role('button', name='Recommencer').click()
        page.wait_for_url('**/participants*')
        enter_mood(page)
        expect(row_for(page, 'Alice').get_by_role('button', name='🟢 Prêt pour Alice')).to_have_attribute('aria-pressed', 'false')
        assert not db.unexpected, db.unexpected
        bootstrap.assert_no_unexpected_api()
        print('PASS new round clears local activity answers')
    finally:
        context.close()


def long_name_layout(browser, width, height):
    context, bootstrap, db, page = setup(browser, width, height)
    name = 'Une personne au nom particulièrement long ' + 'X' * 18
    db.team['roster'][0]['name'] = name
    try:
        page.goto(BASE + '/participants')
        expect(page.locator('#team-activity')).to_be_enabled()
        page.locator('#team-activity').select_option('rose')
        enter_mood(page)
        show_people(page, width)
        row = row_for(page, name)
        expect(row.get_by_role('button', name=f'Humeur 2 pour {name}')).to_have_count(0)
        assert_row_fits(row, width, height, 'rose with long name')
        row.get_by_role('button', name=f'🌹 Réussite pour {name}').click()
        row.get_by_role('textbox', name=f'Précision pour {name}').fill('Victoire')
        assert not db.unexpected, db.unexpected
        bootstrap.assert_no_unexpected_api()
        print(f'PASS long-name activity layout {width}x{height}')
    finally:
        context.close()


def cross_tab_switch(browser):
    context, bootstrap, db, page = setup(browser, 1366, 768)
    other = context.new_page()
    try:
        page.goto(BASE + '/mood')
        expect(page.locator('#default-mood-meter')).to_be_visible()
        other.goto(BASE + '/participants')
        select = other.locator('#team-activity')
        expect(select).to_be_enabled()
        select.select_option('weather')
        expect(page.locator('[data-activity-meter="weather"]')).to_be_visible()
        expect(page.locator('#default-mood-meter')).to_have_count(0)
        select.select_option('none')
        expect(page.locator('#default-mood-meter')).to_be_visible()
        expect(page.locator('[data-activity-choices]')).to_have_count(0)
        assert not db.unexpected, db.unexpected
        bootstrap.assert_no_unexpected_api()
        print('PASS activity replacement and restoration across tabs')
    finally:
        context.close()


def creation(browser):
    context, bootstrap, db, page = setup(browser, 1366, 768)
    context.route('**/api/jira', lambda route: route.fulfill(json={'configured': False, 'connected': False}))
    def teams(route):
        if route.request.method == 'POST':
            route.fulfill(json={'teams': [{'id': TEAM_ID, 'name': 'Nouvelle équipe', 'memberCount': 2}], 'activeTeamId': TEAM_ID})
        else:
            route.fallback()
    context.route('**/api/teams', teams)
    try:
        page.goto(BASE + '/teams')
        page.get_by_role('button', name='Ajouter une nouvelle équipe', exact=True).click()
        page.locator('#new-team-name').fill('Nouvelle équipe')
        page.locator('#new-team-meter').select_option('weather')
        page.get_by_role('button', name='Créer l’équipe', exact=True).click()
        expect(page.locator('#manage-team-heading')).to_have_text('Nouvelle équipe')
        assert page.evaluate('(id) => JSON.parse(localStorage.getItem("standup.local-meter.v1." + id)).preference', TEAM_ID) == 'weather'
        assert not db.unexpected, db.unexpected
        bootstrap.assert_no_unexpected_api()
        print('PASS local activity preference on team creation')
    finally:
        context.close()


if __name__ == '__main__':
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            creation(browser)
            for size in [(320, 568), (390, 844), (1366, 768)]:
                run(browser, *size)
            run(browser, 320, 568, blocked=True)
            run(browser, 390, 844, blocked=True)
            for size in [(320, 568), (320, 701), (568, 320), (768, 1024), (799, 600), (800, 600), (801, 600), (820, 568), (1366, 768)]:
                meter_layouts(browser, *size)
            pagination(browser)
            original_flow(browser)
            original_selection(browser, assigned=False)
            original_selection(browser)
            original_selection(browser, locked=True)
            original_selection(browser, raced=True)
            legacy_recovery(browser)
            legacy_postponed(browser)
            legacy_postponed(browser, resume_page=True)
            invalidation(browser)
            new_round_clears_answers(browser)
            readiness_retry(browser)
            readiness_retry(browser, blocked=True)
            long_name_layout(browser, 320, 701)
            long_name_layout(browser, 800, 600)
            cross_tab_switch(browser)
            preview_shuffle(browser, 320, 568, 'reduce')
            preview_shuffle(browser, 568, 320, 'reduce')
            preview_shuffle(browser, 1366, 768, 'no-preference')
        finally:
            browser.close()
