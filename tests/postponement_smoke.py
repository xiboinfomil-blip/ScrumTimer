"""Postponed/late-vote browser contracts; all APIs mocked, no live Neon writes.

Run against a current local app (BROWSER_TEST_URL overrides localhost:3000). Countdown time is controlled via
Date.now, while native timers/RAF and new Date (archive timestamps) stay real.
"""
from copy import deepcopy
import json
import os
from datetime import datetime, timedelta, timezone
import re
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright
from fullscreen_helpers import emulate_fullscreen
from browser_bootstrap import install_browser_bootstrap

BASE = os.environ.get('BROWSER_TEST_URL', 'http://localhost:3000').rstrip('/')
TEAM_ID = 'a' * 64
SIZES = [(320, 568), (1366, 768)]
ORIGINAL = {'meterId': 'original', 'title': 'Baromètre original'}
REMOTE_SLIDES = ['mood-meters/slides/test/page-1.svg',
                 'mood-meters/slides/test/page-2.svg']
class WorkspaceMock:
    def __init__(self, remote=False):
        self.remote = remote
        self.meter = {'meterId': 'deck-1234567890abcdef1234', 'title': 'Même baromètre'} if remote else ORIGINAL
        self.team = {
            'roster': [{'id': name.lower(), 'name': name, 'present': True,
                        'mood': None, 'moodUpdatedAt': None, 'moodSlide': None}
                       for name in ['Alice', 'Bob']],
            'session': [], 'postponed': [], 'duration': 120, 'warning': 0,
            'sound': False, 'usedMoodMeters': [], 'currentMoodSlide': None,
        }
        self.revision = 1
        self.day = (datetime.now(timezone.utc) + timedelta(hours=4)).date().isoformat()
        self.daily = None
        self.daily_posts = []
        self.writes = []
        self.history_posts = []
        self.rounds = []
        self.requests = []
        self.unexpected = []

    def api(self, route):
        request = route.request
        path, method = urlparse(request.url).path, request.method
        self.requests.append((path, method))
        if path == '/api/timer-remote':
            route.fulfill(status=503, json={'error': 'Remote controls disabled in this test.'})
            return
        if path.endswith('/titles') and path.startswith('/api/mood-meters/decks/') and method == 'GET':
            route.fulfill(json={'titles': [None, None, None, None]})
            return
        # Catch-all registered before navigation: no unknown API falls through.
        allowed = {'/api/teams': {'GET'}, '/api/team': {'GET', 'PUT'},
                   '/api/history': {'GET', 'POST'},
                   '/api/daily-meter': {'GET', 'POST'},
                   '/api/daily-hints': {'GET'}, '/api/meeting-settings': {'GET'},
                   '/api/mood-meters/catalog': {'GET'}}
        if path == '/api/mood-meters/decks/deck-1234567890abcdef1234' and method == 'GET':
            route.fulfill(json={'title': 'Même baromètre', 'slides': REMOTE_SLIDES})
            return
        if method not in allowed.get(path, set()):
            self.unexpected.append((method, path))
            route.fulfill(status=501, json={'error': 'Unmocked API blocked'})
            return
        if path == '/api/mood-meters/catalog':
            route.fulfill(json=[{'title': 'Même baromètre', 'remoteId': self.meter['meterId'], 'slides': []}] if self.remote else [])
            return
        if path == '/api/teams':
            route.fulfill(json={'teams': [{'id': TEAM_ID, 'name': 'Mon équipe',
                                          'memberCount': 2}], 'activeTeamId': TEAM_ID})
            return
        assert request.headers.get('x-team-id') == TEAM_ID, (method, path)
        if path == '/api/daily-hints':
            route.fulfill(json={'day': self.day, 'hints': []})
        elif path == '/api/meeting-settings':
            route.fulfill(json={'prompts': [], 'revision': 0})
        elif path == '/api/team':
            if method == 'GET':
                route.fulfill(json={'team': deepcopy(self.team), 'revision': self.revision})
            else:
                body = deepcopy(request.post_data_json)
                if body['revision'] != self.revision:
                    route.fulfill(status=409, json={})
                    return
                self.writes.append(body)
                # Match existing smoke mocks: lineup/progress are transient.
                self.team = {**body['team'], 'session': [], 'postponed': [], 'currentMoodSlide': None}
                self.revision += 1
                route.fulfill(json={'revision': self.revision})
        elif path == '/api/daily-meter':
            if method == 'POST':
                candidate = deepcopy(request.post_data_json)
                assert candidate == self.meter, candidate
                self.daily_posts.append(candidate)
                if self.daily is None:
                    self.daily = candidate
            route.fulfill(json={'day': self.day, 'meter': deepcopy(self.daily)})
        else:
            if method == 'POST':
                body = deepcopy(request.post_data_json)
                # Count requests as well as unique rounds: idempotent storage
                # must not hide duplicate archive submissions by the UI.
                self.history_posts.append(body)
                if not any(item['id'] == body['id'] for item in self.rounds):
                    self.rounds.append(body)
                route.fulfill(json={'saved': True})
            else:
                route.fulfill(json={'rounds': deepcopy(self.rounds)})


