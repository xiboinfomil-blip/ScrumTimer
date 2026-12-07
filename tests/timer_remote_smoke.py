"""Local-only, fail-closed remote smoke: two contexts, shared in-memory transport.

No request to an application API is allowed through to Neon/Redis. Run directly
with Python; BROWSER_TEST_URL may only select localhost port 3001.
"""
from copy import deepcopy
import base64
import os
from pathlib import Path
import re
import tempfile
import time
import struct
import zlib
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright
from browser_bootstrap import (
    TEAM_ID, install_browser_bootstrap, mauritius_day, team_fixture, team_options,
)


BASE = os.environ.get('BROWSER_TEST_URL', 'http://localhost:3001').rstrip('/')
assert BASE in ('http://localhost:3001', 'http://127.0.0.1:3001'), 'Local port 3001 only'
SIZES = [(320, 568), (390, 844), (768, 1024), (1024, 576), (1366, 768), (1920, 1080)]
PAIR_ID, OWNER, CONTROL = 'i' * 43, 'o' * 43, 'c' * 43
REMOTE_URL = f'{BASE}/remote#{PAIR_ID}.{CONTROL}'
MAX_COMMAND_MS = 2500
COMMAND_ACTIONS = ('start', 'pause', 'previous', 'next', 'restart', 'penalty', 'black-screen', 'list-previous', 'list-next',
                   'scroll-up', 'scroll-down',
                   'participant-previous', 'participant-next', 'attendance-toggle',
                   'participant-continue', 'mood-1', 'mood-2', 'mood-3', 'mood-4', 'mood-postpone', 'mood-continue',
                   'activity-choice', 'activity-select', 'activity-text')


def dismiss_install(phone):
    """Dismiss only the expected automatic install dialog, never action dialogs."""
    install = phone.get_by_role('dialog', name='Installer la télécommande', exact=True)
    install.get_by_role('button', name='Continuer dans le navigateur', exact=True).click()
    expect(install).not_to_be_visible()


def open_phone(phone, url):
    """Dismiss the real automatic install dialog once per newly loaded document."""
    # A fragment-only goto is otherwise same-document: the pairing effect runs
    # only on mount, so it would not test an explicitly scanned invalid link.
    phone.goto('about:blank')
    phone.goto(url)
    dismiss_install(phone)


def checkpoint(host):
    return host.evaluate("key => JSON.parse(sessionStorage.getItem(key)).timer",
                         f'standup.timer.tab.v1:{TEAM_ID}')


def current_person(timer):
    return next(person for person in timer['people'] if person['id'] == timer['activeId'])


def post_command(phone, action, version, request_id='92345678-1234-4234-8234-123456789abc'):
    return phone.evaluate("""async command => {
        const phoneId = localStorage.getItem('standup.companion.phone.v1');
        if (!phoneId) throw new Error('The test phone must be paired.');
        const response = await fetch('/api/timer-remote', {method:'POST',
            headers:{'Content-Type':'application/json', Authorization:'Bearer ' + command.token,
                'X-Remote-Phone-Id':phoneId},
            body:JSON.stringify({operation:'command', id:command.id, command:{
                requestId:command.requestId, action:command.action, version:command.version}})});
        return response.status;
    }""", {'id': PAIR_ID, 'token': CONTROL, 'action': action,
           'version': version, 'requestId': request_id})


