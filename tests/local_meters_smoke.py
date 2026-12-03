"""Local activities on the main screen; API traffic is mocked and never reaches Neon."""
import os
from copy import deepcopy

from playwright.sync_api import expect, sync_playwright
from browser_bootstrap import install_browser_bootstrap
from postponement_smoke import TEAM_ID, WorkspaceMock, saved

BASE = os.environ.get('BROWSER_TEST_URL', 'http://localhost:3000').rstrip('/')


def enter_mood(page):
    page.get_by_role('button', name='Continuer vers les humeurs', exact=True).click()
    page.wait_for_url('**/mood*', timeout=15000)


def run(browser, width, height, blocked=False):
    context = browser.new_context(viewport={'width': width, 'height': height}, reduced_motion='reduce', service_workers='block')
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
    db.team['roster'].append({'id': 'charlie', 'name': 'Charlie', 'present': False, 'mood': None, 'moodUpdatedAt': None})
    context.route('**/api/**', db.api)
    context.route('**/mood-meters/catalog.json', lambda route: route.fulfill(json={'remote': True}))
    page = context.new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    try:
        page.goto(BASE + '/participants')
        saved(page)
        select = page.locator('#team-activity')
        expect(select).to_be_enabled()
        if width == 1366 and not blocked:
            select.select_option('random')
            preview = page.get_by_role('dialog', name='Aperçu des activités')
            expect(preview.get_by_role('status')).to_contain_text('Activité choisie :')
            preview.get_by_role('button', name='Fermer', exact=True).click()
            random_title = page.get_by_text('Aujourd’hui :', exact=False).inner_text().split(': ', 1)[1].strip()
            enter_mood(page)
            page.get_by_role('button', name='Activité', exact=True).click()
            expect(page.get_by_role('dialog', name='Activité de l’équipe').get_by_role('heading', name=random_title, exact=True)).to_be_visible()
            page.get_by_role('dialog', name='Activité de l’équipe').get_by_role('button', name='Fermer', exact=True).click()
            page.get_by_role('link', name='Retour aux participants').click()
            expect(select).to_have_value('random')
        select.select_option('rose')
        if blocked:
            expect(page.locator('#participants-page').get_by_role('alert')).to_contain_text('Stockage indisponible')
        enter_mood(page)
        page.get_by_role('button', name='Activité', exact=True).click()
        dialog = page.get_by_role('dialog', name='Activité de l’équipe')
        expect(dialog.locator('[data-activity-meter="rose"]')).to_be_visible()
        expect(dialog.locator('#local-meter-preference')).to_have_count(0)
        dialog.get_by_role('button', name='Réussite 0 réponse', exact=False).click()
        dialog.locator('#local-meter-text').fill('Victoire')
        dialog.get_by_role('button', name='Difficulté 0 réponse', exact=False).click()
        dialog.locator('#local-meter-text').fill('Obstacle')
        expect(dialog.get_by_text('Alice · 🌹 Réussite — Victoire · 🌵 Difficulté — Obstacle', exact=True)).to_be_visible()
        dialog.get_by_role('button', name='Fermer', exact=True).click()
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
        expect(select).to_have_value('traffic')
        enter_mood(page)
        page.get_by_role('button', name='Activité', exact=True).click()
        expect(dialog.locator('[data-activity-meter="traffic"]')).to_be_visible()
        expect(dialog.locator('#local-meter-person option')).to_have_count(2)
        dialog.get_by_role('button', name='Prêt 0 réponse', exact=False).click()
        dialog.locator('#local-meter-person').select_option('bob')
        dialog.get_by_role('button', name='Bloqué 0 réponse', exact=False).click()
        expect(dialog.get_by_text('Alice · 🟢 Prêt', exact=True)).to_be_visible()
        expect(dialog.get_by_text('Bob · 🔴 Bloqué', exact=True)).to_be_visible()
        if blocked:
            expect(dialog.get_by_role('alert')).to_contain_text('Stockage indisponible')
        dialog.get_by_role('button', name='Fermer', exact=True).click()
        if not blocked:
            page.reload()
        page.get_by_role('button', name='Activité', exact=True).click()
        expect(dialog.locator('[data-activity-meter="traffic"]')).to_be_visible()
        expect(dialog.get_by_text('Bob · 🔴 Bloqué', exact=True)).to_be_visible()
        dialog.get_by_role('button', name='Fermer', exact=True).click()
        if width <= 800:
            page.get_by_role('button', name='Humeurs de l’équipe', exact=True).click()
        expect(page.locator('.checkin-person').first).to_be_visible()
        expect(page.locator('.checkin-person').first.get_by_role('button', name='Feu tricolore de ', exact=False)).to_be_visible()
        bob_activity = page.get_by_role('button', name='Feu tricolore de Bob : 🔴 Bloqué', exact=True)
        if not bob_activity.count():
            page.get_by_role('button', name='Page suivante', exact=True).click()
        box = bob_activity.bounding_box()
        assert box and box['width'] >= 44 and box['height'] >= 44
        assert bob_activity.evaluate("""button => {
            const row = button.closest('li').getBoundingClientRect();
            return [...button.closest('li').querySelectorAll('strong, button')].every(element => {
                const bounds = element.getBoundingClientRect();
                return bounds.top >= row.top - 1 && bounds.bottom <= row.bottom + 1 &&
                       bounds.left >= row.left - 1 && bounds.right <= row.right + 1;
            });
        }"""), (width, 'Check-in controls clipped')
        bob_activity.click()
        expect(dialog.locator('#local-meter-person')).to_have_value('bob')
        expect(dialog.get_by_role('button', name='Bloqué 1 réponse', exact=False)).to_have_attribute('aria-pressed', 'true')
        dialog.get_by_role('button', name='Attention 0 réponse', exact=False).click()
        expect(dialog.get_by_text('Bob · 🟡 Attention', exact=True)).to_be_visible()
        dialog.get_by_role('button', name='Bloqué 0 réponse', exact=False).click()
        dialog.get_by_role('button', name='Fermer', exact=True).click()
        expect(bob_activity).to_be_focused()
        for name in ['Alice', 'Bob']:
            if not page.get_by_role('button', name=f'Humeur 2 pour {name}', exact=True).count():
                next_page = page.get_by_role('button', name='Page suivante', exact=True)
                (next_page if next_page.is_enabled() else page.get_by_role('button', name='Page précédente', exact=True)).click()
            page.get_by_role('button', name=f'Humeur 2 pour {name}', exact=True).click()
        saved(page)
        page.get_by_role('button', name='Continuer vers le minuteur', exact=True).click()
        expect(page.locator('#timer-page')).to_be_visible()
        if width < 1100:
            page.get_by_role('button', name='Pense-bête & humeur', exact=True).click()
        results = page.get_by_test_id('local-meter-results')
        expect(results).to_be_visible()
        expect(results.get_by_text('Feu tricolore', exact=True)).to_be_visible()
        expect(results.locator('[data-activity-meter="traffic"]')).to_be_visible()
        results.locator('summary').click()
        expect(results.get_by_text('Alice · 🟢 Prêt', exact=True)).to_be_visible()
        expect(results.get_by_text('Bob · 🔴 Bloqué', exact=True)).to_be_visible()
        if blocked:
            expect(results.get_by_role('alert')).to_contain_text('stockage indisponible')
        assert not db.unexpected and not errors, (db.unexpected, errors)
        bootstrap.assert_no_unexpected_api()
        print(f'PASS local activity and timer results {width}x{height}, storage blocked={blocked}')
    finally:
        context.close()