def saved(page):
    page.wait_for_function("document.querySelector('.site-header [role=status]')?.title === 'Équipe enregistrée dans Neon.'")


def seed_legacy_checkpoint(context, db):
    team = deepcopy(db.team)
    db.team['session'] = []
    db.team['postponed'] = []
    context.add_init_script("""(() => {
        const fixture = FIXTURE;
        const key = 'standup.timer.tab.v1:' + fixture.id;
        if (sessionStorage.getItem(key)) return;
        const roster = fixture.team.roster.map(person => ({...person, moodSlide: person.moodSlide ?? null}));
        const people = roster.map(person => ({...person, done: false, started: false, timeUp: false,
            speakingSeconds: 0, budgetSeconds: 0, attempts: 0, postponed: fixture.team.postponed.includes(person.id)}));
        const timer = {people, activeId: 'alice', previousId: null, remaining: fixture.team.duration,
            turnTotal: fixture.team.duration, running: false, turnStarted: false, focusMode: false,
            managing: false, ended: false, warned: false, deadline: 0};
        sessionStorage.setItem(key, JSON.stringify({version: 1, day: fixture.day,
            context: JSON.stringify({roster, duration: fixture.team.duration, warning: fixture.team.warning}),
            session: fixture.team.session, postponed: fixture.team.postponed, timer, roundId: null}));
    })();""".replace('FIXTURE', json.dumps({'id': TEAM_ID, 'day': db.day, 'team': team})))


def advance(page, seconds):
    page.evaluate("""seconds => {
        window.__smokeNow += seconds * 1000;
        document.dispatchEvent(new Event('visibilitychange'));
    }""", seconds)


def geometry(page, width, height, controls=()):
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth'), width
    for control in controls:
        expect(control).to_be_visible()
        control.scroll_into_view_if_needed()
        page.wait_for_function('''() => !document.getAnimations().some(animation =>
            animation.playState === 'running' &&
            Number.isFinite(animation.effect?.getComputedTiming().endTime))''')
        box = control.bounding_box()
        assert box and box['height'] >= 44 - 0.5, (width, 'target height', box)
        assert box['x'] >= -0.5 and box['x'] + box['width'] <= width + 1, (width, box)
        assert box['y'] >= -0.5 and box['y'] + box['height'] <= height + 1, (height, box)


def team_view(page, width):
    page.get_by_role('button', name='Réglages et outils', exact=True).click()
    page.get_by_role('menuitem', name='Voir le tour de parole', exact=True).click()
    expect(page.get_by_role('dialog', name='Le tour de parole', exact=True)).to_be_visible()


def timer_view(page, width):
    lineup = page.get_by_role('dialog', name='Le tour de parole', exact=True)
    if lineup.is_visible():
        lineup.get_by_role('button', name='Revenir au passage', exact=True).click()
        expect(lineup).not_to_be_visible()
    if width <= 800:
        page.get_by_role('group', name='Panneau du minuteur', exact=True).get_by_role(
            'button', name='Minuteur', exact=True).click()