def expected_score(person):
    """Independent fixed-time formula; archive must include retries AND manual -50s."""
    elapsed = round(person['speakingSeconds'], 3)
    if elapsed < 1 or person['budgetSeconds'] <= 0:
        return None
    if elapsed <= 5:
        points = 0
    elif elapsed <= 105:
        points = max(125, min(1000, (elapsed - 5) * 10))
    elif elapsed <= 120:
        closing = elapsed - 105
        points = 1000 - 5 * min(closing, 5) - 10 * min(max(closing - 5, 0), 5) - 15 * min(max(closing - 10, 0), 5)
    else:
        points = max(125, 850 - 50 * int((elapsed - 120) // 10))
    points = int(points + 0.5)
    retries = min(200, max(0, person['attempts'] - 1) * 100)
    return max(0, (max(125, points - retries) if points else 0) - person.get('manualPenalty', 0))


def now_ms():
    return int(time.time() * 1000)


def measured_command(host, phone, action, label, measurements):
    """Warm localhost UI observations over mocked transport, NOT real-network timings.

    Start before Playwright's click (including actionability); phone confirmation
    requires the authoritative running/paused UI, not POST acceptance/status.
    Both observations share one 2500 ms budget, rather than two full timeouts.
    """
    running = action == 'start'
    button = phone.get_by_role('button', name=(
        'Démarrer / reprendre' if running else 'Mettre en pause'), exact=True)
    confirmed = phone.get_by_role('button', name=(
        'Mettre en pause' if running else 'Démarrer / reprendre'), exact=True)
    expect(button).to_be_enabled()
    started = time.perf_counter()
    host_ms = phone_ms = None

    def budget():
        return max(1, MAX_COMMAND_MS - (time.perf_counter() - started) * 1000)

    try:
        button.click(timeout=budget())
        expect(host.locator('#start-button')).to_contain_text(
            'Pause' if running else re.compile('Démarrer|Reprendre'), timeout=budget())
        host_ms = (time.perf_counter() - started) * 1000
        expect(confirmed).to_be_enabled(timeout=budget())
        expect(phone.get_by_role('region', name='Passage en cours').get_by_text(
            'En cours' if running else 'En pause', exact=True)).to_be_visible(timeout=budget())
        phone_ms = (time.perf_counter() - started) * 1000
        assert host_ms <= MAX_COMMAND_MS and phone_ms <= MAX_COMMAND_MS, (
            label, action, host_ms, phone_ms, MAX_COMMAND_MS)
        measurements.append((label, action, host_ms, phone_ms))
    finally:
        elapsed_ms = (time.perf_counter() - started) * 1000
        observed = lambda value: 'NOT CONFIRMED' if value is None else f'{value:.1f}ms'
        print(f'LATENCY {label} {action}: click-to-host={observed(host_ms)} '
              f'click-to-phone-confirmed={observed(phone_ms)} elapsed={elapsed_ms:.1f}ms '
              f'limit={MAX_COMMAND_MS}ms (warm localhost, mocked APIs; '
              'sequential assertion observations, not real-network latency)', flush=True)


class MockAPIs:
    """One dictionary-backed server shared by separately registered contexts."""

    def __init__(self):
        self.entries = {}
        self.drop_sync = False
        self.commands = []
        self.acks = []
        self.deletes = []
        self.calls = []
        self.creates = []
        self.reads = []
        self.archived = []
        self.revision = 1
        self.team = team_fixture(['Alice <safe>', 'Bob', 'Charlie'])
        for person in self.team['roster']:
            person.update(mood=2, moodUpdatedAt=None)
        self.daily = {'day': mauritius_day(), 'meter': None}

    @staticmethod
    def status(entry, now):
        if entry['hostSeenAt'] is None or entry['snapshot'] is None:
            return 'waiting'
        return 'online' if now <= entry['leaseUntil'] and now - entry['hostSeenAt'] <= 6000 else 'stale'

    @staticmethod
    def pending(entry, now):
        command = entry['pending']
        return command if command and 0 <= now - command['createdAt'] <= 5000 else None

    @staticmethod
    def allowed(snapshot, command):
        if not snapshot or snapshot['blocked'] or snapshot['version'] != command['version']:
            return False
        action = command['action']
        if action in ('scroll-up', 'scroll-down'):
            return (not snapshot.get('blackScreen') and snapshot['page'] != 'idle'
                    and snapshot.get('scroll', {}).get('up' if action == 'scroll-up' else 'down', False))
        if action in ('list-previous', 'list-next'):
            index = command.get('targetIndex', -1)
            lists = snapshot.get('lists', [])
            if snapshot.get('blackScreen') or not isinstance(index, int) or not 0 <= index < len(lists):
                return False
            current = lists[index]
            return current['page'] > 0 if action == 'list-previous' else current['page'] + 1 < current['pages']
        if snapshot['page'] == 'participants':
            if action == 'participant-continue':
                return snapshot['canContinue']
            if action == 'attendance-toggle':
                index = command.get('targetIndex', -1)
                return isinstance(index, int) and 0 <= index < len(snapshot['participants'])
            return action in ('participant-previous', 'participant-next') and bool(snapshot['activeId']) and snapshot['participantCount'] > 1
        if snapshot['page'] == 'mood':
            if action == 'mood-continue':
                return snapshot['canContinue']
            if action in ('participant-previous', 'participant-next'):
                return bool(snapshot['activeId']) and snapshot['participantCount'] > 1
            index = command.get('targetIndex', -1)
            if not isinstance(index, int) or not 0 <= index < len(snapshot['participants']):
                return False
            person = snapshot['participants'][index]
            if action == 'mood-postpone':
                return person['present'] and snapshot['canPostpone']
            if action.startswith('activity-'):
                activity = snapshot.get('activity')
                if not person['present'] or not activity:
                    return False
                if action == 'activity-choice':
                    return 0 <= command['choiceIndex'] < len(activity['choices'])
                if action == 'activity-text':
                    return activity['textEnabled'] and index == snapshot['participantIndex'] and activity['selected'][index] == command['choiceIndex']
                return action == 'activity-select'
            return action in ('mood-1', 'mood-2', 'mood-3', 'mood-4') and person['present'] and snapshot['canVote']
        if snapshot['page'] != 'timer' or not snapshot['activeId'] or snapshot['completed'] >= snapshot['total']:
            return False
        if snapshot.get('blackScreen', False):
            return action in ('black-screen', 'start')
        if action == 'start':
            return not snapshot['running']
        if action == 'pause':
            return snapshot['running']
        if action == 'previous':
            return any(not person['postponed'] for person in snapshot['participants'][:snapshot['participantIndex']])
        if action == 'penalty':
            return snapshot.get('manualPenalty', 0) <= 999950
        return action in ('next', 'restart', 'black-screen')

    def remote(self, route):
        request = route.request
        method = request.method
        body = request.post_data_json if method in ('POST', 'DELETE') else {}
        operation = body.get('operation') if method == 'POST' else method
        self.calls.append(operation)
        now = now_ms()

        def reply(data, status=200):
            route.fulfill(status=status, json=deepcopy(data), headers={'Cache-Control': 'no-store'})

        if operation == 'create':
            assert request.headers.get('x-team-id') == TEAM_ID
            previous = self.entries.get(PAIR_ID)
            if previous and previous['leaseUntil'] > now and previous['expiresAt'] > now:
                reply({'error': 'Host lease already held'}, 409)
                return
            owner = chr(ord('o') + len(self.creates)) * 43
            self.entries[PAIR_ID] = {
                'snapshot': None, 'hostSeenAt': None, 'leaseUntil': 0,
                'expiresAt': now + 14400000, 'pending': None,
                'lastCommandId': None, 'lastCommandVersion': None,
                'owner': owner, 'phoneId': None, 'phoneLeaseUntil': 0, 'phoneEnabled': True,
            }
            self.entries[PAIR_ID]['leaseUntil'] = now + 10000
            pair = {'id': PAIR_ID, 'owner': owner, 'control': CONTROL,
                    'expiresAt': now + 14400000, 'serverNow': now,
                    'transport': 'shared', 'reusable': True}
            self.creates.append(deepcopy(pair))
            reply(pair, 201)
            return
        assert operation in ('GET', 'DELETE', 'sync', 'command', 'phone-enable', 'phone-disconnect', 'phone-leave'), operation
        pair_id = parse_qs(urlsplit(request.url).query).get('id', [None])[0] if method == 'GET' else body.get('id')
        entry = self.entries.get(pair_id)
        # Permanent control capabilities remain valid without an active host.
        # Authenticate BEFORE the missing-entry branch (never accept arbitrary scans).
        if operation in ('GET', 'command', 'phone-leave') and (pair_id != PAIR_ID or
                request.headers.get('authorization') != f'Bearer {CONTROL}'):
            reply({'error': 'Télécommande indisponible.'}, 401)
            return
        if not entry or entry['expiresAt'] <= now:
            if operation == 'GET':
                self.reads.append({'status': 'waiting', 'snapshot': None, 'http': 200})
                reply({'snapshot': None, 'status': 'waiting', 'serverNow': now, 'transport': 'shared'})
            else:
                reply({'error': 'Télécommande indisponible.'}, 409 if operation == 'command' else 401)
            return
        token = entry['owner'] if operation in ('sync', 'DELETE', 'phone-enable', 'phone-disconnect') else CONTROL
        if request.headers.get('authorization') != f'Bearer {token}':
            reply({'error': 'Télécommande indisponible.'}, 401)
            return
        phone_id = request.headers.get('x-remote-phone-id')
        if operation == 'GET':
            if not phone_id:
                reply({'error': 'Télécommande indisponible.'}, 400)
                return
            if not entry['phoneEnabled']:
                reply({'error': 'Télécommande indisponible.', 'code': 'REMOTE_PHONE_DISCONNECTED'}, 409)
                return
            if entry['phoneId'] and entry['phoneLeaseUntil'] > now and entry['phoneId'] != phone_id:
                reply({'error': 'Télécommande indisponible.', 'code': 'REMOTE_PHONE_IN_USE'}, 409)
                return
            entry.update(phoneId=phone_id, phoneLeaseUntil=now + 15000)
        if operation == 'phone-enable':
            entry['phoneEnabled'] = True
            reply({'enabled': True, 'phoneConnected': bool(entry['phoneId'])})
            return
        if operation == 'phone-disconnect':
            entry.update(phoneEnabled=False, phoneId=None, phoneLeaseUntil=0)
            reply({'disconnected': True, 'phoneConnected': False})
            return
        if operation == 'phone-leave':
            if phone_id and entry['phoneId'] == phone_id:
                entry.update(phoneId=None, phoneLeaseUntil=0)
            reply({'disconnected': True, 'phoneConnected': bool(entry['phoneId'])})
            return
        if operation == 'DELETE':
            del self.entries[pair_id]
            self.deletes.append(pair_id)
            reply({'revoked': True, 'transport': 'shared'})
            return
        if operation == 'sync':
            if self.drop_sync:
                reply({'error': 'Simulated host transport outage'}, 503)
                return
            snapshot = deepcopy(body['snapshot'])
            assert isinstance(snapshot.get('blackScreen', False), bool), snapshot
            manual_penalty = snapshot.get('manualPenalty', 0)
            assert type(manual_penalty) is int and 0 <= manual_penalty <= 1000000, snapshot
            snapshot['deadline'] = now + snapshot['remaining'] * 1000 if snapshot['running'] else 0
            entry.update(snapshot=snapshot, hostSeenAt=now,
                         leaseUntil=min(entry['expiresAt'], now + 10000))
            entry['pending'] = self.pending(entry, now)
            if body.get('ack'):
                self.acks.append(body['ack'])
                if entry['pending'] and entry['pending']['id'] == body['ack']:
                    entry['pending'] = None
        elif operation == 'command':
            command = body['command']
            if not phone_id or entry['phoneId'] != phone_id or entry['phoneLeaseUntil'] <= now:
                reply({'error': 'Télécommande indisponible.'}, 409)
                return
            required = {'requestId', 'action', 'version'}
            targets_person = command.get('action') in ('attendance-toggle', 'list-previous', 'list-next') or command.get('action', '').startswith('activity-') or command.get('action', '').startswith('mood-') and command.get('action') != 'mood-continue'
            extra = ({'choiceIndex'} if command['action'] == 'activity-choice' else {'text', 'choiceIndex'} if command['action'] == 'activity-text' else set())
            assert set(command) == required | ({'targetIndex'} if targets_person else set()) | extra, command
            if targets_person:
                assert type(command['targetIndex']) is int and 0 <= command['targetIndex'] < 100
            assert command['action'] in COMMAND_ACTIONS, command
            assert re.fullmatch(r'[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}', command['requestId'])
            if (self.status(entry, now) != 'online' or not self.allowed(entry['snapshot'], command)
                    or self.pending(entry, now) or entry['lastCommandId'] == command['requestId']
                    or entry['lastCommandVersion'] == command['version']):
                reply({'error': 'Télécommande indisponible.'}, 409)
                return
            entry['pending'] = {'id': command['requestId'], 'action': command['action'],
                                'version': command['version'], 'createdAt': now,
                                **({'targetIndex': command['targetIndex']} if targets_person else {}),
                                **{key: command[key] for key in extra}}
            entry.update(lastCommandId=command['requestId'], lastCommandVersion=command['version'])
            self.commands.append(deepcopy(entry['pending']))
            reply({'accepted': True, 'command': entry['pending'], 'serverNow': now, 'transport': 'shared'})
            return
        waiting = operation == 'GET' and entry['leaseUntil'] <= now
        state = {'snapshot': None if waiting else entry['snapshot'],
                 'status': 'waiting' if waiting else self.status(entry, now)}
        if operation == 'GET':
            self.reads.append({**deepcopy(state), 'http': 200})
        reply({**state,
             'serverNow': now, 'transport': 'shared',
             'phoneConnected': bool(entry['phoneId'] and entry['phoneLeaseUntil'] > now),
               **({'command': self.pending(entry, now), 'consumedVersion': entry['lastCommandVersion']}
                  if operation == 'sync' else {})})

    def register(self, context):
        context.route('**/api/timer-remote*', self.remote)
        context.route('**/api/teams', lambda route: route.fulfill(json=team_options(member_count=3)))
        context.route('**/api/jira', lambda route: route.fulfill(json={'connected': False}))

        def team_api(route):
            assert route.request.headers.get('x-team-id') == TEAM_ID
            if route.request.method == 'PUT':
                self.team = deepcopy(route.request.post_data_json['team'])
                self.revision += 1
                route.fulfill(json={'revision': self.revision})
            else:
                assert route.request.method == 'GET'
                route.fulfill(json={'team': self.team, 'revision': self.revision})

        def daily_api(route):
            assert route.request.headers.get('x-team-id') == TEAM_ID
            if route.request.method == 'POST' and self.daily['meter'] is None:
                self.daily['meter'] = route.request.post_data_json
            else:
                assert route.request.method == 'GET'
            route.fulfill(json=self.daily)

        def readonly(route, data):
            assert route.request.method == 'GET', f'Unexpected write: {route.request.url}'
            route.fulfill(json=data)

        def history_api(route):
            if route.request.method == 'POST':
                self.archived.append(deepcopy(route.request.post_data_json))
            else:
                assert route.request.method == 'GET'
            route.fulfill(json={'rounds': self.archived, 'day': mauritius_day()})

        context.route('**/api/team', team_api)
        context.route('**/api/daily-meter', daily_api)
        context.route('**/api/history', history_api)
        context.route('**/api/daily-hints', lambda route: readonly(route, {'day': mauritius_day(), 'hints': []}))
        context.route('**/api/meeting-settings', lambda route: readonly(route, {
            'prompts': ['Qu’avez-vous fait hier ?', 'Sur quoi travaillez-vous ?', 'Que ferez-vous aujourd’hui ?'], 'revision': 0}))
        context.route('**/mood-meters/catalog.json', lambda route: route.fulfill(json={'remote': True}))
        context.route('**/api/mood-meters/catalog', lambda route: readonly(route, []))


def geometry(page, label, failures, *, host=False, timer=True):
    # Wait for responsive layout and finite entrance/tap animations, not ambient loops.
    if not host and timer:
        expect(page.get_by_label('Temps restant', exact=True)).to_be_visible()
        expect(page.get_by_role('region', name='Passage en cours').locator('svg circle')).to_have_count(0)
        expect(page.get_by_role('region', name='Commandes à distance')).to_be_visible()
    page.wait_for_function("""host => document.querySelector(host ? '.site-header' : 'main')
        .getAnimations({subtree:true}).every(animation => animation.playState !== 'running' ||
            !Number.isFinite(animation.effect?.getComputedTiming().endTime))""", arg=host)
    report = page.evaluate("""host => {
        const root = host ? document.querySelector('.site-header') : document.querySelector('main');
        const box = root.getBoundingClientRect();
        const controls = [...root.querySelectorAll('button, a, input, select')]
            .filter(el => el.getClientRects().length && getComputedStyle(el).visibility !== 'hidden')
            .map(el => { const b = el.getBoundingClientRect(); return {
                name: el.getAttribute('aria-label') || el.textContent.trim(),
                x:b.x, right:b.right, width:b.width, height:b.height}; });
        const contrastFailures = [];
        if (!host) {
            // Canvas resolves computed Tailwind oklch colors to actual sRGB bytes.
            // Do not parse rgb() strings or infer contrast from utility names.
            const canvas = document.createElement('canvas');
            canvas.width = canvas.height = 1;
            const ctx = canvas.getContext('2d', {colorSpace: 'srgb', willReadFrequently: true});
            const rgba = color => {
                ctx.clearRect(0, 0, 1, 1);
                ctx.fillStyle = color;
                ctx.fillRect(0, 0, 1, 1);
                return [...ctx.getImageData(0, 0, 1, 1).data];
            };
            const over = (foreground, background) => {
                const alpha = foreground[3] / 255;
                return foreground.slice(0, 3).map((channel, i) =>
                    channel * alpha + background[i] * (1 - alpha));
            };
            const background = el => {
                const layers = [];
                for (let node = el; node; node = node.parentElement)
                    layers.unshift(rgba(getComputedStyle(node).backgroundColor));
                // Source-over ancestor backgrounds, with white as the page fallback.
                return layers.reduce((back, layer) => over(layer, back), [255, 255, 255]);
            };
            const luminance = rgb => rgb.map(channel => {
                const value = channel / 255;
                return value <= .04045 ? value / 12.92 : ((value + .055) / 1.055) ** 2.4;
            }).reduce((sum, value, i) => sum + value * [.2126, .7152, .0722][i], 0);
            const ratio = (a, b) => {
                const first = luminance(a), second = luminance(b);
                return (Math.max(first, second) + .05) / (Math.min(first, second) + .05);
            };
            const enabled = el => el && !el.matches(':disabled, [aria-disabled="true"]')
                && el.getClientRects().length && getComputedStyle(el).visibility !== 'hidden';
            const next = root.querySelector('button[aria-label="Passage suivant"]');
            if (enabled(next)) {
                const style = getComputedStyle(next);
                const back = background(next);
                const text = over(rgba(style.color), back);
                const contrast = ratio(text, back);
                if (contrast < 4.5)
                    contrastFailures.push({name: 'Passage suivant', check: 'text / background >= 4.5',
                        color: style.color, background: style.backgroundColor, contrast});
            }
            // Only the three secondary controls, not labels, icons or disabled scenes.
            for (const button of root.querySelectorAll('section[aria-label="Autres commandes"] button')) {
                if (!enabled(button)) continue;
                const style = getComputedStyle(button);
                const inside = background(button), outside = background(button.parentElement);
                for (const side of ['Top', 'Right', 'Bottom', 'Left']) {
                    const borderColor = style[`border${side}Color`];
                    const border = over(rgba(borderColor), inside);
                    const contrast = Math.min(ratio(border, inside), ratio(border, outside));
                    if (parseFloat(style[`border${side}Width`]) === 0
                            || ['none', 'hidden'].includes(style[`border${side}Style`]) || contrast < 3)
                        contrastFailures.push({name: button.getAttribute('aria-label') || button.textContent.trim(),
                            check: 'border / control and parent backgrounds >= 3', side, borderColor, contrast});
                }
            }
        }
        return {width: innerWidth, document: document.documentElement.scrollWidth,
            scroll: root.scrollWidth, client: root.clientWidth, left:box.left, right:box.right,
            controls, contrastFailures};
    }""", host)
    for failure in report['contrastFailures']:
        failures.append((label, 'enabled remote control contrast', failure))
    if (report['document'] > report['width'] + 1 or report['scroll'] > report['client'] + 1
            or report['left'] < -1 or report['right'] > report['width'] + 1):
        failures.append((label, 'horizontal overflow', report))
    for control in report['controls']:
        if (control['width'] < 43.99 or control['height'] < 43.99
                or control['x'] < -1 or control['right'] > report['width'] + 1):
            failures.append((label, 'touch target / horizontal clipping', control))


def main():
    failures = []
    measurements = []
    screenshots = Path(tempfile.mkdtemp(prefix='scrum-timer-remote-'))
    print(f'Screenshots: {screenshots}', flush=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for motion, phone_size in ((motion, size) for motion in ('reduce', 'no-preference')
                       for size in ((320, 568), (390, 844))):
            api = MockAPIs()
            host_context = browser.new_context(viewport={'width': 1366, 'height': 768}, reduced_motion=motion, service_workers='block')
            phone_context = browser.new_context(viewport={'width': phone_size[0], 'height': phone_size[1]}, reduced_motion=motion, service_workers='block')
            second_phone_context = browser.new_context(viewport={'width': phone_size[0], 'height': phone_size[1]}, reduced_motion=motion, service_workers='block')
            host_guard = install_browser_bootstrap(host_context)
            # Only the expected install modal is dismissed explicitly by open_phone.
            phone_guard = install_browser_bootstrap(phone_context, intro=False, fullscreen=False)
            second_phone_guard = install_browser_bootstrap(second_phone_context, intro=False, fullscreen=False)
            api.register(host_context)
            api.register(phone_context)
            api.register(second_phone_context)
            errors = []
            host, phone, second_phone = host_context.new_page(), phone_context.new_page(), second_phone_context.new_page()
            phone_calls = []
            phone.on('request', lambda request: phone_calls.append(request.method)
                     if urlsplit(request.url).path == '/api/timer-remote' else None)
            for page in (host, phone):
                page.on('pageerror', lambda error: errors.append(str(error)))
            try:
                host.goto(BASE + '/participants')
                expect(host.locator('#participants-page')).to_be_visible()
                host.get_by_role('button', name='Télécommande mobile', exact=True).hover()
                pairing = host.get_by_role('dialog', name='Télécommande mobile', exact=True)
                expect(pairing).to_have_attribute('aria-modal', 'false')
                expect(pairing.locator('[data-testid="remote-qr"] svg')).to_be_visible()
                expect(pairing.get_by_role('button', name='Désactiver', exact=True)).to_have_count(0)
                pairing.hover()
                expect(pairing).to_be_visible()
                qr_path = pairing.locator('[data-testid="remote-qr"] svg').inner_html()
                open_phone(phone, REMOTE_URL)
                expect(phone.get_by_text('En ligne', exact=True)).to_be_visible()
                expect(pairing).not_to_be_visible()
                connected_icon = host.locator('#remote-pairing-button')
                expect(connected_icon).to_have_attribute('aria-pressed', 'true')
                expect(connected_icon).to_be_enabled()
                expect(host.get_by_role('button', name='Déconnecter le téléphone', exact=True)).to_be_visible()
                open_phone(second_phone, REMOTE_URL)
                expect(second_phone.get_by_text('Un autre téléphone est déjà connecté', exact=False).first).to_be_visible()
                second_phone.goto('about:blank')
                attendance_list = phone.get_by_role('list', name='Présences de l’équipe')
                expect(attendance_list.get_by_role('listitem')).to_have_count(3)
                for name in ('Alice <safe>', 'Bob', 'Charlie'):
                    expect(attendance_list.get_by_text(name, exact=True)).to_be_visible()
                alice_absent = phone.get_by_role('button', name='Marquer absent(e) · Alice <safe>', exact=True)
                expect(alice_absent).to_be_enabled()
                alice_absent.click()
                alice_present = phone.get_by_role('button', name='Marquer présent(e) · Alice <safe>', exact=True)
                expect(alice_present).to_be_enabled()
                expect(host.locator('#attendance-absent')).to_contain_text('Alice <safe>')
                bob_absent = phone.get_by_role('button', name='Marquer absent(e) · Bob', exact=True)
                bob_absent.click()
                bob_present = phone.get_by_role('button', name='Marquer présent(e) · Bob', exact=True)
                bob_present.click()
                alice_present.click()
                assert [command.get('targetIndex') for command in api.commands] == [0, 0, 2, 2], api.commands
                phone.get_by_role('button', name='Continuer vers les humeurs', exact=True).click()
                expect(host.locator('#mood-page')).to_be_visible(timeout=20000)
                mood_list = phone.get_by_role('list', name='Humeurs de l’équipe')
                expect(mood_list.get_by_role('listitem').first).to_be_visible()
                mood_paged = mood_list.get_by_text('Bob', exact=True).count() == 0
                if mood_paged:
                    phone.get_by_role('button', name='Page suivante · Humeurs', exact=True).click()
                bob_mood = mood_list.get_by_role('listitem').filter(has_text='Bob')
                expect(bob_mood).to_be_visible()
                mood_four = bob_mood.get_by_role('button', name='Humeur 4 pour Bob', exact=True)
                expect(mood_four).to_be_enabled()
                mood_four.click()
                phone.wait_for_timeout(1000)
                assert mood_four.get_attribute('aria-pressed') == 'true', {
                    'commands': api.commands[-3:], 'snapshot': api.entries[PAIR_ID]['snapshot'],
                    'roster': api.team['roster'], 'phoneStatus': phone.get_by_role('status').all_text_contents(),
                }
                mood_four.click()
                expect(mood_four).to_have_attribute('aria-pressed', 'false')
                expect(mood_list.get_by_text('Humeur à renseigner', exact=False)).to_be_visible()
                mood_three = bob_mood.get_by_role('button', name='Humeur 3 pour Bob', exact=True)
                mood_three.click()
                expect(mood_three).to_have_attribute('aria-pressed', 'true')
                phone.get_by_role('button', name='Continuer vers le minuteur', exact=True).click()
                expect(host.locator('#timer-page')).to_be_visible(timeout=10000)
                expect(host.locator('#speaker-name')).to_be_visible()
                first = host.locator('#speaker-name').inner_text()
                expect(phone.get_by_role('region', name='Passage en cours')).to_be_visible()
                expect(phone.get_by_role('region', name='Passage en cours').get_by_role('heading', level=2)).to_have_text(first)
                start = phone.get_by_role('button', name='Démarrer / reprendre', exact=True)
                expect(start).to_be_enabled()
                previous_button = phone.get_by_role('button', name='Passage précédent', exact=True)
                expect(previous_button).to_be_disabled()
                expect(phone.get_by_role('navigation', name=re.compile(r'^Pages · '))).to_have_count(len(api.entries[PAIR_ID]['snapshot'].get('lists', [])))
                expect(phone.get_by_role('list', name='Progression du point quotidien')).to_have_count(0)
                expect(phone.get_by_role('dialog')).to_have_count(0)
                expect(phone.get_by_role('button', name='Fermer l’introduction', exact=True)).to_have_count(0)
                expect(phone.get_by_role('button', name='Entrer en plein écran', exact=True)).to_have_count(0)

                label = f'{motion} {phone_size[0]}x{phone_size[1]}'
                measured_command(host, phone, 'start', label + ' initial', measurements)
                pause = phone.get_by_role('button', name='Mettre en pause', exact=True)
                expect(pause).to_be_enabled()
                # Replay one accepted command concurrently: no extra acceptance,
                # toggle, or speaker handoff. This checks the MOCK contract only.
                accepted = deepcopy(api.commands[-1])
                before_burst = len(api.commands)
                statuses = phone.evaluate("""async ({id, token, command}) =>
                    Promise.all(Array.from({length:3}, async () => {
                        const response = await fetch('/api/timer-remote', {method:'POST',
                            headers:{'Content-Type':'application/json', Authorization:`Bearer ${token}`,
                                'X-Remote-Phone-Id':localStorage.getItem('standup.companion.phone.v1')},
                            body:JSON.stringify({operation:'command', id, command})});
                        return response.status;
                    }))""", {'id': PAIR_ID, 'token': CONTROL, 'command': {
                        'requestId': accepted['id'], 'action': accepted['action'],
                        'version': accepted['version']}})
                assert statuses == [409, 409, 409], statuses
                assert len(api.commands) == before_burst, api.commands
                expect(host.locator('#start-button')).to_contain_text('Pause')
                expect(host.locator('#speaker-name')).to_have_text(first)
                expect(pause).to_be_enabled()
                print(f'PASS duplicate burst {label}: 3 concurrent replays -> {statuses}; '
                      '0 extra accepted commands (mocked transport only)', flush=True)
                # Ensure a measured score above the grace period, without changing
                # clocks independently across the paired transport contexts.
                host.wait_for_timeout(6000)
                measured_command(host, phone, 'pause', label + ' initial', measurements)
                expect(start).to_be_enabled()
                baseline = checkpoint(host)
                first_person = deepcopy(current_person(baseline))
                assert first_person['speakingSeconds'] >= 6, first_person
                penalty = phone.get_by_role('button', name='Pénalité de 50 points', exact=True)
                restart = phone.get_by_role('button', name='Redémarrer', exact=True)
                restart_dialog = phone.get_by_role('dialog', name='Redémarrer ce passage ?', exact=True)
                black = phone.get_by_role('button', name='Économiseur d’écran', exact=True)
                restore = phone.get_by_role('button', name='Quitter l’économiseur', exact=True)
                host_overlay = host.get_by_role('dialog', name='Économiseur d’écran', exact=True)
                host_restore = host_overlay.get_by_role('button', name='Revenir au minuteur', exact=True).first
                expect(host_overlay).to_be_visible()
                host_restore.click()
                expect(host_overlay).not_to_be_visible()
                expect(restart).to_be_enabled()

                # No/cancel is local only and retains the exact paused checkpoint.
                before_cancel = len(api.commands)
                restart.click()
                expect(restart_dialog).to_be_visible()
                expect(restart_dialog).to_contain_text(first)
                expect(restart_dialog).to_contain_text('Le temps déjà parlé et les pénalités sont conservés')
                restart_dialog.get_by_role('button', name='Non', exact=True).click()
                expect(restart_dialog).not_to_be_visible()
                assert checkpoint(host) == baseline
                assert len(api.commands) == before_cancel

                # Confirmation is tied to its snapshot version, not a stale Yes.
                restart.click()
                expect(restart_dialog).to_be_visible()
                host.locator('#start-button').click()
                expect(restart_dialog).not_to_be_visible()
                expect(pause).to_be_enabled()
                host.locator('#start-button').click()
                expect(start).to_be_enabled()
                host_restore.click()
                expect(host_overlay).not_to_be_visible()
                assert len(api.commands) == before_cancel

                before_penalty = checkpoint(host)
                before_penalty_commands = len(api.commands)
                penalty.click()
                penalty_dialog = phone.get_by_role('dialog', name='Ajouter une pénalité ?', exact=True)
                expect(penalty_dialog).to_be_visible()
                expect(penalty_dialog).to_contain_text(first)
                penalty_dialog.get_by_role('button', name='Annuler', exact=True).click()
                expect(penalty_dialog).not_to_be_visible()
                assert checkpoint(host) == before_penalty
                assert len(api.commands) == before_penalty_commands
                penalty.click()
                expect(penalty_dialog).to_be_visible()
                expect(penalty_dialog).to_contain_text(first)
                penalty_dialog.get_by_role('button', name='Ajouter −50 points', exact=True).click()
                expect(penalty_dialog).not_to_be_visible()
                expect(phone.get_by_text('Pénalités manuelles : −50 points', exact=True)).to_be_visible()
                expect(penalty).to_be_enabled()
                penalized = checkpoint(host)
                expected = deepcopy(before_penalty)
                current_person(expected)['manualPenalty'] = 50
                assert penalized == expected, (penalized, expected)

                # Paused restart resets ONLY the countdown/turn flags, retaining
                # order, current speaker, spoken time, budget, attempts and penalty.
                restart.click()
                restart_dialog.get_by_role('button', name='Oui, redémarrer', exact=True).click()
                expect(restart_dialog).not_to_be_visible()
                expect(start).to_be_enabled()
                expect(host.locator('#timer-display')).to_have_text(
                    f"{api.team['duration'] // 60:02d}:{api.team['duration'] % 60:02d}")
                restarted = checkpoint(host)
                assert restarted['people'] == penalized['people']
                assert restarted['activeId'] == penalized['activeId']
                assert restarted['remaining'] == restarted['turnTotal'] == api.team['duration']
                assert not restarted['running'] and not restarted['turnStarted']
                assert restarted['deadline'] == 0
                assert not restarted['ended'] and not restarted['warned']
                start.click()
                expect(pause).to_be_enabled()
                assert current_person(checkpoint(host))['attempts'] == current_person(penalized)['attempts'] + 1

                # The full-screen screensaver dialog covers the host and pauses it.
                black.click()
                expect(host_overlay).to_be_visible()
                expect(restore).to_be_enabled()
                expect(start).to_be_enabled()
                expect(restart).to_be_disabled()
                expect(penalty).to_be_disabled()
                expect(phone.get_by_role('button', name='Passage suivant', exact=True)).to_be_disabled()
                expect(phone.get_by_text('Économiseur actif · minuteur en pause.', exact=True)).to_be_visible()
                overlay_geometry = host_overlay.locator('[data-testid="timer-screensaver"]').evaluate("""el => {
                    const b = el.getBoundingClientRect();
                    return {x:b.x,y:b.y,width:b.width,height:b.height,
                        viewportWidth:innerWidth,viewportHeight:innerHeight,
                        background:getComputedStyle(el).backgroundColor};
                }""")
                assert overlay_geometry == {'x': 1, 'y': 1, 'width': overlay_geometry['viewportWidth'] - 2,
                    'height': overlay_geometry['viewportHeight'] - 2, 'viewportWidth': 1366,
                    'viewportHeight': 768, 'background': 'rgb(244, 248, 250)'}, overlay_geometry
                hidden = checkpoint(host)
                assert not hidden['running']
                assert current_person(hidden)['manualPenalty'] == 50
                blocked_version = api.entries[PAIR_ID]['snapshot']['version']
                before_blocked = len(api.commands)
                for action in ('pause', 'next', 'restart', 'penalty'):
                    assert post_command(phone, action, blocked_version) == 409, action
                assert len(api.commands) == before_blocked
                restore.click()
                expect(host_overlay).not_to_be_visible()
                expect(start).to_be_enabled()
                host.wait_for_timeout(750)
                assert checkpoint(host) == hidden, 'Restoring must never resume or charge paused time'

                # A running restart also pauses, preserves cumulative metrics and
                # never increments attempts until an explicit later start.
                start.click()
                expect(pause).to_be_enabled()
                before_running_restart = checkpoint(host)
                restart.click()
                restart_dialog.get_by_role('button', name='Oui, redémarrer', exact=True).click()
                expect(start).to_be_enabled()
                running_restarted = checkpoint(host)
                assert not running_restarted['running']
                assert running_restarted['remaining'] == api.team['duration']
                assert current_person(running_restarted)['attempts'] == current_person(before_running_restart)['attempts']
                assert current_person(running_restarted)['speakingSeconds'] >= current_person(before_running_restart)['speakingSeconds']
                assert current_person(running_restarted)['manualPenalty'] == 50
                assert running_restarted['activeId'] == baseline['activeId']
                expect(host_overlay).to_be_visible()
                host_restore.click()
                expect(host_overlay).not_to_be_visible()
                # Paused activation + local host restore is another non-resuming path.
                black.click()
                expect(host_overlay).to_be_visible()
                expect(restore).to_be_enabled()
                host_restore.click()
                expect(host_overlay).not_to_be_visible()
                expect(start).to_be_enabled()
                assert checkpoint(host) == running_restarted

                # Expired delivery is acknowledged/retired without executing; an
                # old action/version cannot cross the restart/restore boundary.
                stale_version = api.entries[PAIR_ID]['snapshot']['version']
                for action in ('restart', 'penalty', 'black-screen'):
                    assert post_command(phone, action, accepted['version']) == 409
                stale_id = '82345678-1234-4234-8234-123456789abc'
                api.entries[PAIR_ID].update(pending={'id': stale_id, 'action': 'penalty',
                    'version': stale_version, 'createdAt': now_ms() - 5001},
                    lastCommandId=stale_id, lastCommandVersion=stale_version)
                with phone.expect_response(lambda response: response.request.method == 'GET'
                        and '/api/timer-remote?' in response.url
                        and (response.json().get('snapshot') or {}).get('version') != stale_version
                        and (response.json().get('snapshot') or {}).get('version')
                            == api.entries[PAIR_ID]['snapshot']['version']
                        and api.entries[PAIR_ID]['pending'] is None):
                    phone.evaluate('() => new Promise(requestAnimationFrame)')
                phone.evaluate('() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
                assert checkpoint(host) == running_restarted
                assert post_command(phone, 'penalty', stale_version) == 409
                finished_first = deepcopy(current_person(running_restarted))
                next_button = phone.get_by_role('button', name='Passage suivant', exact=True)
                next_button.click()
                expect(phone.get_by_text('Terminer ce passage ?', exact=True)).to_be_visible()
                geometry(phone, (motion, 'confirmation'), failures)
                phone.get_by_role('button', name='Annuler', exact=True).click()
                expect(next_button).to_be_visible()
                expect(host.locator('#speaker-name')).to_have_text(first)
                assert [c['action'] for c in api.commands] == [
                    'attendance-toggle', 'attendance-toggle',
                    'attendance-toggle', 'attendance-toggle',
                    'participant-continue', *(['list-next'] if mood_paged else []),
                    'mood-4', 'mood-4', 'mood-3', 'mood-continue',
                    'start', 'pause', 'penalty', 'restart', 'start', 'black-screen',
                    'black-screen', 'start', 'restart', 'black-screen'], api.commands
                next_button.click()
                phone.get_by_role('button', name='Confirmer', exact=True).click()
                expect(host.locator('#speaker-name')).not_to_have_text(first)
                second = host.locator('#speaker-name').inner_text()
                expect(phone.get_by_role('region', name='Passage en cours').get_by_role('heading', level=2)).to_have_text(second)
                expect(pause).to_be_enabled()
                expect(previous_button).to_be_enabled()
                active_row = phone.locator('[data-remote-active="true"]')
                expect(active_row).to_have_count(1)
                expect(active_row).to_contain_text(second)
                expect(host.locator('#start-button')).to_contain_text('Pause')
                assert current_person(checkpoint(host))['manualPenalty'] == 0, 'Penalty must not follow the next speaker'
                previous_button.click()
                expect(host.locator('#speaker-name')).to_have_text(first)
                expect(active_row).to_contain_text(first)
                expect(previous_button).to_be_disabled()
                next_button.click()
                phone.get_by_role('button', name='Confirmer', exact=True).click()
                expect(host.locator('#speaker-name')).to_have_text(second)
                final_first = next(person for person in checkpoint(host)['people'] if person['id'] == finished_first['id'])
                assert final_first['speakingSeconds'] >= finished_first['speakingSeconds']
                finished_first = deepcopy(final_first)
                expect(host.locator('#speaker-name')).to_have_text(second)

                for width, height in (SIZES if phone_size[0] == 390 else [phone_size]):
                    phone.set_viewport_size({'width': width, 'height': height})
                    geometry(phone, (motion, width, height), failures)
                    if width in (390, 1366):
                        image = screenshots / f'remote-{motion}-{width}.png'
                        phone.screenshot(path=str(image), full_page=True)
                        print(f'SCREENSHOT {image}', flush=True)
                host.set_viewport_size({'width': 320, 'height': 568})
                geometry(host, (motion, 'host-header', 320), failures, host=True)

                api.drop_sync = True
                expect(phone.get_by_text('Hors ligne', exact=True)).to_be_visible()
                expect(phone.get_by_role('button', name='Mettre en pause', exact=True)).to_be_disabled()
                expect(next_button).to_be_disabled()
                expect(restart).to_be_disabled()
                expect(penalty).to_be_disabled()
                expect(black).to_be_disabled()
                expect(phone.get_by_label('Temps restant', exact=True)).to_have_text('—:—')
                api.drop_sync = False
                expect(phone.get_by_text('En ligne', exact=True)).to_be_visible()
                expect(pause).to_be_enabled()

                phone.set_viewport_size({'width': phone_size[0], 'height': phone_size[1]})
                host.locator('#remote-pairing-button').click()
                expect(phone.get_by_text('Cette télécommande a été déconnectée depuis l’ordinateur', exact=False).first).to_be_visible()
                host.get_by_role('link', name='Accueil du point quotidien Infomil Mauritius', exact=True).click()
                host.wait_for_url('**/teams*')
                expect(phone.get_by_text('Hors ligne', exact=True)).to_be_visible()
                expect(phone.locator('p[role="status"]')).to_contain_text('Votre équipe est associée')
                expect(phone.get_by_role('button', name='Démarrer / reprendre', exact=True)).to_have_count(0)
                expect(next_button).to_have_count(0)
                expect(restart).to_have_count(0)
                expect(penalty).to_have_count(0)
                expect(black).to_have_count(0)
                assert api.deletes == [PAIR_ID], api.deletes
                assert not api.entries
                assert api.reads[-1] == {'status': 'waiting', 'snapshot': None, 'http': 200}
                geometry(phone, (motion, phone_size, 'disabled-waiting'), failures, timer=False)
                # Keep the same phone document open: polling must recover unaided.
                phone_document = phone.evaluate('performance.timeOrigin')
                new_lease_commands = len(api.commands)
                host.goto(BASE + '/timer')
                expect(host.locator('#speaker-name')).to_be_visible()
                host.get_by_role('button', name='Télécommande mobile', exact=True).click()
                expect(pairing.locator('[data-testid="remote-qr"] svg')).to_be_visible()
                assert len(api.creates) == 2, {
                    'pairCreations': len(api.creates),
                    'status': pairing.get_by_role('status').all_text_contents(),
                }
                expect(pairing.locator('[data-testid="remote-qr"] svg')).to_be_visible()
                assert pairing.locator('[data-testid="remote-qr"] svg').inner_html() == qr_path
                assert len(api.creates) == 2
                old, new = api.creates
                assert old['id'] == new['id'] == PAIR_ID
                assert old['control'] == new['control'] == CONTROL
                assert old['owner'] != new['owner']
                rejected = host.evaluate("""async pair => {
                    const response = await fetch('/api/timer-remote', {method:'DELETE',
                        headers:{'Content-Type':'application/json', Authorization:`Bearer ${pair.owner}`},
                        body:JSON.stringify({id:pair.id})});
                    return response.status;
                }""", old)
                assert rejected == 401, 'Old host owner must not revoke the new lease'
                pairing.get_by_role('button', name='Fermer la connexion mobile', exact=True).click()
                expect(phone.get_by_text('En ligne', exact=True)).to_be_visible()
                expect(pause).to_be_enabled()
                assert phone.evaluate('performance.timeOrigin') == phone_document
                measured_command(host, phone, 'pause', label + ' re-enabled', measurements)
                expect(start).to_be_enabled()

                saved = phone.evaluate("localStorage.getItem('standup.companion.team.v1')")
                assert saved == f'{PAIR_ID}.{CONTROL}'
                open_phone(phone, BASE + '/remote')
                expect(phone.get_by_text('En ligne', exact=True)).to_be_visible()
                assert not urlsplit(phone.url).fragment
                expect(start).to_be_enabled()
                measured_command(host, phone, 'start', label + ' remembered', measurements)
                expect(pause).to_be_enabled()

                open_phone(phone, BASE + '/remote#invalid.link')
                expect(phone.locator('p[role="status"]')).to_contain_text('Ce lien est incomplet')
                expect(phone.get_by_role('button', name='Démarrer / reprendre', exact=True)).to_have_count(0)
                before = len(phone_calls)
                phone.wait_for_timeout(1200)  # Include at least one normal polling period.
                assert len(phone_calls) == before, 'Malformed fragment must not call remote API'
                assert phone.evaluate("localStorage.getItem('standup.companion.team.v1')") == saved
                open_phone(phone, BASE + '/remote')
                expect(phone.get_by_text('En ligne', exact=True)).to_be_visible()
                expect(pause).to_be_enabled()
                phone.get_by_role('button', name='Oublier cette équipe sur ce téléphone', exact=True).click()
                dismiss_install(phone)
                expect(phone.locator('p[role="status"]')).to_contain_text('Ce lien est incomplet')
                assert phone.evaluate("localStorage.getItem('standup.companion.team.v1')") is None
                assert urlsplit(phone.url).path == '/remote' and not urlsplit(phone.url).fragment, phone.url
                after_forget = len(phone_calls)
                phone.wait_for_timeout(1200)
                assert len(phone_calls) == after_forget, 'Forgotten pairing must stop polling'
                expect(phone.get_by_role('button', name='Oublier cette équipe sur ce téléphone', exact=True)).to_have_count(0)
                open_phone(phone, BASE + '/remote')
                expect(phone.locator('p[role="status"]')).to_contain_text('Ce lien est incomplet')
                assert [c['action'] for c in api.commands] == [
                    'attendance-toggle', 'attendance-toggle',
                    'attendance-toggle', 'attendance-toggle',
                    'participant-continue', *(['list-next'] if mood_paged else []),
                    'mood-4', 'mood-4', 'mood-3', 'mood-continue',
                    'start', 'pause', 'penalty', 'restart', 'start', 'black-screen',
                    'black-screen', 'start', 'restart', 'black-screen', 'next',
                    'previous', 'next', 'pause', 'start'], api.commands
                deadline = time.monotonic() + 5
                while not all(c['id'] in api.acks for c in api.commands) and time.monotonic() < deadline:
                    host.wait_for_timeout(100)
                assert all(c['id'] in api.acks for c in api.commands), (api.commands, api.acks)
                assert len(api.commands) == 24 + int(mood_paged), api.commands
                for commands in (api.commands[:new_lease_commands], api.commands[new_lease_commands:]):
                    assert len({c['version'] for c in commands}) == len(commands), commands
                # Complete with native host controls after forgetting the phone.
                # Archived score is derived from preserved speaking time, retries
                # and the -50 deduction, without adding score UI to the timer.
                host.locator('#next-button').click()
                expect(host.locator('#speaker-name')).not_to_have_text(second)
                host.locator('#next-button').click()
                expect(host.get_by_role('heading', name='Bilan du jour', exact=True)).to_be_visible()
                assert len(api.archived) == 1, api.archived
                archive = api.archived[0].get('round', api.archived[0])
                archived_first = next(person for person in archive['people'] if person['id'] == finished_first['id'])
                assert archived_first['speakingSeconds'] == finished_first['speakingSeconds']
                assert archived_first['budgetSeconds'] == finished_first['budgetSeconds']
                assert archived_first['score'] == expected_score(finished_first), (archived_first, finished_first)
                without_manual = {**finished_first, 'manualPenalty': 0}
                assert archived_first['score'] == max(0, expected_score(without_manual) - 50)
                assert len(archive['people']) == 3
                open_phone(phone, REMOTE_URL)
                expect(phone.get_by_text('En ligne', exact=True)).to_be_visible()
                phone.evaluate("window.dispatchEvent(new Event('pagehide'))")
                deadline = time.monotonic() + 3
                while api.entries[PAIR_ID]['phoneId'] is not None and time.monotonic() < deadline:
                    host.wait_for_timeout(50)
                assert api.entries[PAIR_ID]['phoneId'] is None, 'pagehide must release its own lease'
                phone.close()
                phone = phone_context.new_page()
                phone.on('pageerror', lambda error: errors.append(str(error)))
                open_phone(phone, REMOTE_URL)
                expect(phone.get_by_text('En ligne', exact=True)).to_be_visible()
                host.get_by_role('button', name='Déconnecter le téléphone', exact=True).click()
                expect(phone.get_by_text('Cette télécommande a été déconnectée depuis l’ordinateur', exact=False).first).to_be_visible()
                expect(host.get_by_role('button', name='Télécommande mobile', exact=True)).to_be_enabled()
                phone.close()
                host.get_by_role('button', name='Télécommande mobile', exact=True).click()
                pairing = host.get_by_role('dialog', name='Télécommande mobile', exact=True)
                pairing.get_by_role('button', name='Réactiver la connexion', exact=True).click()
                open_phone(second_phone, REMOTE_URL)
                expect(second_phone.get_by_text('En ligne', exact=True)).to_be_visible()
                expect(host.locator('#remote-pairing-button')).to_have_attribute('aria-pressed', 'true')
                expect(pairing).not_to_be_visible()
                assert not errors, errors
                host_guard.assert_no_unexpected_api()
                phone_guard.assert_no_unexpected_api()
                second_phone_guard.assert_no_unexpected_api()
                print(f'PASS {motion} {phone_size}: route-aware pairing/actions, state-bound restart Yes/No, retained metrics/retries/manual score, black-screen guards and remote/local restore without resume, stale/expired recovery, permanent QR waiting/re-enable/fresh owner, remembered pairing/invalid explicit/forget', flush=True)
            except Exception:
                entry = api.entries.get(PAIR_ID, {})
                print('REMOTE STATE', {
                    'commands': api.commands[-3:], 'acks': api.acks[-3:],
                    'snapshot': entry.get('snapshot'), 'pending': entry.get('pending'),
                }, flush=True)
                for label, page in (('host', host), ('phone', phone)):
                    if page.is_closed():
                        continue
                    image = screenshots / f'failure-{motion}-{label}.png'
                    page.screenshot(path=str(image), full_page=True)
                    print(f'FAILURE SCREENSHOT {image}', flush=True)
                raise
            finally:
                second_phone_context.close()
                phone_context.close()
                host_context.close()
        browser.close()
    for failure in failures:
        print(f'GEOMETRY BUG: {failure}', flush=True)
    assert not failures, f'{len(failures)} geometry failures; see reports above'
    assert len(measurements) == 16, measurements
    for action in ('start', 'pause'):
        samples = [sample for sample in measurements if sample[1] == action]
        for index, target in ((2, 'host'), (3, 'phone-confirmed')):
            values = [sample[index] for sample in samples]
            print(f'LATENCY RANGE {action} click-to-{target}: '
                  f'{min(values):.1f}..{max(values):.1f}ms; n={len(values)}; '
                  f'limit={MAX_COMMAND_MS}ms (warm localhost, mocked APIs only)', flush=True)
    print('PASS: timer remote local smoke, 4 phone lifecycle cases + 12 viewport/motion geometry combinations; mocked APIs only, no Neon writes', flush=True)


def synchronized_smoke():
    screenshots = Path(tempfile.mkdtemp(prefix='scrum-synchronized-'))
    print(f'Screenshots: {screenshots}', flush=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        for motion in ('reduce', 'no-preference'):
            api = MockAPIs()
            api.team = team_fixture([f'Participant {index:02d}' for index in range(1, 13)])
            deck_id = 'deck-1234567890abcdef1234'
            slide_root = f'/mood-meters/slides/{deck_id}'
            api.daily['meter'] = {'meterId': deck_id, 'title': 'Baromètre partagé'}
            meter_context = {'meterId': deck_id, 'title': 'Baromètre partagé', 'image': f'{slide_root}/second.svg', 'slideNumber': 2}
            api.team['currentMoodSlide'] = deepcopy(meter_context)
            for person in api.team['roster']:
                person.update(mood=2, moodUpdatedAt=None, moodSlide=deepcopy(meter_context))
            host_context = browser.new_context(viewport={'width': 1366, 'height': 768}, reduced_motion=motion, service_workers='block')
            phone_context = browser.new_context(viewport={'width': 390, 'height': 844}, reduced_motion=motion, service_workers='block')
            host_guard = install_browser_bootstrap(host_context)
            phone_guard = install_browser_bootstrap(phone_context, intro=False, fullscreen=False)
            api.register(host_context)
            api.register(phone_context)
            def chunk(kind, data):
                return struct.pack('!I', len(data)) + kind + data + struct.pack('!I', zlib.crc32(kind + data))
            png = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('!IIBBBBB', 1, 1, 8, 2, 0, 0, 0))
            png += chunk(b'IDAT', zlib.compress(b'\x00\x20\x5f\x9d')) + chunk(b'IEND', b'')
            picture = 'data:image/png;base64,' + base64.b64encode(png).decode()
            artwork = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 540">' + ''.join(
                f'<image x="{left}" y="{top}" width="300" height="200" href="{picture}"/>'
                for left, top in ((50, 20), (50, 300), (600, 300), (600, 20))) + '</svg>'
            downloads = []
            host_context.route('**/api/daily-hints', lambda route: route.fulfill(json={'day': mauritius_day(), 'hints': [{'participantId': person['id'], 'hint': '**Avancement partagé**\n\n- API terminée\n- Tests en cours', 'revision': 1} for person in api.team['roster']]}))
            host_context.route('**/api/mood-meters/catalog', lambda route: route.fulfill(json=[{'remoteId': deck_id, 'title': 'Baromètre partagé', 'slides': []}]))
            host_context.route(f'**/api/mood-meters/decks/{deck_id}', lambda route: route.fulfill(json={'title': 'Baromètre partagé', 'slides': [f'{slide_root[1:]}/first.svg', f'{slide_root[1:]}/second.svg']}))
            host_context.route(f'**/api/mood-meters/decks/{deck_id}/titles', lambda route: route.fulfill(json={'titles': ['Un', 'Deux', 'Trois', 'Quatre']}))
            def slide_api(route):
                downloads.append(urlsplit(route.request.url).path)
                route.fulfill(content_type='image/svg+xml', body=artwork)
            host_context.route(f'**{slide_root}/*.svg*', slide_api)
            host, phone = host_context.new_page(), phone_context.new_page()
            errors = []
            for page in (host, phone):
                page.on('pageerror', lambda error: errors.append(str(error)))
            try:
                host.goto(BASE + '/participants')
                expect(host.locator('#participants-page')).to_be_visible()
                open_phone(phone, REMOTE_URL)
                expect(phone.get_by_text('En ligne', exact=True)).to_be_visible()

                def matching(host_rows, phone_list):
                    host.wait_for_function("() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => requestAnimationFrame(resolve))))")
                    expect(phone_list.get_by_role('listitem')).to_have_count(host_rows.count())
                    names = host_rows.locator('strong, .person-name').all_text_contents()
                    if not names:
                        names = host_rows.locator('.person-name').all_text_contents()
                    for name in names:
                        expect(phone_list).to_contain_text(name.strip())

                def fitted_rows(section):
                    return section.locator('.paginated-list > ul, .paginated-list > ol').evaluate("""list => {
                        const rows = [...list.children];
                        const css = getComputedStyle(list);
                        const gap = parseFloat(css.rowGap) || 0;
                        const available = list.clientHeight - (parseFloat(css.paddingTop) || 0) - (parseFloat(css.paddingBottom) || 0);
                        const rowHeight = rows[0].getBoundingClientRect().height;
                        const capacity = Math.max(1, Math.floor((available + gap) / (rowHeight + gap)));
                        const box = list.getBoundingClientRect();
                        return {capacity, count:rows.length, fits:rows.every(row => {
                            const rect = row.getBoundingClientRect();
                            return rect.top >= box.top - 1 && rect.bottom <= box.bottom + 1;
                        })};
                    }""")

                presence = phone.get_by_role('list', name='Présences de l’équipe', exact=True)
                host_presence = host.locator('#attendance-present')
                capacities = []
                for width, height in ((390, 568), (1366, 768), (1920, 1080)):
                    host.set_viewport_size({'width': width, 'height': height})
                    matching(host_presence.locator('li'), presence)
                    measured = fitted_rows(host_presence)
                    assert measured['fits'] and measured['count'] == min(12, measured['capacity']), (width, height, measured)
                    capacities.append(measured['count'])
                    phone.screenshot(path=str(screenshots / f'adaptive-phone-{motion}-{height}.png'))
                    host.screenshot(path=str(screenshots / f'adaptive-host-{motion}-{height}.png'))
                assert capacities[0] < capacities[1] <= capacities[2] and capacities[1] > 3, capacities
                host.set_viewport_size({'width': 1366, 'height': 768})
                matching(host_presence.locator('li'), presence)
                host_presence.get_by_role('button', name='Page suivante', exact=True).click()
                matching(host_presence.locator('li'), presence)
                phone.get_by_role('button', name='Page précédente · Présents', exact=True).click()
                expect(host_presence).to_contain_text('Participant 01')
                matching(host_presence.locator('li'), presence)

                host.get_by_role('navigation', name='Navigation du point quotidien', exact=True).get_by_role('link', name='Humeurs', exact=True).click()
                mood_list = phone.get_by_role('list', name='Humeurs de l’équipe', exact=True)
                expect(mood_list).to_be_visible()
                host.set_viewport_size({'width': 390, 'height': 568})
                host.locator('#mood-page [data-view]').evaluate("(element) => { element.style.minHeight = '1600px'; }")
                scroll_down = phone.get_by_role('button', name='Faire défiler l’écran principal vers le bas', exact=True)
                scroll_up = phone.get_by_role('button', name='Faire défiler l’écran principal vers le haut', exact=True)
                expect(scroll_down).to_be_enabled()
                expect(scroll_up).to_be_disabled()
                for position in (10, 200, 400):
                    expect(scroll_down).to_be_enabled()
                    scroll_down.click()
                    host.wait_for_function("(position) => document.querySelector('#mood-page').scrollTop > position", arg=position)
                expect(scroll_up).to_be_enabled()
                for _ in range(3):
                    expect(scroll_up).to_be_enabled()
                    scroll_up.click()
                host.wait_for_function("document.querySelector('#mood-page').scrollTop < 1")
                expect(scroll_up).to_be_disabled()
                assert [command['action'] for command in api.commands[-6:]] == ['scroll-down'] * 3 + ['scroll-up'] * 3
                host.locator('#mood-page [data-view]').evaluate("(element) => { element.style.minHeight = ''; }")
                host.set_viewport_size({'width': 1366, 'height': 768})
                expect(host.locator('#meter-page-1-slide')).to_have_js_property('complete', True)
                expect(host.locator('#meter-page-2-slide')).to_have_js_property('complete', True)
                mood_section = host.locator('section[aria-labelledby="mood-team-title"]')
                matching(mood_section.locator('li'), mood_list)
                assert fitted_rows(mood_section)['fits']
                host_next = mood_section.get_by_role('button', name='Page suivante', exact=True)
                host_next.click()
                host_names = mood_section.locator('li strong').all_text_contents()
                for name in host_names:
                    expect(mood_list).to_contain_text(name.strip().split('Humeur')[0].strip())
                phone.get_by_role('button', name='Page précédente · Humeurs', exact=True).click()
                expect(mood_section.get_by_role('button', name='Page précédente', exact=True)).to_be_disabled()
                host.get_by_role('button', name='Continuer vers le minuteur', exact=True).click()
                expect(host.locator('#timer-page')).to_be_visible()
                order = phone.get_by_role('list', name='Ordre de parole', exact=True)
                expect(order).to_contain_text(host.locator('#speaker-name').inner_text())
                host.get_by_role('button', name='Réglages et outils', exact=True).click()
                host.get_by_role('menuitem', name='Voir le tour de parole', exact=True).click()
                lineup = host.get_by_role('dialog', name='Le tour de parole', exact=True)
                matching(lineup.locator('.person-row'), order)
                assert order.get_by_role('listitem').count() > 3
                measured = fitted_rows(lineup)
                assert measured['fits'] and measured['count'] == min(12, measured['capacity']), measured
                lineup.get_by_role('button', name='Page suivante', exact=True).click()
                matching(lineup.locator('.person-row'), order)
                lineup.get_by_role('button', name='Revenir au passage', exact=True).click()
                expect(phone.get_by_role('button', name='Page précédente · Tour de parole', exact=True)).to_be_enabled()
                phone.get_by_role('button', name='Page précédente · Tour de parole', exact=True).click()
                expect(order).to_contain_text('Participant 01')
                expect(host.get_by_role('group', name='Contenu du point', exact=True)).to_have_count(0)
                expect(host.locator('.daily-prompts')).to_be_visible()
                expect(host.locator('.daily-prompts')).to_contain_text('Avancement partagé')
                expect(host.locator('[data-testid="current-speaker-mood"]')).to_be_visible()
                expect(host.locator('[data-mood-picture] img')).to_have_attribute('src', picture)
                assert downloads.count(f'{slide_root}/first.svg') == 1, downloads
                assert downloads.count(f'{slide_root}/second.svg') == 1, downloads

                start = phone.get_by_role('button', name='Démarrer / reprendre', exact=True)
                start.click()
                expect(phone.get_by_role('button', name='Mettre en pause', exact=True)).to_be_enabled()
                host.locator('#start-button').click()
                saver = host.get_by_role('dialog', name='Économiseur d’écran', exact=True)
                expect(saver).to_be_visible()
                expect(saver.locator('[data-scene]')).to_have_count(1)
                expect(saver.get_by_role('button', name='Horloge', exact=True)).to_have_count(0)
                expect(start).to_be_enabled()
                expect(phone.get_by_role('button', name='Passage suivant', exact=True)).to_be_disabled()
                scene = saver.locator('[data-testid="timer-screensaver"]')
                expect(scene).to_have_attribute('data-motion', 'paused' if motion == 'reduce' else 'running')
                if motion == 'no-preference':
                    assert host.locator('[data-screensaver-decor]').evaluate("""async el => {
                        const before = el.firstElementChild.style.transform;
                        for (let frame = 0; frame < 20; frame++) await new Promise(requestAnimationFrame);
                        return before !== el.firstElementChild.style.transform;
                    }""")
                for width, height in SIZES:
                    host.set_viewport_size({'width': width, 'height': height})
                    expect(saver.get_by_role('button', name='Reprendre le passage', exact=True)).to_be_in_viewport()
                    host.wait_for_function("""() => {
                        const box = document.querySelector('[data-testid="timer-screensaver"]').getBoundingClientRect();
                        return box.x <= 1 && box.y <= 1 &&
                            box.width >= innerWidth - 2 && box.height >= innerHeight - 2;
                    }""")
                    assert host.evaluate('document.documentElement.scrollWidth <= innerWidth')
                    box = scene.bounding_box()
                    assert box and box['x'] <= 1 and box['y'] <= 1 and box['width'] >= width - 2 and box['height'] >= height - 2, box
                    if width in (320, 1366):
                        host.screenshot(path=str(screenshots / f'screensaver-{motion}-{width}.png'))
                snapshot = next(iter(api.entries.values()))['snapshot']
                visible_indices = snapshot['lists'][0]['indices']
                expect(order.get_by_role('listitem')).to_have_count(len(visible_indices))
                for index in visible_indices:
                    expect(order).to_contain_text(snapshot['participants'][index]['name'])
                with phone.expect_response(lambda response: response.request.method == 'GET'
                        and '/api/timer-remote?' in response.url
                        and (response.json().get('snapshot') or {}).get('version') == next(iter(api.entries.values()))['snapshot']['version']):
                    phone.evaluate('() => new Promise(requestAnimationFrame)')
                phone.evaluate('() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))')
                start.click()
                expect(saver).not_to_be_visible()
                expect(host.locator('#start-button')).to_contain_text('Pause')
                phone.get_by_role('button', name='Mettre en pause', exact=True).click()
                expect(saver).to_be_visible()
                saver.get_by_role('button', name='Reprendre le passage', exact=True).click()
                expect(saver).not_to_be_visible()
                for width, height in ((320, 568), (390, 844), (1366, 768)):
                    host.set_viewport_size({'width': width, 'height': height})
                    phone.set_viewport_size({'width': width, 'height': height})
                    for page in (host, phone):
                        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                    for selector in ('#previous-button', '#next-button'):
                        box = host.locator(selector).bounding_box()
                        assert box and box['height'] >= 44 and box['x'] >= 0 and box['x'] + box['width'] <= width + 1, box
                    if width < 1100:
                        host.get_by_role('button', name='Pense-bête & humeur', exact=True).click()
                    notes_box = host.locator('.daily-prompts').bounding_box()
                    mood_box = host.locator('[data-testid="current-speaker-mood"]').bounding_box()
                    assert notes_box and mood_box and notes_box['height'] >= 80 and notes_box['y'] + notes_box['height'] <= mood_box['y'] + 1, (width, notes_box, mood_box)
                    expect(host.locator('[data-testid="current-speaker-mood"]')).to_be_in_viewport()
                    host.screenshot(path=str(screenshots / f'column-{motion}-{width}.png'))
                    if width < 1100:
                        host.get_by_role('button', name='Minuteur', exact=True).click()
                    host.screenshot(path=str(screenshots / f'timer-{motion}-{width}.png'))
                    phone.screenshot(path=str(screenshots / f'phone-{motion}-{width}.png'))
                assert not errors, errors
                host_guard.assert_no_unexpected_api()
                phone_guard.assert_no_unexpected_api()
                host.locator('#next-button').click()
                expect(host.locator('#speaker-name')).to_have_text('Participant 02')
                expect(host.locator('[data-mood-picture] img')).to_have_attribute('src', picture)
                assert len(downloads) == 2, downloads
                for number in range(2, 13):
                    expect(host.locator('#speaker-name')).to_have_text(f'Participant {number:02}')
                    host.locator('#next-button').click()
                completed = host.get_by_role('region', name='Point quotidien du jour', exact=True)
                expect(completed).to_be_visible()
                expect(completed.get_by_role('heading', name='Bilan du jour', exact=True)).to_be_visible()
                expect(completed.get_by_role('heading', name='Classement du jour', exact=True)).to_be_visible()
                expect(host.get_by_test_id('timer-screensaver')).to_have_count(0)
                assert len(api.archived) == 1, api.archived
                assert len(api.archived[0]['people']) == 12
                completed.get_by_role('button', name='Présenter le bilan', exact=True).click()
                expect(completed.get_by_role('button', name='Quitter la présentation du bilan', exact=True)).to_have_attribute('aria-pressed', 'true')
                host.screenshot(path=str(screenshots / f'completed-{motion}.png'))
                completed.get_by_role('button', name='Quitter la présentation du bilan', exact=True).click()
                expect(completed.get_by_role('button', name='Présenter le bilan', exact=True)).to_be_visible()
                expect(host.locator('.daily-score-list')).to_be_visible()
                expect(host.get_by_role('button', name='Voir le bilan du jour', exact=True)).to_have_count(0)
                host.reload()
                expect(host.get_by_role('heading', name='Bilan du jour', exact=True)).to_be_visible()
                expect(host.get_by_test_id('timer-screensaver')).to_have_count(0)
                expect(host.locator('.daily-score-list')).to_be_visible()
                assert len(api.archived) == 1
                assert not errors, errors
                host_guard.assert_no_unexpected_api()
                phone_guard.assert_no_unexpected_api()
                print(f'PASS adaptive capacities {capacities}, mirrored phone pages, shared SVG reuse, stacked notes/mood, pause/resume, daily summary/presentation and reload without duplicate archive: {motion}', flush=True)
            except Exception:
                print('Host state:', host.evaluate('''() => ({hidden:document.hidden,
                    fullscreen:Boolean(document.fullscreenElement),
                    dialogs:[...document.querySelectorAll('[role="dialog"][aria-modal="true"]')].map(el => ({
                        title:el.getAttribute('aria-labelledby'), visibility:getComputedStyle(el).visibility,
                        hiddenAncestor:Boolean(el.closest('[aria-hidden="true"]'))})),
                    timers:Object.keys(sessionStorage).filter(key => key.startsWith('standup.timer.tab.v1:')).map(key => {
                        const timer=JSON.parse(sessionStorage.getItem(key)).timer;
                        return {running:timer.running, managing:timer.managing};
                    })})'''), flush=True)
                print('Published state:', [{key: (entry.get('snapshot') or {}).get(key)
                      for key in ('page', 'running', 'blocked', 'blackScreen', 'version')}
                      for entry in api.entries.values()], flush=True)
                host.screenshot(path=str(screenshots / f'failure-host-{motion}.png'))
                phone.screenshot(path=str(screenshots / f'failure-phone-{motion}.png'))
                print(f'FAILURE {screenshots}', flush=True)
                raise
            finally:
                phone_context.close()
                host_context.close()
        browser.close()


def sprint_screen_scroll():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        api = MockAPIs()
        api.team['session'] = [person['id'] for person in api.team['roster']]
        host_context = browser.new_context(viewport={'width': 390, 'height': 568}, reduced_motion='reduce', service_workers='block')
        phone_context = browser.new_context(viewport={'width': 320, 'height': 568}, reduced_motion='reduce', service_workers='block')
        host_guard = install_browser_bootstrap(host_context)
        phone_guard = install_browser_bootstrap(phone_context, intro=False, fullscreen=False)
        api.register(host_context)
        api.register(phone_context)
        options = team_options(member_count=3)
        options['teams'][0].update(kind='sprint', sprintName='Sprint test')
        host_context.route('**/api/teams', lambda route: route.fulfill(json=options))
        def jira_tickets(route):
            query = parse_qs(urlsplit(route.request.url).query)
            assert route.request.method == 'GET' and query.get('action') == ['tickets'], route.request.url
            route.fulfill(json={'name': 'Sprint test', 'tickets': []})
        host_context.route('**/api/jira?*', jira_tickets)
        host_context.add_init_script(f"""localStorage.setItem('standup.local-meter.v1.{TEAM_ID}',
            JSON.stringify({{preference:'original', day:'{mauritius_day()}', meter:null, answers:{{}}, automatic:true}}))""")
        try:
            host, phone = host_context.new_page(), phone_context.new_page()
            host.goto(BASE + '/timer')
            expect(host.locator('#timer-page[data-page-scroll]')).to_be_visible()
            open_phone(phone, REMOTE_URL)
            phone.get_by_role('button', name='Démarrer / reprendre', exact=True).click()
            expect(phone.get_by_role('button', name='Mettre en pause', exact=True)).to_be_enabled()
            expect(host.locator('#start-button')).to_contain_text('Pause')
            down = phone.get_by_role('button', name='Faire défiler l’écran principal vers le bas', exact=True)
            up = phone.get_by_role('button', name='Faire défiler l’écran principal vers le haut', exact=True)
            expect(down).to_be_enabled()
            expect(up).to_be_disabled()
            down.click()
            host.wait_for_function("document.querySelector('#main-content').scrollTop > 10")
            expect(up).to_be_enabled()
            up.click()
            host.wait_for_function("document.querySelector('#main-content').scrollTop < 1")
            expect(up).to_be_disabled()
            assert [item['action'] for item in api.commands] == ['start', 'scroll-down', 'scroll-up']
            expect(host.locator('#start-button')).to_contain_text('Pause')
            for width, height in ((320, 568), (390, 844), (568, 320)):
                phone.set_viewport_size({'width': width, 'height': height})
                failures = []
                geometry(phone, f'sprint {width}x{height}', failures)
                assert not failures, failures
                for name in ('Redémarrer', 'Économiseur d’écran'):
                    button = phone.get_by_role('button', name=name, exact=True)
                    assert button.evaluate("""button => {
                        const text = [...button.childNodes].find(node => node.nodeType === Node.TEXT_NODE);
                        const range = document.createRange();
                        range.selectNodeContents(text);
                        const label = range.getBoundingClientRect(), box = button.getBoundingClientRect();
                        return label.left >= box.left && label.right <= box.right && label.top >= box.top && label.bottom <= box.bottom;
                    }"""), (width, height, name)
            host_guard.assert_no_unexpected_api()
            phone_guard.assert_no_unexpected_api()
            print('PASS phone scrolls the actual sprint timer page in both directions', flush=True)
        finally:
            phone_context.close()
            host_context.close()
            browser.close()


def remote_reveal_smoke():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for motion in ('reduce', 'no-preference'):
            api = MockAPIs()
            host_context = browser.new_context(viewport={'width': 1366, 'height': 768}, reduced_motion=motion, service_workers='block')
            phone_context = browser.new_context(viewport={'width': 320, 'height': 568}, reduced_motion=motion, service_workers='block')
            host_guard = install_browser_bootstrap(host_context)
            phone_guard = install_browser_bootstrap(phone_context, intro=False, fullscreen=False)
            api.register(host_context)
            api.register(phone_context)
            try:
                host, phone = host_context.new_page(), phone_context.new_page()
                host.goto(BASE + '/participants')
                expect(host.locator('#participants-page')).to_be_visible()
                open_phone(phone, REMOTE_URL)
                expect(phone.get_by_text('En ligne', exact=True)).to_be_visible()
                phone.get_by_role('button', name='Continuer vers les humeurs', exact=True).click()
                expect(host.get_by_role('dialog', name='Place au hasard, place à l’équipe.')).to_be_visible()
                expect(host.get_by_role('dialog', name='Place à l’activité du jour.')).to_be_visible(timeout=10000)
                expect(host.locator('#mood-page')).to_be_visible(timeout=10000)
                mood_list = phone.get_by_role('list', name='Humeurs de l’équipe')
                expect(mood_list.get_by_role('listitem').first).to_be_visible()
                snapshot = api.entries[PAIR_ID]['snapshot']
                assert len(snapshot['participants']) == 3, snapshot
                visible = next(item for item in snapshot['lists'] if item['key'] == 'mood')['indices']
                expect(mood_list.get_by_role('listitem')).to_have_count(len(visible))
                for index in visible:
                    expect(mood_list.get_by_text(snapshot['participants'][index]['name'], exact=True)).to_be_visible()
                host_guard.assert_no_unexpected_api()
                phone_guard.assert_no_unexpected_api()
                print(f'PASS remote sequential reveal, motion={motion}', flush=True)
            finally:
                phone_context.close()
                host_context.close()
        browser.close()


def remote_activity_smoke():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        api = MockAPIs()
        host_context = browser.new_context(viewport={'width': 1366, 'height': 768}, reduced_motion='reduce', service_workers='block')
        phone_context = browser.new_context(viewport={'width': 390, 'height': 844}, reduced_motion='reduce', service_workers='block')
        host_guard = install_browser_bootstrap(host_context)
        phone_guard = install_browser_bootstrap(phone_context, intro=False, fullscreen=False)
        api.register(host_context)
        api.register(phone_context)
        host_context.add_init_script(f"""localStorage.setItem('standup.local-meter.v1.{TEAM_ID}',
            JSON.stringify({{preference:'random', day:'{mauritius_day()}', meter:'rose', answers:{{}}, automatic:true}}))""")
        try:
            host, phone = host_context.new_page(), phone_context.new_page()
            host.goto(BASE + '/mood')
            expect(host.locator('#mood-page')).to_be_visible()
            open_phone(phone, REMOTE_URL)
            rose = phone.get_by_role('button', name='🌹 Réussite pour Alice <safe>', exact=True)
            expect(rose).to_be_enabled()
            rose.click()
            expect(rose).to_have_attribute('aria-pressed', 'true')
            note = phone.get_by_role('textbox', name='Précision pour Alice <safe>', exact=True)
            note.fill('Une réussite')
            phone.get_by_role('button', name='Enregistrer', exact=True).click()
            expect(host.get_by_role('textbox', name='Précision pour Alice <safe>', exact=True)).to_have_value('Une réussite')
            assert host.evaluate("id => JSON.parse(localStorage.getItem('standup.local-meter.v1.' + id)).answers.p0.notes[0]", TEAM_ID) == 'Une réussite'
            thorn = phone.get_by_role('button', name='🌵 Difficulté pour Alice <safe>', exact=True)
            thorn.click()
            expect(thorn).to_have_attribute('aria-pressed', 'true')
            expect(phone.get_by_role('textbox', name='Précision pour Alice <safe>', exact=True)).to_have_value('')
            rose.click()
            expect(phone.get_by_role('textbox', name='Précision pour Alice <safe>', exact=True)).to_have_value('Une réussite')
            phone.get_by_role('button', name='Page suivante · Humeurs', exact=True).click()
            bob = phone.get_by_role('button', name='🌱 Perspective pour Bob', exact=True)
            expect(bob).to_be_enabled()
            bob.click()
            expect(bob).to_have_attribute('aria-pressed', 'true')
            phone.get_by_role('button', name='Page précédente · Humeurs', exact=True).click()
            phone.get_by_role('button', name='Modifier la précision', exact=True).click()
            expect(phone.get_by_role('textbox', name='Précision pour Alice <safe>', exact=True)).to_have_value('Une réussite')
            assert [command['action'] for command in api.commands] == ['activity-choice', 'activity-text', 'activity-choice', 'activity-choice', 'list-next', 'activity-choice', 'list-previous', 'activity-select']
            assert phone.evaluate("id => localStorage.getItem('standup.local-meter.v1.' + id)", TEAM_ID) is None
            host_guard.assert_no_unexpected_api()
            phone_guard.assert_no_unexpected_api()
            print('PASS remote activity choices and per-choice text', flush=True)
        finally:
            phone_context.close()
            host_context.close()
            browser.close()


if __name__ == '__main__':
    if os.environ.get('TIMER_ACTIVITY_ONLY') == '1':
        remote_activity_smoke()
    elif os.environ.get('TIMER_SYNC_ONLY') == '1':
        synchronized_smoke()
        sprint_screen_scroll()
    else:
        remote_reveal_smoke()
        main()