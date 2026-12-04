'use client';
import { Dialog, DialogContent, DialogTitle, DialogDescription } from '@/components/ui/dialog';


import { useEffect, useLayoutEffect, useRef, useState } from 'react';

import { Button } from '@/components/ui/button';
import { Check as CheckIcon } from 'lucide-react';
import { Shuffle as ShuffleIcon } from 'lucide-react';
import { motion, useReducedMotion } from 'framer-motion';
import { shuffle } from '@/lib/team/shuffle';

export interface RevealPerson {
  id: string;
  name: string;
  postponed: boolean;
  locked?: boolean;
  symbol?: string;
}

export function LineupRevealDialog({ people, order, activity = false, onCancel, onComplete }: {
  people: RevealPerson[];
  order: string[];
  activity?: boolean;
  onCancel: () => void;
  onComplete: (skipped: boolean) => void;
}) {
  const reduced = useReducedMotion();
  const [open, setOpen] = useState(true);
  const completed = useRef(false);
  const skipped = useRef(false);
  const [displayOrder, setDisplayOrder] = useState(() => people.map(person => person.id));
  const [phase, setPhase] = useState<'gathering' | 'mixing' | 'ready' | 'leaving'>('gathering');
  const byId = new Map(people.map(person => [person.id, person]));
  const first = order.map(id => byId.get(id)).find(person => person && !person.postponed && !person.locked);
  const cards = useRef(new Map<string, HTMLLIElement>());
  const positions = useRef(new Map<string, DOMRect>());
  const list = useRef<HTMLDivElement>(null);

  // Explicit FLIP transforms keep cards moving even inside a scrolling portal.
  useLayoutEffect(() => {
    const animations: Animation[] = [];
    cards.current.forEach((card, id) => {
      const next = card.getBoundingClientRect();
      const previous = positions.current.get(id);
      if (!reduced && previous && (previous.x !== next.x || previous.y !== next.y)) {
        animations.push(card.animate([
          { transform: `translate(${previous.x - next.x}px, ${previous.y - next.y}px)` },
          { transform: 'translate(0, 0)' },
        ], { duration: 950, easing: 'cubic-bezier(.45,0,.2,1)' }));
      }
      positions.current.set(id, next);
    });
    return () => animations.forEach(animation => animation.cancel());
  }, [displayOrder, reduced]);

  useLayoutEffect(() => {
    if (activity && phase === 'ready') list.current?.scrollTo({ top: 0, behavior: 'instant' });
  }, [activity, phase]);

  useEffect(() => {
    if (!open) return;
    const timers: ReturnType<typeof setTimeout>[] = [];
    const schedule = (delay: number, action: () => void) => timers.push(setTimeout(() => {
      if (!skipped.current) action();
    }, delay));
    if (reduced) {
      schedule(0, () => { setDisplayOrder(order); setPhase('ready'); });
      schedule(1600, () => setPhase('leaving'));
    } else {
      schedule(600, () => setPhase('mixing'));
      for (let round = 0; round < 3; round++) {
        schedule(600 + round * 1000, () => {
          cards.current.forEach((card, id) => positions.current.set(id, card.getBoundingClientRect()));
          setDisplayOrder(current => {
          const eligible = current.filter(id => !people.find(person => person.id === id)?.locked);
          const mixed = round === 2 ? order.filter(id => eligible.includes(id)) : shuffle(eligible, true);
          let index = 0;
          return current.map(id => eligible.includes(id) ? mixed[index++] : id);
          });
        });
      }
      schedule(3600, () => {
        cards.current.forEach((card, id) => positions.current.set(id, card.getBoundingClientRect()));
        setDisplayOrder(order);
        setPhase('ready');
      });
      schedule(5100, () => setPhase('leaving'));
    }
    return () => timers.forEach(clearTimeout);
  }, [open, order, people, reduced]);

  useEffect(() => {
    if (phase !== 'leaving') return;
    const timeout = setTimeout(() => { completed.current = true; setOpen(false); }, reduced ? 0 : 650);
    return () => clearTimeout(timeout);
  }, [phase, reduced]);

  const ready = phase === 'ready' || phase === 'leaving';
  return (
    <Dialog open={open} onOpenChange={next => { if (!next) (onCancel)?.(); }}><DialogContent showCloseButton={false} className="min-h-0 w-[calc(100%-24px)] !flex !max-h-[calc(100dvh-24px)] !flex-col !overflow-hidden !rounded-3xl !p-0 max-w-[900px]" aria-labelledby="lineup-reveal-title" aria-describedby="lineup-reveal-description" onCloseAutoFocus={event => { if (completed.current) { event.preventDefault(); onComplete(skipped.current); } }}>
      <motion.div className="flex min-h-0 flex-col" initial={false} animate={phase === 'leaving' && !reduced ? { opacity: 0, scale: .97, y: -12 } : { opacity: 1, scale: 1, y: 0 }} transition={{ duration: reduced ? 0 : .65, ease: [.22, 1, .36, 1] }}>
      <div className="relative shrink-0 overflow-hidden border-b border-line bg-blue-50/60 px-4 pb-4 pt-5 sm:px-7 sm:pt-7">
        <div aria-hidden="true" className="pointer-events-none absolute -right-10 -top-16 size-48 rounded-full border-[24px] border-brand/5" />
        <div className="relative flex items-center gap-3">
          <motion.span aria-hidden="true" className={`grid size-12 shrink-0 place-items-center rounded-2xl ${ready ? 'bg-success-soft text-success' : 'bg-brand text-white'}`}
            animate={!reduced && phase === 'mixing' ? { rotate: [0, 180, 360] } : { rotate: 0 }}
            transition={phase === 'mixing' ? { duration: 1.2, repeat: Infinity, ease: 'linear' } : { duration: 0 }}>
            {ready ? <CheckIcon aria-hidden="true" size={24} /> : <ShuffleIcon aria-hidden="true" size={24} />}
          </motion.span>
          <div className="min-w-0">
            <p className="mb-1 text-[10px] font-bold uppercase tracking-[.18em] text-brand">{activity ? 'Une activité pour toute l’équipe' : 'À chacun son moment'}</p>
            <DialogTitle id="lineup-reveal-title" className="text-lg font-bold tracking-tight text-ink sm:text-2xl">{activity ? 'Place à l’activité du jour.' : 'Place au hasard, place à l’équipe.'}</DialogTitle>
          </div>
        </div>
        <DialogDescription id="lineup-reveal-description" className="relative mt-3 text-xs leading-relaxed text-muted">{activity ? 'Trois secondes pour révéler votre activité. Le mélange ne change pas votre choix ni vos réponses.' : 'Trois secondes pour préparer l’ordre de passage. Ensuite, place à l’activité du jour : cet ordre sera conservé jusqu’au minuteur.'}</DialogDescription>
      </div>

      <div className="flex min-h-0 flex-col px-3 py-3 sm:px-7 sm:py-5">
        <div className="mb-3 flex shrink-0 items-center justify-between gap-2 text-[11px]">
          <span className="font-semibold text-ink" role="status" aria-live="polite">{activity ? ready ? 'L’activité du jour est prête' : phase === 'mixing' ? 'Les activités se mélangent…' : 'Les activités entrent en scène' : ready ? 'L’ordre de passage est prêt' : phase === 'mixing' ? 'Le hasard redistribue les cartes…' : 'Toute l’équipe entre en scène'}</span>
          <span className="shrink-0 rounded-full bg-slate-100 px-2.5 py-1 tabular-nums text-muted">{people.length} {activity ? 'activités' : `personne${people.length > 1 ? 's' : ''}`}</span>
        </div>
        <div ref={list} className="min-h-0 overflow-y-auto overscroll-contain p-1" tabIndex={0} role="region" aria-label={activity ? 'Cartes des activités' : 'Cartes des participants'} aria-busy={!ready}>
          <ol className="grid list-none grid-cols-2 gap-2 p-0 sm:grid-cols-3 sm:gap-3 lg:grid-cols-4" aria-label={activity ? 'Activité du jour' : 'Ordre de passage'}>
            {displayOrder.map((id, index) => {
              const person = byId.get(id)!;
              const leading = ready && first?.id === id;
              return (
                <li key={id} data-person-id={activity ? undefined : id} data-activity-id={activity ? id : undefined} ref={element => { if (element) cards.current.set(id, element); else cards.current.delete(id); }}
                  className={`relative flex min-w-0 flex-col items-center gap-2 rounded-2xl border px-2 py-3 text-center sm:py-4 ${leading ? 'border-accent bg-orange-50 ring-2 ring-inset ring-accent/15' : person.postponed ? 'border-amber-200 bg-amber-50/40' : 'border-blue-100 bg-white'}`}>
                  <span className="absolute left-2 top-2 text-[10px] font-bold tabular-nums text-muted" aria-hidden="true">{ready ? String(index + 1).padStart(2, '0') : '· ·'}</span>
                  <span aria-hidden="true" className={`mt-1 grid size-10 place-items-center rounded-2xl font-bold sm:size-12 ${person.symbol ? 'text-2xl' : 'text-sm'} ${leading ? 'bg-accent text-white' : 'bg-blue-50 text-brand'}`}>{person.symbol ?? person.name.trim().split(/\s+/).slice(0, 2).map(part => Array.from(part)[0]).join('')}</span>
                  <strong className="w-full truncate text-xs font-semibold text-ink" title={person.name}>{person.name}</strong>
                  <span className={`text-[10px] ${leading ? 'font-bold text-amber-800' : 'text-muted'}`}>{activity ? leading ? 'Votre activité' : ready ? 'Autre activité' : 'Dans le mélange' : person.postponed ? 'En attente' : person.locked ? 'Place conservée' : leading ? 'Prochaine personne' : ready ? 'À suivre' : 'Dans le mélange'}</span>
                </li>
              );
            })}
          </ol>
        </div>
      </div>

      <div className="shrink-0 border-t border-line bg-slate-50/70 px-4 py-3 sm:px-7 sm:py-4">
        <div aria-hidden="true" className="mb-3 flex gap-1.5">{['gathering', 'mixing', 'ready'].map((step, index) => <span key={step} className={`h-1 flex-1 rounded-full transition-colors motion-reduce:transition-none ${index <= (ready ? 2 : phase === 'mixing' ? 1 : 0) ? 'bg-brand' : 'bg-slate-200'}`} />)}</div>
        <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1">
          <p className="min-w-0 text-[11px] text-muted">{activity ? ready ? 'Votre choix est conservé.' : 'Une activité, une même équipe.' : ready ? 'L’activité arrive ensuite…' : 'Un nouvel ordre, une même équipe.'}</p>
          <div className="ml-auto flex gap-1">
            <Button onClick={onCancel} variant="ghost">Annuler</Button>
            <Button disabled={phase === 'leaving'} onClick={() => { skipped.current = true; setPhase('leaving'); }} variant="default">Aller aux humeurs</Button>
          </div>
        </div>
      </div>
      </motion.div>
    </DialogContent></Dialog>
  );
}