def open_late_checkin(page, db, source, meter_value):
    timer_url = page.url
    assert urlparse(timer_url).path == '/timer', timer_url
    if source is not None:
        source.get_by_role('button', name='Fermer les réglages', exact=True).click()
        page.get_by_role('button', name='En attente', exact=True).click()
    modal = page.get_by_role('dialog', name='Un instant pour votre humeur', exact=True)
    expect(modal).to_be_visible()
    if source is not None:
        expect(source).not_to_be_visible()
    expect(page).to_have_url(timer_url)
    expect(modal.locator('#meter-catalogue-select')).to_have_value(meter_value)
    expect(modal.locator('#meter-catalogue-select')).to_be_disabled()
    expect(modal.locator('#random-meter-button')).to_be_disabled()
    expect(modal.get_by_role('button', name='Humeurs de l’équipe', exact=True)).to_have_count(0)
    expect(modal.get_by_role('button', name='Humeur 2 pour Alice', exact=True)).to_have_count(0)
    bob = next(person for person in db.team['roster'] if person['id'] == 'bob')
    expect(modal.get_by_role('button', name='Faire rejoindre Bob' if bob['mood'] else 'Humeur 3 pour Bob', exact=True)).to_be_enabled()
    enlarge = modal.get_by_role('button', name='Afficher la diapositive 2', exact=True)
    if db.remote:
        geometry(page, page.viewport_size['width'], page.viewport_size['height'], [enlarge])
    assert modal.locator('.late-checkin-list').evaluate('el => el.scrollHeight <= el.clientHeight + 2'), 'Late voting controls must not be clipped'
    if db.remote:
        stack = modal.locator('#meter-slide-stack')
        expect(stack.locator('img')).to_have_count(2)
        for index in range(1, len(REMOTE_SLIDES) + 1):
            image = stack.locator(f'#meter-page-{index}-slide')
            expect(image).to_be_attached()
            expect(image).to_have_js_property('complete', True)
            expect(image).not_to_have_js_property('naturalWidth', 0)
        page.evaluate('async () => { for (let i=0; i<3; i++) await new Promise(requestAnimationFrame); }')
        images = stack.locator('img')
        geometry(page, page.viewport_size['width'], page.viewport_size['height'], [enlarge, images.nth(0)])
        size = stack.evaluate('el => ({height: el.clientHeight, scroll: el.scrollHeight})')
        assert size['scroll'] <= size['height'] + 2, ('flip surface must not add vertical scrolling', size)
        layout = stack.evaluate('''el => {
            const rect = node => {const r = node.getBoundingClientRect();
                return {left:r.left,right:r.right,top:r.top,bottom:r.bottom};};
            return {stack:rect(el), images:[...el.querySelectorAll('img')].map(rect)};
        }''')
        for image in layout['images']:
            assert image['left'] >= layout['stack']['left'] - 1 and image['right'] <= layout['stack']['right'] + 1, layout
            assert image['top'] >= layout['stack']['top'] - 1 and image['bottom'] <= layout['stack']['bottom'] + 1, layout
        first, second = layout['images']
        assert abs(first['top'] - second['top']) <= 1 and abs(first['left'] - second['left']) <= 1, ('flip faces should overlap', layout)
        page.screenshot(path=os.path.join(os.environ.get('TEMP', '.'), f"scrum-late-modal-{page.viewport_size['width']}.png"))
    assert db.daily == db.meter and db.daily_posts == ([] if db.remote else [db.meter]), 'late modal must not reassign the daily meter'
    no_archive(page, db)
    return modal, timer_url


def close_late_checkin(page, db, modal, timer_url):
    if modal.is_visible():
        modal.get_by_role('button', name='Revenir au tour', exact=True).click()
    expect(modal).not_to_be_visible()
    expect(page).to_have_url(timer_url)
    assert db.daily == db.meter and db.daily_posts == ([] if db.remote else [db.meter])


def no_archive(page, db):
    assert not db.history_posts and not db.rounds
    expect(page.locator('#timer-page')).not_to_have_attribute('data-mode', 'results')
    expect(page.get_by_role('heading', name='Bilan du tour', exact=True)).to_have_count(0)
    expect(page.locator('.session-complete')).to_have_count(0)
    expect(page.get_by_role('region', name='Point quotidien du jour', exact=True)).to_have_count(0)


