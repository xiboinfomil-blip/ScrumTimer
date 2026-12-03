'use client';

import { useState, type RefObject } from 'react';
import Link from 'next/link';
import { Button } from '@/components/ui/button';
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogTitle } from '@/components/ui/dialog';
import { NativeSelect } from '@/components/ui/native-select';
import { ConfirmDialog } from '@/components/ui/confirm-dialog';
import { field, localMeterTone, secondaryButton } from '@/components/ui/styles';
import { useLocalMeter } from '@/hooks/meeting/use-local-meter';
import { describeLocalAnswer, localMeters } from '@/lib/mood/local-meters';
import { useTeam } from '@/providers/team-provider';

export function LocalMeterDialog({ open, onOpenChange, selectedId, onSelectPerson, returnFocus }: { open: boolean; onOpenChange: (open: boolean) => void; selectedId: string; onSelectPerson: (id: string) => void; returnFocus: RefObject<HTMLElement | null> }) {
  const { activeTeamId, state } = useTeam();
  const { data, unavailable, update } = useLocalMeter(activeTeamId);
  const [clearing, setClearing] = useState(false);
  const [resultsPage, setResultsPage] = useState(0);
  const present = state.roster.filter(person => person.present);
  const person = present.find(item => item.id === selectedId) ?? present[0];
  const meter = localMeters.find(item => item.id === data?.meter);
  const answer = person && data?.answers[person.id];
  const answered = present.filter(item => data?.answers[item.id]);
  const checked = answered.length;
  const pages = Math.max(1, Math.ceil(checked / 5));
  const page = Math.min(resultsPage, pages - 1);
  return <><Dialog open={open} onOpenChange={onOpenChange}>
    <DialogContent showCloseButton={false} className="max-h-[calc(100dvh-24px)] w-[calc(100%-24px)] max-w-3xl overflow-hidden" aria-labelledby="local-meter-title" aria-describedby="local-meter-description" onCloseAutoFocus={event => { event.preventDefault(); returnFocus.current?.focus(); }}>
      <div className="shrink-0 border-t-4 border-brand bg-slate-50/70 px-4 py-3 sm:px-5">
        <p className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-brand">Point quotidien · activité</p>
        <DialogTitle id="local-meter-title" className="text-lg font-bold">Activité de l’équipe</DialogTitle>
        <DialogDescription id="local-meter-description" className="mt-1 text-xs leading-relaxed text-muted">La même activité pour toute l’équipe, en complément de l’humeur de 1 à 4. Réponses enregistrées uniquement dans ce navigateur.</DialogDescription>
      </div>
      <div className="min-h-0 overflow-y-auto px-4 py-3 sm:px-5">
        {unavailable && <p role="alert" className="mb-3 rounded-lg bg-amber-50 p-3 text-sm text-amber-950">Stockage indisponible : les réponses restent en mémoire seulement et seront perdues à la fermeture.</p>}
        {!data ? <p role="status">Chargement…</p> : <>
          {!meter && <p className="text-sm text-muted">Aucune activité sélectionnée. <Link href={`/participants?team=${activeTeamId}`} onClick={() => onOpenChange(false)} className="font-semibold text-brand underline focus-visible:outline-2 focus-visible:outline-brand">Choisir une activité pour l’équipe</Link></p>}
          {meter && <>
            <div className="flex flex-wrap items-center justify-between gap-2"><div><p className="text-[10px] font-semibold uppercase tracking-wide text-muted">Activité du jour pour toute l’équipe</p><h3 className="mt-1 text-lg font-bold text-ink">{meter.title}</h3></div><span className="rounded-full bg-blue-50 px-3 py-1 text-xs font-semibold tabular-nums text-brand" aria-label={`${checked} réponses sur ${present.length} personnes présentes`}>{checked} / {present.length}</span></div>
            {meter.id === 'rose' && <p className="mt-1 text-xs text-muted">Chaque personne peut contribuer aux trois catégories.</p>}
            <label htmlFor="local-meter-person" className="mt-3 mb-1 block text-sm font-semibold">Personne présente</label>
            <NativeSelect id="local-meter-person" className={`${field} w-full`} value={person?.id ?? ''} onChange={event => onSelectPerson(event.target.value)} disabled={!person}>
              {!person && <option value="">Aucune personne présente</option>}
              {present.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
            </NativeSelect>
            <div role="group" aria-label={`Réponse de ${person?.name ?? 'la personne'}`} data-activity-meter={meter.id} className={`mt-3 grid gap-2 ${meter.id === 'thermometer' ? 'grid-cols-1 sm:grid-cols-5' : meter.id === 'volume' || meter.id === 'battery' ? 'grid-cols-2 sm:grid-cols-4' : 'grid-cols-2 sm:grid-cols-3'}`}>
              {meter.choices.map((choice, index) => {
                const count = present.filter(item => {
                  const response = data.answers[item.id];
                  return response && (response.choice === index || Boolean(response.notes?.[index]?.trim()));
                }).length;
                const color = localMeterTone(meter.id, index);
                const separator = choice.indexOf(' ');
                return <Button key={choice} type="button" disabled={!person} aria-pressed={answer?.choice === index} onClick={() => {
                  if (person) update(current => {
                    const previous = current.answers[person.id];
                    const notes = meter.id === 'rose' ? previous?.notes ?? ['', '', ''] : undefined;
                    return { ...current, answers: { ...current.answers, [person.id]: { choice: index, text: notes?.[index] ?? '', ...(notes ? { notes } : {}) } } };
                  });
                }} variant="ghost" className={`relative min-h-28 min-w-0 flex-col gap-1 whitespace-normal rounded-lg border-2 border-transparent ${color} px-2 py-3 text-center text-sm font-bold text-ink transition-colors hover:border-brand/40 aria-pressed:border-brand aria-pressed:ring-2 aria-pressed:ring-brand/20 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand motion-reduce:transition-none sm:min-h-32`}>
                  <span aria-hidden="true" className="text-4xl leading-none sm:text-5xl">{choice.slice(0, separator)}</span><span className="break-words">{choice.slice(separator + 1)}</span><span className="text-xs font-normal text-muted">{count} réponse{count === 1 ? '' : 's'}</span>{meter.id === 'thermometer' && count > 0 && <span aria-hidden="true" data-temperature-markers className="flex flex-wrap justify-center gap-1">{Array.from({ length: Math.min(count, 6) }, (_, marker) => <span key={marker} className="size-2 rounded-full bg-brand" />)}</span>}{answer?.choice === index && <span aria-hidden="true" className="absolute top-1 right-2 text-sm text-brand">✓</span>}
                </Button>;
              })}
            </div>
            {'text' in meter && answer && person && <div className="mt-3"><label htmlFor="local-meter-text" className="mb-1 block text-sm font-semibold">Précision pour {meter.choices[answer.choice]} (facultative)</label><input id="local-meter-text" className={`${field} w-full`} maxLength={160} value={answer.text} onChange={event => {
              const text = event.target.value;
              update(current => {
                const notes = [...(answer.notes ?? ['', '', ''])];
                notes[answer.choice] = text;
                return { ...current, answers: { ...current.answers, [person.id]: { ...answer, text, notes } } };
              });
            }} /></div>}
            <h4 className="mt-5 text-sm font-semibold">Réponses de l’équipe</h4>
            {!checked && <p className="mt-2 text-xs text-muted">Les réponses apparaîtront ici et sur le minuteur.</p>}
            <ul className="mt-2 space-y-1 text-sm">{answered.slice(page * 5, (page + 1) * 5).map(item => {
              const response = data.answers[item.id];
              return <li key={item.id} className={`break-words rounded-lg border border-line px-3 py-2 ${localMeterTone(meter.id, response.choice)}`}><strong>{item.name}</strong> · {describeLocalAnswer(meter, response)}</li>;
            })}</ul>
            {pages > 1 && <nav aria-label="Pages des réponses" className="mt-2 flex items-center justify-between gap-2">
              <Button type="button" variant="ghost" className={secondaryButton} disabled={page === 0} onClick={() => setResultsPage(page - 1)}>Précédent</Button>
              <span role="status" className="text-xs tabular-nums text-muted">{page + 1} / {pages}</span>
              <Button type="button" variant="ghost" className={secondaryButton} disabled={page === pages - 1} onClick={() => setResultsPage(page + 1)}>Suivant</Button>
            </nav>}
            <Button type="button" variant="ghost" className={`${secondaryButton} mt-3`} disabled={!Object.keys(data.answers).length} onClick={() => setClearing(true)}>Effacer les réponses du jour</Button>
          </>}
        </>}
      </div>
      <DialogFooter className="border-t border-line bg-slate-50/70 px-4 py-3 sm:px-5"><Button type="button" variant="ghost" className={`${secondaryButton} w-full sm:w-auto`} onClick={() => onOpenChange(false)}>Fermer</Button></DialogFooter>
    </DialogContent>
  </Dialog>
  <ConfirmDialog open={clearing} title="Effacer les réponses ?" description="Les réponses de cette activité seront effacées sur ce navigateur." confirmLabel="Effacer" danger onClose={() => setClearing(false)} onConfirm={() => update(current => ({ ...current, answers: {} }))} />
  </>;
}
