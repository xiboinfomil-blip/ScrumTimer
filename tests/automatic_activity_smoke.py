"""Automatic check-in and postponement flows. All application APIs are mocked."""
import json
from datetime import date, timedelta

from playwright.sync_api import expect, sync_playwright
from local_meters_smoke import BASE, setup, seed_activity, enter_mood, show_people, row_for, assert_row_fits
from postponement_smoke import TEAM_ID, saved


def seed_colors(context, day):
    data = {'preference': 'random', 'day': day, 'meter': 'colors', 'answers': {}, 'automatic': True}
    context.add_init_script(f"""if (!localStorage.getItem('standup.local-meter.v1.{TEAM_ID}'))
        localStorage.setItem('standup.local-meter.v1.{TEAM_ID}', {json.dumps(json.dumps(data))});""")


def random_flow(browser, width, height, original=False, blocked=False):
    context, bootstrap, db, page = setup(browser, width, height, blocked=blocked)
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    try:
        page.goto(BASE + '/participants')
        saved(page)
        page.evaluate(f"Math.random = () => {0.999 if original else 0};")
        expect(page.locator('#team-activity')).to_have_count(0)
        enter_mood(page)
        if blocked:
            expect(page.get_by_role('alert').first).to_contain_text('Stockage indisponible')
        if original:
            expect(page.locator('#default-mood-meter')).to_be_visible()
            choices = [('Alice', 'Humeur 2'), ('Bob', 'Humeur 4')]
        else:
            expect(page.locator('[data-activity-meter="colors"]')).to_be_visible()
            choices = [('Alice', '🟨 Jaune lumineux'), ('Bob', '🟦 Bleu-vert calme')]
        show_people(page, width)
        next_button = page.get_by_role('button', name='Continuer vers le minuteur', exact=True)
        bob = row_for(page, 'Bob')
        bob.get_by_role('button', name='Reporter le passage de Bob', exact=True).click()
        expect(bob.get_by_role('button', name='Annuler le report du passage de Bob')).to_have_attribute('aria-pressed', 'true')
        expect(next_button).to_be_disabled()
        for name, choice in choices:
            row = row_for(page, name)
            assert_row_fits(row, width, height, 'original' if original else 'colors')
            row.get_by_role('button', name=f'{choice} pour {name}', exact=True).click()
        expect(next_button).to_be_enabled()
        if not blocked:
            saved(page)
            page.reload()
            show_people(page, width)
            for name, choice in choices:
                expect(row_for(page, name).get_by_role('button', name=f'{choice} pour {name}', exact=True)).to_have_attribute('aria-pressed', 'true')
            bob = row_for(page, 'Bob')
            expect(bob.get_by_role('button', name='Annuler le report du passage de Bob')).to_have_attribute('aria-pressed', 'true')
        saved(page)
        next_button.click()
        expect(page.locator('#timer-page')).to_be_visible()
        expect(page.locator('#speaker-name')).to_have_text('Alice')
        page.locator('#next-button').click()
        dialog = page.get_by_role('dialog', name='Un instant pour votre humeur')
        expect(dialog).to_be_visible()
        dialog.get_by_role('button', name='Faire rejoindre Bob').click()
        dialog.get_by_role('button', name='Revenir au tour').click()
        expect(page.locator('#speaker-name')).to_have_text('Bob')
        page.locator('#next-button').click()
        expect(page.get_by_role('region', name='Point quotidien du jour', exact=True)).to_be_visible()
        assert {person['id'] for person in db.rounds[0]['people']} == {'alice', 'bob'}
        assert {person['id']: person['mood'] for person in db.rounds[0]['people']} == (
            {'alice': 2, 'bob': 4} if original else {'alice': None, 'bob': None})
        assert not errors and not db.unexpected, (errors, db.unexpected)
        bootstrap.assert_no_unexpected_api()
        print(f'PASS automatic flow {width}x{height}, original={original}, blocked={blocked}')
    finally:
        context.close()