def run_case(browser, width, height, skip=False, late_at_end=False, remote=False, extra_postponed=False):
    context = browser.new_context(viewport={'width': width, 'height': height},
                                  reduced_motion='reduce', service_workers='block')
    emulate_fullscreen(context)
    install_browser_bootstrap(context, fullscreen=False, api_guard=False)
    context.add_init_script('window.__smokeNow=Date.now(); Date.now=()=>window.__smokeNow;')
    db = WorkspaceMock(remote)
    if remote:
        db.team['roster'][0]['mood'] = 1
        db.daily = deepcopy(db.meter)
    if extra_postponed:
        db.team['roster'].append({'id': 'charlie', 'name': 'Charlie', 'present': True, 'mood': None, 'moodUpdatedAt': None, 'moodSlide': None})
    meter_value = '0' if remote else '-2'
    context.route('**/api/**', db.api)
    context.route('**/mood-meters/catalog.json', lambda route: route.fulfill(json={'remote': True}))
    context.route('**/mood-meters/slides/**/*.svg', lambda route: route.fulfill(content_type='image/svg+xml', body='<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100"/>'))
    page = context.new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    try:
        page.goto(BASE + '/participants')
        saved(page)
        page.evaluate('Math.random=()=>0.999;')
        expect(page.get_by_text('Alice', exact=True)).to_be_visible()
        assert all(person['present'] for person in db.team['roster'])
        page.get_by_role('link', name='Humeurs', exact=True).click()
        expect(page.locator('#meter-catalogue-select')).to_have_value(meter_value)
        expect(page.locator('#meter-catalogue-select')).to_be_disabled()
        expect(page.locator('#random-meter-button')).to_be_disabled()
        expect(page.locator('#daily-meter-note')).to_contain_text('Verrouillé après le premier vote' if remote else 'Baromètre original sélectionné')
        assert db.daily == db.meter and db.daily_posts == ([] if remote else [db.meter])
        if width <= 800:
            page.get_by_role('group', name='Panneau du bilan', exact=True).get_by_role(
                'button', name='Humeurs de l’équipe', exact=True).click()
        continue_button = page.get_by_role('button', name='Continuer vers le minuteur', exact=False)
        expect(continue_button).to_be_disabled()
        alice_vote = page.get_by_role('button', name='Humeur 2 pour Alice', exact=True)
        alice_vote.click()
        saved(page)
        expect(alice_vote).to_have_attribute('aria-pressed', 'true')
        expect(page.locator('#meter-catalogue-select')).to_be_disabled()
        expect(page.locator('#random-meter-button')).to_be_disabled()
        expect(page.locator('#daily-meter-note')).to_contain_text('Verrouillé après le premier vote' if remote else 'Baromètre original sélectionné')
        expect(continue_button).to_be_disabled()
        for name in ['Bob', *(['Charlie'] if extra_postponed else [])]:
            if not page.get_by_role('button', name=f'Humeur 4 pour {name}', exact=True).count():
                page.get_by_role('navigation', name='Pages de la liste').get_by_role('button', name='Page suivante').click()
            page.get_by_role('button', name=f'Humeur 4 pour {name}', exact=True).click()
        saved(page)
        expect(continue_button).to_be_enabled()
        geometry(page, width, height, [continue_button])
        continue_button.click()
        expect(page.locator('#timer-page')).to_be_visible()
        saved(page)
        postponed = ['bob', *(['charlie'] if extra_postponed else [])]
        for person in db.team['roster']:
            if person['id'] in postponed:
                person.update({'mood': None, 'moodUpdatedAt': None, 'moodSlide': None})
        # Restore a pre-change checkpoint: new check-ins cannot postpone unanswered people.
        page.evaluate("""({id, postponed}) => {
            const key = 'standup.timer.tab.v1:' + id;
            const saved = JSON.parse(sessionStorage.getItem(key));
            const context = JSON.parse(saved.context);
            for (const person of context.roster) if (postponed.includes(person.id))
                Object.assign(person, {mood: null, moodUpdatedAt: null, moodSlide: null});
            for (const person of saved.timer.people) if (postponed.includes(person.id))
                Object.assign(person, {mood: null, moodUpdatedAt: null, moodSlide: null, postponed: true});
            saved.context = JSON.stringify(context);
            saved.postponed = postponed;
            saved.timer.activeId = 'alice';
            delete saved.activity;
            sessionStorage.setItem(key, JSON.stringify(saved));
        }""", {'id': TEAM_ID, 'postponed': postponed})
        page.reload()
        expect(page.locator('#speaker-name')).to_have_text('Alice')
        page.get_by_role('button', name='Démarrer', exact=True).click()
        expect(page.locator('#status-pill')).to_have_attribute('data-status', 'À la parole')
        expect(page.locator('#upcoming-speaker')).to_have_text('Fin du tour')
        advance(page, 5)
        expect(page.locator('#timer-display')).to_have_text('01:55')
        geometry(page, width, height, [page.locator('#start-button'),
                                      page.locator('#next-button'), page.locator('#manage-timer-button')])

        if late_at_end:
            advance(page, 115)
            expect(page.locator('#status-pill')).to_have_attribute('data-status', 'Temps écoulé')
            expect(page.get_by_role('dialog', name='Un instant pour votre humeur', exact=True)).not_to_be_visible()
            no_archive(page, db)
            page.locator('#next-button').click()
            modal, timer_url = open_late_checkin(page, db, None, meter_value)
            late_vote = modal.get_by_role('button', name='Humeur 4 pour Bob', exact=True)
            late_vote.scroll_into_view_if_needed()
            geometry(page, width, height, [late_vote])
            idle_time = page.locator('#timer-display').inner_text()
            advance(page, 15)
            expect(page.locator('#timer-display')).to_have_text(idle_time)
            late_vote.click()
            saved(page)
            if extra_postponed:
                expect(modal).to_be_visible()
                expect(modal.get_by_role('button', name='Humeur 3 pour Charlie', exact=True)).to_be_enabled()
                no_archive(page, db)
                modal.get_by_role('button', name='Humeur 3 pour Charlie', exact=True).click()
                saved(page)
            close_late_checkin(page, db, modal, timer_url)
            expect(page.locator('#speaker-name')).to_have_text('Bob')
            expect(page.locator('#status-pill')).to_have_attribute('data-status', 'Prêt à démarrer')
            no_archive(page, db)
            page.get_by_role('button', name='Démarrer', exact=True).click()
            advance(page, 6)
            page.locator('#next-button').click()
            if extra_postponed:
                expect(page.locator('#speaker-name')).to_have_text('Charlie')
                no_archive(page, db)
                advance(page, 6)
                page.locator('#next-button').click()
            expect(page.get_by_role('region', name='Point quotidien du jour', exact=True)).to_be_visible()
            saved(page)
            assert len(db.history_posts) == 1
            expected_moods = {'alice': 2, 'bob': 4, **({'charlie': 3} if extra_postponed else {})}
            assert {person['id']: person['mood'] for person in db.rounds[0]['people']} == expected_moods
            assert db.daily_posts == ([] if remote else [db.meter]), 'return must not assign a different meter'
            if remote:
                assert all(person['meterTitle'] == 'Même baromètre' for person in db.rounds[0]['people'])
            assert not db.unexpected and not errors, (db.unexpected, errors)
            print(f'PASS: {width}x{height} no automatic advance at expiry, automatic final mood modal and {2 if extra_postponed else 1} postponed speaker(s) rejoined')
            return

        # Speaking mode hides the sidebar: late votes must remain reachable in Modifier.
        page.locator('#manage-timer-button').click()
        dialog = page.get_by_role('dialog', name='Modifier le minuteur', exact=True)
        expect(dialog).to_be_visible()
        expect(page.locator('#status-pill')).to_have_attribute('data-status', 'En pause')
        modal, timer_url = open_late_checkin(page, db, dialog, meter_value)
        late_vote = modal.get_by_role('button', name='Humeur 3 pour Bob', exact=True)
        geometry(page, width, height, [late_vote])
        advance(page, 15)
        expect(page.locator('#timer-display')).to_have_text('01:55')
        late_vote.click()
        saved(page)
        close_late_checkin(page, db, modal, timer_url)
        expect(page.locator('#speaker-name')).to_have_text('Alice')
        expect(page.locator('#upcoming-speaker')).to_have_text('Bob')
        expect(page.locator('#timer-display')).to_have_text('01:55')
        bob = next(person for person in db.team['roster'] if person['id'] == 'bob')
        assert bob['present'] and bob['mood'] == 3 and bob['moodUpdatedAt'] and not db.team['postponed']
        expect(dialog).not_to_be_visible()
        expect(page.get_by_role('button', name='Reprendre', exact=True)).to_be_enabled()
        advance(page, 10)
        expect(page.locator('#timer-display')).to_have_text('01:55')
        no_archive(page, db)
        page.get_by_role('button', name='Reprendre', exact=True).click()
        advance(page, 3)
        expect(page.locator('#timer-display')).to_have_text('01:52')
        page.locator('#next-button').click()
        expect(page.locator('#speaker-name')).to_have_text('Bob')
        expect(page.locator('#status-pill')).to_have_attribute('data-status', 'À la parole')
        expect(page.locator('#start-button')).to_contain_text('Pause')
        advance(page, 4)
        expect(page.locator('#timer-display')).to_have_text('01:56')
        page.locator('[data-active-speaker]').get_by_role('button', name='Reporter le passage de Bob', exact=True).click()

        # Alice is done, Bob is still present/pending: this is NOT completion.
        expect(page.locator('#status-pill')).to_have_attribute('data-status', 'Personnes en attente')
        expect(page.locator('#speaker-name')).to_have_text('Personnes reportées')
        expect(page.locator('#start-button')).to_be_disabled()
        expect(page.locator('#next-button')).to_be_disabled()
        no_archive(page, db)
        choice = page.get_by_role('dialog', name='Un instant pour votre humeur', exact=True)
        expect(choice).to_be_visible()
        finish = choice.get_by_role('button', name='Terminer sans les personnes en attente', exact=True)
        geometry(page, width, height, [finish])
        if skip:
            finish.click()
            daily_round = page.get_by_role('region', name='Point quotidien du jour', exact=True)
            expect(daily_round).to_be_visible()
            saved(page)
            assert len(db.history_posts) == len(db.rounds) == 1
            assert [person['id'] for person in db.rounds[0]['people']] == ['alice']
            assert db.rounds[0]['people'][0]['speakingSeconds'] == 8
            assert next(person for person in db.team['roster'] if person['id'] == 'bob')['present']
            page.locator('#main-content').focus()
            page.keyboard.press('n')
            advance(page, 30)
            assert len(db.history_posts) == 1
            assert not db.unexpected and not errors, (db.unexpected, errors)
            print(f'PASS: {width}x{height} explicit finish without postponed Bob, only Alice archived once')
            return
        advance(page, 20)
        rejoin = choice.get_by_role('button', name='Faire rejoindre Bob', exact=True)
        expect(rejoin).to_be_enabled()
        geometry(page, width, height, [rejoin])
        no_archive(page, db)
        modal, timer_url = open_late_checkin(page, db, None, meter_value)
        modal.get_by_role('button', name='Faire rejoindre Bob', exact=True).click()
        saved(page)
        close_late_checkin(page, db, modal, timer_url)
        expect(choice).not_to_be_visible()
        expect(page.locator('#speaker-name')).to_have_text('Bob')
        expect(page.locator('#status-pill')).to_have_attribute('data-status', 'En pause')
        expect(page.locator('#timer-display')).to_have_text('01:56')
        advance(page, 10)
        expect(page.locator('#timer-display')).to_have_text('01:56')
        no_archive(page, db)
        page.get_by_role('button', name='Reprendre', exact=True).click()
        advance(page, 6)
        page.locator('#next-button').click()
        daily_round = page.get_by_role('region', name='Point quotidien du jour', exact=True)
        expect(daily_round).to_be_visible()
        expect(daily_round.get_by_role('heading', name='Bilan du jour', exact=True)).to_be_visible()
        saved(page)
        assert len(db.history_posts) == len(db.rounds) == 1
        archived = deepcopy(db.rounds[0])
        people = {person['id']: person for person in archived['people']}
        assert set(people) == {'alice', 'bob'}
        assert people['alice']['speakingSeconds'] == 8, people
        assert people['bob']['speakingSeconds'] == 10, people
        assert people['alice']['mood'] == 2 and people['bob']['mood'] == 3
        assert all(person['budgetSeconds'] == 120 and not person['timeUp'] for person in people.values())
        # Handoff shortcut with no active speaker and results rerenders must not archive again.
        page.locator('#main-content').focus()
        page.keyboard.press('n')
        advance(page, 30)
        if width < 1024:
            daily_round.get_by_role('button', name='Classement', exact=True).click()
        ranking = daily_round.locator('[data-dashboard-column="scores"]')
        expect(ranking.get_by_text('Alice', exact=True)).to_be_visible()
        expect(ranking.get_by_text('00:08 / 02:00', exact=True)).to_be_visible()
        if not ranking.get_by_text('Bob', exact=True).is_visible():
            ranking.get_by_role('navigation', name='Pages de la liste').get_by_role('button', name='Page suivante').click()
        expect(ranking.get_by_text('Bob', exact=True)).to_be_visible()
        expect(ranking.get_by_text('00:10 / 02:00', exact=True)).to_be_visible()
        saved(page)
        assert db.history_posts == [archived] and db.rounds == [archived]
        assert db.writes and not db.unexpected, db.unexpected
        assert db.daily_posts == ([] if remote else [db.meter])
        assert not errors, errors
        print(f'PASS: {width}x{height} original daily meter, late vote via paused Modifier, '
              'Alice progress retained, Bob postponed/waiting/rejoined, exactly one archive; mocked APIs only')
    finally:
        context.close()