def meter_layouts(browser, width, height):
    context = browser.new_context(viewport={'width': width, 'height': height}, reduced_motion='reduce', service_workers='block')
    bootstrap = install_browser_bootstrap(context)
    db = WorkspaceMock()
    db.daily = deepcopy(db.meter)
    context.route('**/api/**', db.api)
    context.route('**/mood-meters/catalog.json', lambda route: route.fulfill(json={'remote': True}))
    page = context.new_page()
    try:
        page.goto(BASE + '/participants')
        select = page.locator('#team-activity')
        expect(select).to_be_enabled()
        select.select_option('random')
        preview = page.get_by_role('dialog', name='Aperçu des activités')
        expect(preview.get_by_role('status')).to_contain_text('Activité choisie :')
        preview.get_by_role('button', name='Fermer', exact=True).click()
        expect(page.get_by_text('Aujourd’hui :', exact=False)).to_be_visible()
        for control in [select, page.get_by_role('button', name='Continuer vers les humeurs', exact=True)]:
            control.scroll_into_view_if_needed()
            box = control.bounding_box()
            assert box and box['width'] >= 44 and box['height'] >= 44, (width, height, box)
            assert box['x'] >= 0 and box['x'] + box['width'] <= width + 1 and box['y'] + box['height'] <= height + 1, (width, height, box)
        for meter, count in [('colors', 5), ('thermometer', 5), ('emoji', 5), ('volume', 4),
                             ('weather', 5), ('battery', 4), ('drinks', 5), ('expressions', 5),
                             ('soundtrack', 5), ('traffic', 3), ('plate', 4), ('mindset', 4), ('rose', 3)]:
            page.goto(BASE + '/participants')
            select = page.locator('#team-activity')
            expect(select).to_be_enabled()
            select.select_option(meter)
            page.goto(BASE + '/mood')
            page.get_by_role('button', name='Activité', exact=True).click()
            dialog = page.get_by_role('dialog', name='Activité de l’équipe')
            group = dialog.locator(f'[data-activity-meter="{meter}"]')
            buttons = group.get_by_role('button')
            expect(buttons).to_have_count(count)
            if meter == 'thermometer':
                buttons.first.click()
                expect(buttons.first).to_contain_text('1 réponse')
                expect(buttons.first.locator('[data-temperature-markers] span')).to_have_count(1)
                dialog.locator('#local-meter-person').select_option('bob')
                buttons.first.click()
                expect(buttons.first).to_contain_text('2 réponses')
                expect(buttons.first.locator('[data-temperature-markers] span')).to_have_count(2)
                dialog.get_by_role('button', name='Effacer les réponses du jour', exact=True).click()
                page.get_by_role('dialog', name='Effacer les réponses ?').get_by_role('button', name='Effacer', exact=True).click()
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), (width, meter)
            assert group.evaluate('el => el.scrollWidth <= el.clientWidth + 1'), (width, meter)
            for button in buttons.all():
                button.scroll_into_view_if_needed()
                box = button.bounding_box()
                assert box and box['width'] >= 44 and box['height'] >= 44, (width, meter, box)
                assert box['x'] >= 0 and box['x'] + box['width'] <= width + 1, (width, meter, box)
        assert not db.unexpected, db.unexpected
        bootstrap.assert_no_unexpected_api()
        print(f'PASS activity layouts {width}x{height}')
    finally:
        context.close()