def absent_flow(browser):
    context, bootstrap, db, page = setup(browser, 320, 568)
    try:
        page.goto(BASE + '/participants')
        saved(page)
        page.evaluate('Math.random = () => 0;')
        enter_mood(page)
        show_people(page, 320)
        row_for(page, 'Bob').get_by_role('button', name='Marquer Bob absent').click()
        expect(page.locator('.checkin-person').filter(has=page.get_by_title('Bob'))).to_have_count(0)
        row_for(page, 'Alice').get_by_role('button', name='🟨 Jaune lumineux pour Alice').click()
        saved(page)
        page.get_by_role('button', name='Continuer vers le minuteur').click()
        expect(page.locator('#speaker-name')).to_have_text('Alice')
        page.locator('#next-button').click()
        expect(page.get_by_role('region', name='Point quotidien du jour', exact=True)).to_be_visible()
        assert [person['id'] for person in db.rounds[0]['people']] == ['alice']
        assert not db.unexpected, db.unexpected
        bootstrap.assert_no_unexpected_api()
        print('PASS absent participant excluded from lineup and report')
    finally:
        context.close()


def returns_before_start(browser):
    context, bootstrap, db, page = setup(browser, 320, 568)
    seed_colors(context, db.day)
    try:
        page.goto(BASE + '/mood')
        expect(page.locator('[data-activity-meter="colors"]')).to_be_visible()
        show_people(page, 320)
        row_for(page, 'Bob').get_by_role('button', name='Marquer Bob absent').click()
        row_for(page, 'Alice').get_by_role('button', name='🟨 Jaune lumineux pour Alice').click()
        expect(page.get_by_role('button', name='Continuer vers le minuteur')).to_be_enabled()
        page.get_by_role('link', name='Retour aux participants').click()
        page.get_by_role('group', name='Afficher les présences').get_by_role('button', name='Absents').click()
        page.get_by_role('button', name='Déplacer Bob vers les présents').click()
        page.get_by_role('link', name='Humeurs', exact=True).click()
        show_people(page, 320)
        expect(page.get_by_role('button', name='Continuer vers le minuteur')).to_be_disabled()
        row_for(page, 'Bob').get_by_role('button', name='🟦 Bleu-vert calme pour Bob').click()
        saved(page)
        page.get_by_role('button', name='Continuer vers le minuteur').click()
        expect(page.locator('#timer-page')).to_be_visible()
        page.locator('#next-button').click()
        page.locator('#next-button').click()
        expect(page.get_by_role('region', name='Point quotidien du jour', exact=True)).to_be_visible()
        assert {person['id']: person['mood'] for person in db.rounds[0]['people']} == {'alice': None, 'bob': None}
        assert not db.unexpected, db.unexpected
        bootstrap.assert_no_unexpected_api()
        print('PASS absent participant can return and answer before the session starts')
    finally:
        context.close()