def run_prestart_case(browser, width, height, existing_mood=None):
    context = browser.new_context(viewport={'width': width, 'height': height},
                                  reduced_motion='reduce', service_workers='block')
    emulate_fullscreen(context)
    install_browser_bootstrap(context, fullscreen=False, api_guard=False)
    context.add_init_script('window.__smokeNow=Date.now(); Date.now=()=>window.__smokeNow;')
    db = WorkspaceMock()
    db.team['roster'][0]['mood'] = 2
    db.team['roster'][1]['mood'] = existing_mood
    db.team['session'] = ['alice', 'bob']
    db.team['postponed'] = ['bob']
    db.daily = deepcopy(db.meter)
    seed_legacy_checkpoint(context, db)
    context.route('**/api/**', db.api)
    context.route('**/mood-meters/catalog.json', lambda route: route.fulfill(json={'remote': True}))
    page = context.new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    try:
        page.goto(BASE + '/timer')
        saved(page)
        expect(page.locator('#speaker-name')).to_have_text('Alice')
        expect(page.locator('#timer-display')).to_have_text('02:00')
        join = page.get_by_role('button', name='En attente', exact=True)
        geometry(page, width, height, [join])
        page.screenshot(path=os.path.join(os.environ.get('TEMP', '.'), f'scrum-prestart-timer-{width}-{existing_mood}.png'))
        join.click()
        modal = page.get_by_role('dialog', name='Un instant pour votre humeur', exact=True)
        expect(modal).to_be_visible()
        bob_before = deepcopy(db.team['roster'][1])
        if existing_mood is None:
            expect(modal.get_by_role('button', name='Faire rejoindre Bob', exact=True)).to_have_count(0)
            action = modal.get_by_role('button', name='Humeur 3 pour Bob', exact=True)
        else:
            expect(modal.get_by_role('button', name=re.compile('Humeur [1-4] pour Bob'))).to_have_count(0)
            action = modal.get_by_role('button', name='Faire rejoindre Bob', exact=True)
            expect(action).to_contain_text(f'Humeur {existing_mood}')
        geometry(page, width, height, [action])
        page.screenshot(path=os.path.join(os.environ.get('TEMP', '.'), f'scrum-prestart-{width}-{existing_mood}.png'))
        action.click()
        saved(page)
        expect(modal.get_by_role('status').filter(has_text='Toutes les personnes ont rejoint le tour')).to_be_visible()
        modal.get_by_role('button', name='Revenir au tour', exact=True).click()
        expect(modal).not_to_be_visible()
        expect(join).to_have_count(0)
        expect(page.locator('#speaker-name')).to_have_text('Alice')
        expect(page.locator('#upcoming-speaker')).to_have_text('Bob')
        expect(page.locator('#start-button')).to_contain_text('Démarrer')
        advance(page, 15)
        expect(page.locator('#timer-display')).to_have_text('02:00')
        assert db.team['postponed'] == []
        bob = db.team['roster'][1]
        assert bob['mood'] == (existing_mood or 3)
        if existing_mood is not None:
            assert bob == bob_before, 'An existing mood must not be rewritten'
        else:
            assert bob['moodUpdatedAt']
        no_archive(page, db)
        assert not db.unexpected and not errors, (db.unexpected, errors)
        print(f'PASS prestart join {width}x{height}: mood {existing_mood}, no automatic start or lost progress')
    finally:
        context.close()