def preview_shuffle(browser, width, height, motion):
    context = browser.new_context(viewport={'width': width, 'height': height}, reduced_motion=motion, service_workers='block')
    bootstrap = install_browser_bootstrap(context)
    db = WorkspaceMock()
    db.daily = deepcopy(db.meter)
    context.route('**/api/**', db.api)
    context.route('**/mood-meters/catalog.json', lambda route: route.fulfill(json={'remote': True}))
    page = context.new_page()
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
            return descriptions.length === 2 &&
              descriptions.every(id => document.getElementById(id)?.textContent.trim()) &&
              document.getElementById(descriptions[1]).children.length >= 3;
        })""")
        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
        weather = dialog.get_by_role('button', name='Choisir Météo du jour', exact=True)
        expect(weather).to_have_accessible_description('Décrivez votre journée comme une météo. ☀️ Soleil ☁️ Nuage 🌧️ Pluie ⛈️ Orage 🌫️ Brouillard')
        weather.click()
        expect(weather).to_have_attribute('aria-pressed', 'true')
        expect(dialog.get_by_role('status')).to_have_text('Activité choisie : Météo du jour')
        before = cards.evaluate_all('nodes => nodes.map(node => node.dataset.activityId)')
        dialog.get_by_role('button', name='Choisir au hasard', exact=True).click()
        if motion == 'no-preference':
            expect(dialog.get_by_role('status')).to_have_text('Le hasard mélange les activités…')
            page.wait_for_function("""before => JSON.stringify([...document.querySelectorAll('[data-activity-id]')].map(e => e.dataset.activityId)) !== JSON.stringify(before)""", arg=before)
        expect(dialog.get_by_role('status')).to_contain_text('Activité choisie :', timeout=10000)
        chosen = dialog.get_by_role('button', pressed=True)
        expect(chosen).to_have_count(1)
        assert chosen.get_attribute('aria-label') != 'Choisir Météo du jour'
        title = dialog.get_by_role('status').inner_text().split(': ', 1)[1]
        dialog.get_by_role('button', name='Fermer', exact=True).click()
        expect(select).to_have_value('random')
        expect(page.get_by_text('Aujourd’hui :', exact=False)).to_contain_text(title)
        page.reload()
        expect(select).to_have_value('random')
        expect(page.get_by_text('Aujourd’hui :', exact=False)).to_contain_text(title)
        if motion == 'no-preference':
            page.get_by_role('button', name='Aperçu des activités', exact=True).click()
            dialog.get_by_role('button', name='Choisir au hasard', exact=True).click()
            expect(dialog.get_by_role('status')).to_have_text('Le hasard mélange les activités…')
            dialog.get_by_role('button', name='Fermer', exact=True).click()
            page.wait_for_timeout(3000)
            expect(page.get_by_text('Aujourd’hui :', exact=False)).to_contain_text(title)
        elif width == 320:
            enter_mood(page)
            page.get_by_role('button', name='Activité', exact=True).click()
            answer_dialog = page.get_by_role('dialog', name='Activité de l’équipe')
            expect(answer_dialog.get_by_role('heading', name=title, exact=True)).to_be_visible()
            choices = answer_dialog.locator('[data-activity-meter]').get_by_role('button')
            choices.first.click()
            answer_dialog.locator('#local-meter-person').select_option('bob')
            choices.last.click()
            answer_dialog.get_by_role('button', name='Fermer', exact=True).click()
            page.get_by_role('button', name='Humeurs de l’équipe', exact=True).click()
            expect(page.locator('.checkin-person').first).to_be_visible()
            for name in ['Alice', 'Bob']:
                if not page.get_by_role('button', name=f'Humeur 2 pour {name}', exact=True).count():
                    next_page = page.get_by_role('button', name='Page suivante', exact=True)
                    (next_page if next_page.is_enabled() else page.get_by_role('button', name='Page précédente', exact=True)).click()
                page.get_by_role('button', name=f'Humeur 2 pour {name}', exact=True).click()
            saved(page)
            page.get_by_role('button', name='Continuer vers le minuteur', exact=True).click()
            page.get_by_role('button', name='Pense-bête & humeur', exact=True).click()
            results = page.get_by_test_id('local-meter-results')
            expect(results.get_by_text(title, exact=True)).to_be_visible()
            results.locator('summary').click()
            expect(results.get_by_text('Alice', exact=False)).to_be_visible()
            expect(results.get_by_text('Bob', exact=False)).to_be_visible()
        assert not db.unexpected, db.unexpected
        bootstrap.assert_no_unexpected_api()
        print(f'PASS preview and shuffle {width}x{height} {motion}')
    finally:
        context.close()


def pagination(browser):
    context = browser.new_context(viewport={'width': 320, 'height': 568}, reduced_motion='reduce', service_workers='block')
    bootstrap = install_browser_bootstrap(context)
    db = WorkspaceMock()
    db.daily = deepcopy(db.meter)
    db.team['roster'] = [{'id': f'p{i}', 'name': f'Personne {i}', 'present': True, 'mood': None, 'moodUpdatedAt': None}
                         for i in range(7)]
    context.route('**/api/**', db.api)
    context.route('**/mood-meters/catalog.json', lambda route: route.fulfill(json={'remote': True}))
    page = context.new_page()
    try:
        page.goto(BASE + '/participants')
        expect(page.locator('#team-activity')).to_be_enabled()
        page.locator('#team-activity').select_option('traffic')
        enter_mood(page)
        page.get_by_role('button', name='Activité', exact=True).click()
        dialog = page.get_by_role('dialog', name='Activité de l’équipe')
        for i in range(7):
            dialog.locator('#local-meter-person').select_option(f'p{i}')
            dialog.get_by_role('button', name='Prêt', exact=False).click()
        nav = dialog.get_by_role('navigation', name='Pages des réponses')
        expect(nav).to_be_visible()
        expect(dialog.get_by_text('Personne 0 · 🟢 Prêt', exact=True)).to_be_visible()
        expect(dialog.get_by_text('Personne 6 · 🟢 Prêt', exact=True)).to_have_count(0)
        nav.get_by_role('button', name='Suivant', exact=True).click()
        expect(dialog.get_by_text('Personne 6 · 🟢 Prêt', exact=True)).to_be_visible()
        nav.get_by_role('button', name='Précédent', exact=True).click()
        expect(dialog.get_by_text('Personne 0 · 🟢 Prêt', exact=True)).to_be_visible()
        assert not db.unexpected, db.unexpected
        bootstrap.assert_no_unexpected_api()
        print('PASS activity response pagination 320x568')
    finally:
        context.close()


def creation(browser):
    context = browser.new_context(viewport={'width': 1366, 'height': 768}, reduced_motion='reduce', service_workers='block')
    bootstrap = install_browser_bootstrap(context)
    db = WorkspaceMock()
    context.route('**/api/**', db.api)
    context.route('**/api/jira', lambda route: route.fulfill(json={'configured': False, 'connected': False}))
    def teams(route):
        if route.request.method == 'POST':
            route.fulfill(json={'teams': [{'id': TEAM_ID, 'name': 'Nouvelle équipe', 'memberCount': 2}], 'activeTeamId': TEAM_ID})
        else:
            route.fallback()
    context.route('**/api/teams', teams)
    page = context.new_page()
    try:
        page.goto(BASE + '/teams')
        page.get_by_role('button', name='Ajouter une nouvelle équipe', exact=True).click()
        page.locator('#new-team-name').fill('Nouvelle équipe')
        page.locator('#new-team-meter').select_option('weather')
        page.get_by_role('button', name='Créer l’équipe', exact=True).click()
        page.wait_for_url('**/manage-team?team=*')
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
            run(browser, 390, 844, blocked=True)
            for size in [(320, 568), (568, 320), (768, 1024), (1366, 768)]:
                meter_layouts(browser, *size)
            pagination(browser)
            preview_shuffle(browser, 320, 568, 'reduce')
            preview_shuffle(browser, 568, 320, 'reduce')
            preview_shuffle(browser, 1366, 768, 'no-preference')
        finally:
            browser.close()