def late_absent_arrival(browser, width, height, original=False):
    context, bootstrap, db, page = setup(browser, width, height)
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    try:
        page.goto(BASE + '/participants')
        saved(page)
        seed_activity(page, db, 'original' if original else 'traffic')
        enter_mood(page)
        show_people(page, width)
        for name, choice in [('Alice', 'Humeur 2' if original else '🟢 Prêt'),
                             ('Bob', 'Humeur 4' if original else '🔴 Bloqué')]:
            row_for(page, name).get_by_role('button', name=f'{choice} pour {name}', exact=True).click()
        saved(page)
        page.get_by_role('button', name='Continuer vers le minuteur').click()
        expect(page.locator('#timer-page')).to_be_visible()
        page.get_by_role('button', name='Démarrer', exact=True).click()
        page.locator('#next-button').click()
        active = page.locator('#speaker-name').inner_text()
        page.get_by_role('button', name='Réglages et outils', exact=True).click()
        page.get_by_role('menuitem', name='Ajouter une personne absente', exact=True).click()
        dialog = page.get_by_role('dialog', name='Un instant pour votre humeur')
        expect(dialog).to_be_visible()
        before = page.evaluate("id => JSON.parse(sessionStorage.getItem('standup.timer.tab.v1:' + id))", TEAM_ID)
        assert before['timer']['running'] is False
        dialog.get_by_label('Personne arrivée').select_option('charlie')
        choice = 'Humeur 3' if original else '🟡 Attention'
        answer = dialog.get_by_role('button', name=f'{choice} pour Charlie', exact=True)
        if not original:
            expect(answer).to_have_accessible_description('Un point demande de l’attention.')
        answer.click()
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        saved(page)
        expect(dialog.get_by_label('Personne arrivée')).to_have_count(0)
        after = page.evaluate("id => JSON.parse(sessionStorage.getItem('standup.timer.tab.v1:' + id))", TEAM_ID)
        assert after['session'] == before['session'] + ['charlie']
        assert after['timer']['people'][:-1] == before['timer']['people']
        assert after['timer']['activeId'] == before['timer']['activeId']
        assert after['timer']['remaining'] == before['timer']['remaining']
        assert next(person for person in db.team['roster'] if person['id'] == 'charlie')['present']
        dialog.get_by_role('button', name='Revenir au tour').click()
        page.reload()
        expect(page.locator('#speaker-name')).to_have_text(active)
        assert page.evaluate("id => JSON.parse(sessionStorage.getItem('standup.timer.tab.v1:' + id)).session", TEAM_ID) == after['session']
        page.locator('#next-button').click()
        expect(page.locator('#speaker-name')).to_have_text('Charlie')
        if not original:
            if width < 1100:
                page.get_by_role('button', name='Pense-bête & humeur').click()
            expect(page.locator('[data-activity-result-title]')).to_have_text('Attention')
            if width < 1100:
                page.get_by_role('button', name='Minuteur', exact=True).click()
        page.locator('#next-button').click()
        expect(page.get_by_role('region', name='Point quotidien du jour', exact=True)).to_be_visible()
        assert len(db.rounds) == 1
        moods = {person['id']: person['mood'] for person in db.rounds[0]['people']}
        assert set(moods) == {'alice', 'bob', 'charlie'}
        assert moods['charlie'] == (3 if original else None)
        assert not errors and not db.unexpected, (errors, db.unexpected)
        bootstrap.assert_no_unexpected_api()
        print(f'PASS absent arrival {width}x{height}, original={original}: preserved timer, reload and report')
    finally:
        context.close()


def late_absent_blocked_storage(browser):
    context, bootstrap, db, page = setup(browser, 390, 844)
    try:
        page.goto(BASE + '/participants')
        saved(page)
        seed_activity(page, db, 'traffic')
        enter_mood(page)
        show_people(page, 390)
        for name, choice in [('Alice', '🟢 Prêt'), ('Bob', '🔴 Bloqué')]:
            row_for(page, name).get_by_role('button', name=f'{choice} pour {name}', exact=True).click()
        page.get_by_role('button', name='Continuer vers le minuteur').click()
        expect(page.locator('#timer-page')).to_be_visible()
        page.evaluate("""() => {
            const write = Storage.prototype.setItem;
            Storage.prototype.setItem = function(key, value) {
                if (key.startsWith('standup.local-meter.v1.') || key.startsWith('standup.timer.tab.v1:'))
                    throw new Error('Storage unavailable');
                return write.call(this, key, value);
            };
        }""")
        page.get_by_role('button', name='Réglages et outils', exact=True).click()
        page.get_by_role('menuitem', name='Ajouter une personne absente', exact=True).click()
        dialog = page.get_by_role('dialog', name='Un instant pour votre humeur')
        dialog.get_by_label('Personne arrivée').select_option('charlie')
        dialog.get_by_role('button', name='🟡 Attention pour Charlie', exact=True).click()
        expect(page.get_by_text('Réponse en mémoire seulement : le stockage du navigateur est indisponible.')).to_be_visible()
        expect(page.get_by_text('La reprise après actualisation est indisponible : le stockage de session est bloqué.')).to_be_visible()
        saved(page)
        dialog.get_by_role('button', name='Revenir au tour').click()
        page.locator('#next-button').click()
        page.locator('#next-button').click()
        expect(page.locator('#speaker-name')).to_have_text('Charlie')
        assert not db.unexpected, db.unexpected
        bootstrap.assert_no_unexpected_api()
        print('PASS absent arrival remains usable with blocked storage and displays warnings')
    finally:
        context.close()