def run_waiting_order_case(browser, width, height, passed=False):
    context = browser.new_context(viewport={'width': width, 'height': height},
                                  reduced_motion='reduce', service_workers='block')
    emulate_fullscreen(context)
    install_browser_bootstrap(context, fullscreen=False, api_guard=False)
    context.add_init_script('window.__smokeNow=Date.now(); Date.now=()=>window.__smokeNow;')
    db = WorkspaceMock()
    db.team['roster'] = [{'id': name.lower(), 'name': name, 'present': True,
                         'mood': None if name in ('Bob', 'Dana') else 2,
                         'moodUpdatedAt': None, 'moodSlide': None}
                        for name in ['Alice', 'Bob', 'Charlie', 'Dana']]
    db.team['session'] = ['alice', 'bob', 'charlie', 'dana']
    db.team['postponed'] = ['bob', 'dana']
    db.daily = deepcopy(db.meter)
    seed_legacy_checkpoint(context, db)
    context.route('**/api/**', db.api)
    context.route('**/mood-meters/catalog.json', lambda route: route.fulfill(json={'remote': True}))
    page = context.new_page()
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    key = 'standup.timer.tab.v1:' + TEAM_ID
    try:
        page.goto(BASE + '/timer')
        saved(page)
        if passed:
            page.locator('#start-button').click()
            advance(page, 5)
            expect(page.locator('#timer-display')).to_have_text('01:55')
            page.locator('#next-button').click()
            expect(page.locator('#speaker-name')).to_have_text('Charlie')
            advance(page, 3)
            expect(page.locator('#timer-display')).to_have_text('01:57')
        waiting_button = page.get_by_role('button', name='En attente', exact=True)
        geometry(page, width, height, [waiting_button])
        page.screenshot(path=os.path.join(os.environ.get('TEMP', '.'), f'scrum-waiting-{width}-{passed}.png'))
        waiting_button.click()
        modal = page.get_by_role('dialog', name='Un instant pour votre humeur', exact=True)
        expect(modal).to_be_visible()
        expect(page.get_by_role('dialog', name='Économiseur d’écran', exact=True)).not_to_be_visible()
        for name, mood in [('Bob', 3), ('Dana', 4)]:
            action = modal.get_by_role('button', name=f'Humeur {mood} pour {name}', exact=True)
            geometry(page, width, height, [action])
            action.click()
            saved(page)
        modal.get_by_role('button', name='Revenir au tour', exact=True).click()
        expected = ['alice', 'charlie', 'dana', 'bob'] if passed else ['alice', 'bob', 'charlie', 'dana']
        state = page.evaluate('key=>JSON.parse(sessionStorage.getItem(key)).timer', key)
        assert [person['id'] for person in state['people']] == expected, state
        assert state['running'] is False
        assert state['remaining'] == (117 if passed else 120)
        if passed:
            alice = next(person for person in state['people'] if person['id'] == 'alice')
            assert alice['done'] and alice['speakingSeconds'] == 5
        expect(page.locator('#speaker-name')).to_have_text('Charlie' if passed else 'Alice')
        expect(page.locator('#upcoming-speaker')).to_have_text('Dana' if passed else 'Bob')
        expect(waiting_button).to_have_count(0)
        idle = page.locator('#timer-display').inner_text()
        advance(page, 15)
        expect(page.locator('#timer-display')).to_have_text(idle)
        page.reload()
        saved(page)
        expect(page.locator('#speaker-name')).to_have_text('Charlie' if passed else 'Alice')
        expect(page.locator('#timer-display')).to_have_text(idle)
        restored = page.evaluate('key=>JSON.parse(sessionStorage.getItem(key)).timer', key)
        assert [person['id'] for person in restored['people']] == expected
        no_archive(page, db)
        assert not db.unexpected and not errors, (db.unexpected, errors)
        print(f'PASS waiting order {width}x{height}: passed={passed}, original/final positions, paused progress and reload')
    finally:
        context.close()


if __name__ == '__main__':
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            for width, height in SIZES:
                run_waiting_order_case(browser, width, height)
                run_waiting_order_case(browser, width, height, passed=True)
                run_prestart_case(browser, width, height)
                run_prestart_case(browser, width, height, existing_mood=3)
                run_case(browser, width, height)
                run_case(browser, width, height, skip=True)
                run_case(browser, width, height, late_at_end=True)
                run_case(browser, width, height, late_at_end=True, remote=True)
            run_case(browser, 1366, 768, late_at_end=True, extra_postponed=True)
            run_prestart_case(browser, 568, 320)
            run_prestart_case(browser, 568, 320, existing_mood=3)
        finally:
            browser.close()