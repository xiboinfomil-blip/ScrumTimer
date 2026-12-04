'use client';

import { useLocalMeter } from '@/hooks/meeting/use-local-meter';
import { describeLocalAnswer, localMeters } from '@/lib/mood/local-meters';
import { useTeam } from '@/providers/team-provider';
import { localMeterMotion, localMeterTone } from '@/components/ui/styles';

export function LocalMeterResults({ speakerId }: { speakerId: string | null }) {
  const { activeTeamId, state } = useTeam();
  const { data, unavailable } = useLocalMeter(activeTeamId);
  const meter = localMeters.find(item => item.id === data?.meter);
  if (!data || !meter) return null;
  const speaker = speakerId ? data.answers[speakerId] : undefined;
  const people = state.roster.filter(person => person.present && data.answers[person.id]);
  const choice = speaker ? meter.choices[speaker.choice] : null;
  return <div className="px-3 py-2 text-sm" data-testid="local-meter-results">
    <p className="mb-2 text-xs font-bold">{meter.title}</p>
    {speaker && choice ? <div data-activity-meter={meter.id} className={`grid min-w-0 grid-cols-[auto_minmax(0,1fr)] items-center gap-3 rounded-lg border border-current/10 p-3 text-ink ${localMeterTone(meter.id, speaker.choice)}`}>
      <span aria-hidden="true" data-activity-result-icon className={`grid size-20 shrink-0 self-start place-items-center rounded-xl border border-white/60 bg-white/70 text-4xl shadow-sm [@media(max-height:450px)]:size-12 [@media(max-height:450px)]:text-2xl ${localMeterMotion(meter.id)}`}>{choice.slice(0, choice.indexOf(' '))}</span>
      <div className="min-w-0">
        <p data-activity-result-title className="break-words text-base font-bold leading-tight">{choice.slice(choice.indexOf(' ') + 1)}</p>
        <p data-activity-result-description className="mt-1 break-words text-xs leading-relaxed">{meter.choiceDescriptions[speaker.choice]}</p>
        {meter.id === 'rose' && (speaker.text || speaker.notes?.some(note => note.trim())) && <p className="mt-1 break-words text-xs">{describeLocalAnswer(meter, speaker)}</p>}
        {meter.id !== 'rose' && speaker.text && <p className="mt-1 break-words text-xs">{speaker.text}</p>}
      </div>
    </div> : <p className="text-xs text-muted">Aucune réponse pour ce passage.</p>}
    <details className="mt-1">
      <summary className="min-h-11 cursor-pointer py-3 text-xs font-semibold text-brand focus-visible:outline-2 focus-visible:outline-brand">Réponses de l’équipe ({people.length})</summary>
      <ul className="max-h-36 space-y-1 overflow-y-auto text-xs">{people.map(person => {
        const answer = data.answers[person.id];
        return <li key={person.id} className="break-words"><strong>{person.name}</strong> · {describeLocalAnswer(meter, answer)}</li>;
      })}</ul>
    </details>
    {unavailable && <p role="alert" className="text-xs text-amber-900">Réponses en mémoire seulement : stockage indisponible.</p>}
  </div>;
}