def saved_activity(browser):
    context, bootstrap, db, page = setup(browser, 390, 844)
    try:
        page.goto(BASE + '/participants')
        before = {'preference': 'traffic', 'day': db.day, 'meter': 'traffic', 'answers': {'alice': {'choice': 1, 'text': ''}}}
        page.evaluate("({id, data}) => localStorage.setItem('standup.local-meter.v1.' + id, JSON.stringify(data))", {'id': TEAM_ID, 'data': before})
        enter_mood(page)
        expect(page.locator('[data-activity-meter="traffic"]')).to_be_visible()
        show_people(page, 390)
        expect(row_for(page, 'Alice').get_by_role('button', name='🟡 Attention pour Alice')).to_have_attribute('aria-pressed', 'true')
        page.get_by_role('link', name='Retour aux participants').click()
        enter_mood(page)
        expect(page.locator('[data-activity-meter="traffic"]')).to_be_visible()
        assert json.loads(page.evaluate("id => localStorage.getItem('standup.local-meter.v1.' + id)", TEAM_ID)) == before
        page.locator('[data-activity-meter="traffic"]').get_by_role('button', name='Effacer les réponses du jour').click()
        page.get_by_role('dialog', name='Effacer les réponses ?').get_by_role('button', name='Effacer').click()
        expect(page.locator('[data-activity-meter="traffic"]').get_by_text('0 / 2 réponses')).to_be_visible()
        expect(page.locator('[data-activity-meter="traffic"]')).to_be_visible()
        assert not db.unexpected, db.unexpected
        bootstrap.assert_no_unexpected_api()
        print('PASS previously saved activity and answer survive navigation')
    finally:
        context.close()


def direct_and_cross_tab(browser):
    context, bootstrap, db, page = setup(browser, 390, 844)
    seed_colors(context, db.day)
    other = context.new_page()
    try:
        page.goto(BASE + '/mood')
        expect(page.locator('[data-activity-meter="colors"]')).to_be_visible()
        first = json.loads(page.evaluate("id => localStorage.getItem('standup.local-meter.v1.' + id)", TEAM_ID))
        page.reload()
        expect(page.locator('[data-activity-meter="colors"]')).to_be_visible()
        assert json.loads(page.evaluate("id => localStorage.getItem('standup.local-meter.v1.' + id)", TEAM_ID)) == first
        other.goto(BASE + '/participants')
        other.evaluate("""({id, day}) => localStorage.setItem('standup.local-meter.v1.' + id,
            JSON.stringify({preference: 'random', day, meter: 'weather', answers: {}, automatic: true}))""",
            {'id': TEAM_ID, 'day': db.day})
        expect(page.locator('[data-activity-meter="weather"]')).to_be_visible()
        assert not db.unexpected, db.unexpected
        bootstrap.assert_no_unexpected_api()
        print('PASS direct entry, reload and cross-tab activity update')
    finally:
        context.close()


def midnight_flow(browser):
    context, bootstrap, db, page = setup(browser, 390, 844)
    seed_colors(context, db.day)
    try:
        page.clock.install(time=f'{db.day}T19:59:30Z')
        page.goto(BASE + '/mood')
        expect(page.locator('[data-activity-meter="colors"]')).to_be_visible()
        page.evaluate('Math.random = () => 0.999')
        page.clock.fast_forward(60000)
        expect(page.locator('#default-mood-meter')).to_be_visible()
        data = json.loads(page.evaluate("id => localStorage.getItem('standup.local-meter.v1.' + id)", TEAM_ID))
        assert data['day'] == (date.fromisoformat(db.day) + timedelta(days=1)).isoformat()
        assert data['preference'] == 'original' and data['automatic'] is True
        assert not db.unexpected, db.unexpected
        bootstrap.assert_no_unexpected_api()
        print('PASS automatic activity redraws at Mauritius midnight on an open page')
    finally:
        context.close()


