'use client';

import { useEffect, useRef, useState } from 'react';
import { motion, useReducedMotion } from 'framer-motion';
import { Check, Eye, Shuffle } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogTitle } from '@/components/ui/dialog';
import { NativeSelect } from '@/components/ui/native-select';
import { ConfirmDialog } from '@/components/ui/confirm-dialog';
import { field, iconButton, localMeterMotion, localMeterTone, primaryButton, secondaryButton } from '@/components/ui/styles';
import { useLocalMeter } from '@/hooks/meeting/use-local-meter';
import { isPreference, localMeters, type LocalMeterId, type LocalMeterPreference } from '@/lib/mood/local-meters';
import { shuffle } from '@/lib/team/shuffle';
import { useTeam } from '@/providers/team-provider';
import { useNotify } from '@/providers/notification-provider';

export function ActivitySelect() {
  const { activeTeamId } = useTeam();
  const { data, unavailable, update } = useLocalMeter(activeTeamId);
  const notify = useNotify();
  const reduced = useReducedMotion();
  const [pending, setPending] = useState<LocalMeterPreference | 'draw' | null>(null);
  const [open, setOpen] = useState(false);
  const [mixing, setMixing] = useState(false);
  const [order, setOrder] = useState<LocalMeterId[]>(() => localMeters.map(item => item.id));
  const timers = useRef<ReturnType<typeof setTimeout>[]>([]);
  const meter = localMeters.find(item => item.id === data?.meter);
  useEffect(() => () => { timers.current.forEach(clearTimeout); }, []);
  function apply(value: LocalMeterPreference) {
    update(current => ({ ...current, preference: value, meter: null, answers: {} }));
  }
  function draw() {
    if (!data || mixing) return;
    const snapshot = JSON.stringify(data);
    const candidates = localMeters.filter(item => item.id !== data.meter).map(item => item.id);
    const winner = shuffle(candidates)[0];
    setOpen(true);
    setMixing(true);
    const finish = () => {
      let accepted = false;
      update(current => {
        if (JSON.stringify(current) !== snapshot) return current;
        accepted = true;
        return { ...current, preference: 'random', meter: winner, answers: {} };
      });
      setMixing(false);
      setOrder(current => [winner, ...current.filter(id => id !== winner)]);
      timers.current = [];
      if (!accepted) notify('L’activité ou les réponses ont changé pendant le mélange. Réessayez.', 'warning');
    };
    if (reduced) { finish(); return; }
    for (const delay of [0, 800, 1600]) timers.current.push(setTimeout(() => setOrder(current => shuffle(current, true)), delay));
    timers.current.push(setTimeout(finish, 2600));
  }
  function request(value: LocalMeterPreference | 'draw') {
    if (!data || mixing || (value !== 'draw' && value === data.preference)) return;
    if (value === 'draw') setOpen(true);
    if (Object.keys(data.answers).length) setPending(value);
    else if (value === 'draw') draw();
    else apply(value);
  }
  function changeOpen(next: boolean) {
    if (!next) {
      timers.current.forEach(clearTimeout);
      timers.current = [];
      setMixing(false);
      setPending(null);
    }
    setOpen(next);
  }
  return <div className="min-w-0 w-44 shrink sm:w-64">
    <label htmlFor="team-activity" className="mb-1 block text-[10px] font-semibold text-muted">Activité pour toute l’équipe</label>
    <div className="flex min-w-0 gap-1">
      <NativeSelect id="team-activity" aria-describedby="team-activity-scope" className={`${field} min-w-0 flex-1 text-xs`} value={data?.preference ?? 'none'} disabled={!data || mixing} onChange={event => {
        const value = event.target.value;
        if (isPreference(value)) request(value === 'random' ? 'draw' : value);
      }}>
        <option value="none">Baromètre d’humeur du jour (1–4)</option>
        <option value="original">Baromètre d’humeur original (1–4)</option>
        <option value="random">Aléatoire chaque jour</option>
        {localMeters.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}
      </NativeSelect>
      <Button type="button" variant="ghost" size="icon" aria-label="Aperçu des activités" title="Aperçu des activités" disabled={!data} onClick={() => setOpen(true)} className={iconButton}><Eye aria-hidden="true" size={18} /></Button>
    </div>
    <p id="team-activity-scope" role="status" className="mt-1 text-[10px] leading-tight text-muted">{data?.preference === 'random' && meter && <span className="block truncate" title={meter.title}>Aujourd’hui : {meter.title}</span>}Choix local à ce navigateur.</p>
    {unavailable && <p role="alert" className="mt-1 text-[10px] leading-tight text-danger">Stockage indisponible : choix en mémoire seulement.</p>}
    <Dialog open={open} onOpenChange={changeOpen}>
      <DialogContent showCloseButton={false} className="max-h-[calc(100dvh-24px)] w-[calc(100%-24px)] max-w-4xl overflow-hidden" aria-labelledby="activity-preview-title" aria-describedby="activity-preview-description">
        <div className="shrink-0 border-t-4 border-brand bg-gradient-to-r from-blue-50 via-white to-orange-50 px-4 py-3 sm:px-5">
          <DialogTitle id="activity-preview-title" className="text-lg font-bold">Aperçu des activités</DialogTitle>
          <DialogDescription id="activity-preview-description" className="mt-1 text-xs leading-relaxed text-muted">Découvrez les choix, puis sélectionnez une activité pour toute l’équipe ou laissez le hasard décider.</DialogDescription>
          <p role="status" aria-live="polite" className="mt-2 text-xs font-semibold text-brand">{mixing ? 'Le hasard mélange les activités…' : meter ? `Activité choisie : ${meter.title}` : data?.preference === 'original' ? 'Activité choisie : baromètre d’humeur original.' : 'Activité choisie : baromètre d’humeur du jour.'}</p>
        </div>
        <div className="min-h-0 overflow-y-auto px-4 py-3 sm:px-5" aria-busy={mixing}>
          <ol className="grid list-none grid-cols-1 gap-2 p-0 sm:grid-cols-2" aria-label="Aperçu des activités">
            {order.map(id => {
              const item = localMeters.find(candidate => candidate.id === id)!;
              return <motion.li key={item.id} layout={!reduced} transition={{ duration: reduced ? 0 : .55, ease: [.22, 1, .36, 1] }} data-activity-id={item.id} className="relative min-w-0">
                <Button type="button" variant="ghost" aria-label={`Choisir ${item.title}`} aria-describedby={`preview-${item.id} choices-${item.id}`} aria-pressed={data?.meter === item.id} disabled={mixing} onClick={() => request(item.id)} className="peer absolute inset-0 z-10 h-full w-full rounded-xl bg-transparent hover:bg-transparent disabled:bg-transparent focus-visible:outline-2 focus-visible:outline-brand" />
                <div className="pointer-events-none flex h-full min-h-28 min-w-0 flex-col items-start gap-1 rounded-xl border border-line bg-white p-3 text-left text-ink shadow-sm peer-hover:border-brand peer-hover:shadow-md peer-aria-pressed:border-brand peer-aria-pressed:bg-blue-50 motion-safe:transition-[border-color,box-shadow]">
                  <span className="flex w-full min-w-0 items-center gap-2">
                    <span aria-hidden="true" data-activity-icon className={`grid size-10 shrink-0 place-items-center rounded-xl text-xl ${localMeterTone(item.id, 0)} ${localMeterMotion(item.id)}`}>{item.choices[0].slice(0, item.choices[0].indexOf(' '))}</span>
                    <strong className="min-w-0 flex-1 text-sm">{item.title}</strong>
                    {data?.meter === item.id && <span aria-hidden="true" className="grid size-7 shrink-0 place-items-center rounded-full bg-brand text-white"><Check size={16} /></span>}
                  </span>
                  <span id={`preview-${item.id}`} className="text-xs font-normal text-muted">{item.description}</span>
                  <span id={`choices-${item.id}`} className="mt-1 flex flex-wrap gap-1">{item.choices.map((choice, index) => <span key={choice} className={`rounded-md px-1.5 py-1 text-[10px] font-medium text-ink ${localMeterTone(item.id, index)}`}>{choice}</span>)}</span>
                </div>
              </motion.li>;
            })}
          </ol>
        </div>
        <DialogFooter className="border-t border-line bg-slate-50/70 px-4 py-3 sm:px-5">
          <Button type="button" variant="ghost" className={secondaryButton} onClick={() => changeOpen(false)}>Fermer</Button>
          <Button type="button" variant="ghost" className={primaryButton} disabled={!data || mixing} onClick={() => request('draw')}><Shuffle aria-hidden="true" size={17} />Choisir au hasard</Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
    <ConfirmDialog open={pending !== null} title="Changer d’activité ?" description="Les réponses de cette activité seront effacées sur ce navigateur." confirmLabel="Changer" danger onClose={() => setPending(null)} onConfirm={() => {
      if (pending === 'draw') draw();
      else if (pending) apply(pending);
    }} />
  </div>;
}