def active_return_flow(browser):
    context, bootstrap, db, page = setup(browser, 390, 844)
    seed_colors(context, db.day)
    try:
        page.goto(BASE + '/mood')
        expect(page.locator('[data-activity-meter="colors"]')).to_be_visible()
        show_people(page, 390)
        for name, choice in [('Alice', '🟨 Jaune lumineux'), ('Bob', '🟦 Bleu-vert calme')]:
            row_for(page, name).get_by_role('button', name=f'{choice} pour {name}').click()
        page.get_by_role('button', name='Continuer vers le minuteur').click()
        expect(page.locator('#timer-page')).to_be_visible()
        page.get_by_role('button', name='Démarrer', exact=True).click()
        page.get_by_role('button', name='Pause', exact=True).click()
        checkpoint = page.evaluate("id => JSON.parse(sessionStorage.getItem('standup.timer.tab.v1:' + id))", TEAM_ID)
        page.goto(BASE + '/mood')
        show_people(page, 390)
        expect(page.get_by_text('Tour en cours : gérez les reports sur le minuteur pour conserver la progression.')).to_be_visible()
        report = row_for(page, 'Bob').get_by_role('button', name='Reporter le passage de Bob')
        expect(report).to_be_disabled()
        report.evaluate('button => button.click()')
        restored = page.evaluate("id => JSON.parse(sessionStorage.getItem('standup.timer.tab.v1:' + id))", TEAM_ID)
        assert restored == checkpoint
        page.get_by_role('button', name='Reprendre le tour en cours').click()
        expect(page.locator('#timer-page')).to_be_visible()
        expect(page.locator('#speaker-name')).to_have_text(checkpoint['timer']['people'][0]['name'])
        assert not db.unexpected, db.unexpected
        bootstrap.assert_no_unexpected_api()
        print('PASS returning to check-in preserves the active timer checkpoint')
    finally:
        context.close()


def active_midnight_flow(browser):
    context, bootstrap, db, page = setup(browser, 390, 844)
    seed_colors(context, db.day)
    try:
        page.clock.install(time=f'{db.day}T19:58:00Z')
        page.goto(BASE + '/mood')
        expect(page.locator('[data-activity-meter="colors"]')).to_be_visible()
        show_people(page, 390)
        for name, choice in [('Alice', '🟨 Jaune lumineux'), ('Bob', '🟦 Bleu-vert calme')]:
            row_for(page, name).get_by_role('button', name=f'{choice} pour {name}').click()
        page.get_by_role('button', name='Continuer vers le minuteur').click()
        expect(page.locator('#timer-page')).to_be_visible()
        page.get_by_role('button', name='Démarrer', exact=True).click()
        page.get_by_role('button', name='Pause', exact=True).click()
        page.evaluate('Math.random = () => 0.999')
        page.clock.fast_forward(180000)
        expect(page.locator('#timer-page')).to_be_visible()
        expect(page.locator('#timer-display')).to_have_text('02:00')
        screensaver = page.get_by_role('dialog', name='Économiseur d’écran')
        if screensaver.is_visible():
            screensaver.get_by_role('button', name='Revenir au minuteur').click()
        page.get_by_role('link', name='Humeurs', exact=True).click()
        expect(page.locator('[data-activity-meter="colors"]')).to_be_visible()
        show_people(page, 390)
        expect(row_for(page, 'Alice').get_by_role('button', name='Reporter le passage de Alice')).to_be_disabled()
        page.get_by_role('button', name='Reprendre le tour en cours').click()
        expect(page.locator('#timer-page')).to_be_visible()
        expect(page.locator('#timer-display')).to_have_text('02:00')
        page.get_by_role('link', name='Humeurs', exact=True).click()
        show_people(page, 390)
        row_for(page, 'Alice').get_by_role('button', name='🟦 Bleu-vert calme pour Alice').click()
        page.get_by_role('group', name='Panneau du bilan').get_by_role('button', name='Baromètre').click()
        expect(page.locator('#default-mood-meter')).to_be_visible()
        assert not db.unexpected, db.unexpected
        bootstrap.assert_no_unexpected_api()
        print('PASS active activity remains locked across midnight until the session is invalidated')
    finally:
        context.close()


def blocked_postponement_flow(browser):
    context, bootstrap, db, page = setup(browser, 390, 844)
    seed_colors(context, db.day)
    context.add_init_script("""Object.defineProperty(window, 'sessionStorage', {
        get() { throw new Error('Storage unavailable'); }
    });""")
    try:
        page.goto(BASE + '/mood')
        expect(page.locator('[data-activity-meter="colors"]')).to_be_visible()
        show_people(page, 390)
        row_for(page, 'Bob').get_by_role('button', name='Reporter le passage de Bob').click()
        expect(page.get_by_text('Les reports restent en mémoire seulement : le stockage de session est indisponible.').first).to_be_visible()
        page.get_by_role('link', name='Retour aux participants').click()
        page.get_by_role('link', name='Humeurs', exact=True).click()
        show_people(page, 390)
        expect(row_for(page, 'Bob').get_by_role('button', name='Annuler le report du passage de Bob')).to_have_attribute('aria-pressed', 'true')
        assert not db.unexpected, db.unexpected
        bootstrap.assert_no_unexpected_api()
        print('PASS blocked session storage gives a warning and retains postponements in memory')
    finally:
        context.close()


def all_activity_layouts(browser, width, height):
    context, bootstrap, db, page = setup(browser, width, height)
    meters = ['colors', 'thermometer', 'emoji', 'volume', 'weather', 'battery', 'drinks',
              'expressions', 'soundtrack', 'traffic', 'plate', 'mindset', 'rose']
    try:
        page.goto(BASE + '/participants')
        for meter in meters:
            page.evaluate("""({id, day, meter}) => localStorage.setItem('standup.local-meter.v1.' + id,
                JSON.stringify({preference: 'random', day, meter, answers: {}, automatic: true}))""",
                {'id': TEAM_ID, 'day': db.day, 'meter': meter})
            page.goto(BASE + '/mood')
            panel = page.locator(f'[data-activity-meter="{meter}"]')
            expect(panel).to_be_visible()
            descriptions = panel.locator('[data-activity-choice-description]').all_text_contents()
            show_people(page, width)
            row = row_for(page, 'Alice')
            assert_row_fits(row, width, height, meter)
            buttons = row.locator('[data-activity-choices] button')
            assert buttons.count() == len(descriptions) >= 3
            for index in range(buttons.count()):
                expect(buttons.nth(index)).to_have_accessible_description(descriptions[index])
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        assert not db.unexpected, db.unexpected
        bootstrap.assert_no_unexpected_api()
        print(f'PASS every activity layout {width}x{height}')
    finally:
        context.close()


if __name__ == '__main__':
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            for size in [(320, 568), (390, 844), (1366, 768)]:
                random_flow(browser, *size)
            random_flow(browser, 320, 568, original=True)
            random_flow(browser, 320, 568, blocked=True)
            absent_flow(browser)
            returns_before_start(browser)
            for size in [(320, 568), (568, 320), (1366, 768)]:
                late_absent_arrival(browser, *size)
                late_absent_arrival(browser, *size, original=True)
            late_absent_blocked_storage(browser)
            saved_activity(browser)
            direct_and_cross_tab(browser)
            midnight_flow(browser)
            active_return_flow(browser)
            active_midnight_flow(browser)
            blocked_postponement_flow(browser)
            all_activity_layouts(browser, 320, 568)
            all_activity_layouts(browser, 568, 320)
        finally:
            browser.close()
